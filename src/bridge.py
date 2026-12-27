"""Ponte vocale: microfono -> Whisper (locale) -> inbox.txt ; coda speak/ -> Piper (locale) -> altoparlanti.

Un solo processo, perché il microfono va spento mentre Claude parla (niente eco).
Nessun ripiego silenzioso: se un modello o un dispositivo manca, esce con errore esplicito nel log.
"""
import collections
import concurrent.futures
import ctypes
import datetime
import difflib
import json
import os
import re
import sys
import threading
import time

import lang
import voice_common as vc
import agent  # noqa: E402
import follow  # noqa: E402
import router
import web
import typer

for _s in (sys.stdout, sys.stderr):      # rediretti su file userebbero cp1252: arabo, ebraico o cinese farebbero cadere il ponte
    _s.reconfigure(encoding="utf-8", errors="replace")
vc.ensure_dirs()
vc.add_cuda_dlls()
import numpy as np  # noqa: E402
import sounddevice as sd  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402
from pysilero_vad import SileroVoiceActivityDetector  # noqa: E402
from piper import PiperVoice  # noqa: E402
from piper.config import SynthesisConfig  # noqa: E402

C = vc.cfg()
T = vc.tr()
SR = 16000
speaking = threading.Event()      # vero mentre Claude parla: il microfono viene ignorato
window_until = 0.0                # fino a quando si può parlare senza parola di attivazione
stop_flag = threading.Event()
interrupt = threading.Event()     # l'operatore ha preso la parola mentre Claude parlava (barge-in)


def log(msg):
    line = f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    with open(vc.LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line, flush=True)


talking = threading.Event()         # c'è una frase in corso di lettura (compreso il riavvio audio che la precede)


def set_status(state, **extra):
    if state == "listening" and talking.is_set():     # il microfono che riparte non deve spegnere onda e colore di chi parla
        state = "speaking"
    d = {"pid": os.getpid(), "state": state, "ts": time.time(), **extra}
    vc.STATUS.write_text(json.dumps(d), encoding="utf-8")
    write_live(state)


LIVE = {"level": 0.0, "vad": 0.0, "in_speech": False, "heard": "", "heard_ts": 0, "outcome": "", "window_until": 0}


def write_live(state=None):
    """Stato in tempo reale per la finestra Voice Operator (scrittura atomica; se il file è letto in quel istante si salta)."""
    LIVE["ts"] = time.time()
    LIVE["pid"] = os.getpid()
    LIVE["window_until"] = window_until
    LIVE["barge_in"] = barge_active
    LIVE["busy"] = "video" if follow.playing else "claude" if agent.busy() else "think" if LIVE.get("thinking") else ""
    if state:
        LIVE["state"] = state
    tmp = vc.LIVE.with_suffix(".tmp")
    try:
        tmp.write_text(json.dumps(LIVE, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, vc.LIVE)
    except OSError:
        pass


def norm(s):
    return lang.norm(s, C["language"])


recent_spoken = collections.deque(maxlen=8)   # (istante, parole) di ciò che ho detto io: serve a riconoscere il mio stesso eco


def phantom(text):
    """True se la trascrizione è una delle frasi che Whisper INVENTA quando sente solo rumore o eco («Grazie.», «Grazie a tutti»)."""
    t = " ".join(norm(text))
    return bool(t) and any(t == p or t.startswith(p + " ") and len(t.split()) <= len(p.split()) + 1 for p in C["phantoms"])


def echo_like(text):
    """True se la frase sentita è (in gran parte) ciò che Claude ha appena detto: eco delle casse nel microfono.
    Misura: quante parole sentite compaiono, nello stesso ordine, in una mia frase recente."""
    w = norm(text)
    if not w or vc.is_headphones(out_name):     # in cuffia il microfono non mi sente: ripetere le mie parole è lecito
        return False
    now = time.time()
    for ts, sw in recent_spoken:
        if len(w) < 3:                # frase brevissima: eco se le parole stanno in qualcosa detto da me negli ultimi 20 s
            if now - ts < 20 and set(w) <= set(sw):
                return True
            continue
        if now - ts < 90:
            sm = difflib.SequenceMatcher(None, w, sw, autojunk=False)
            if sm.ratio() >= 0.55 or sum(b.size for b in sm.get_matching_blocks()) / len(w) >= 0.6:
                return True
            a, b = " ".join(w), " ".join(sw)               # parole storpiate dal riconoscimento («rituparli» per «che tu parli»): confronto sulle lettere
            cm = difflib.SequenceMatcher(None, a, b, autojunk=False)
            if sum(m.size for m in cm.get_matching_blocks() if m.size >= 3) / len(a) >= 0.7:
                return True
    return False


def strip_wake(text):
    return lang.strip_wake(text, C["language"], vc.cfg()["wake_words"])     # riletto: il nome si cambia a voce accesa


# ---------------- uscita vocale ----------------
_eng_lock = threading.Lock()
_engines = {}           # motori già caricati (Kokoro pesa 310 MB: si carica alla prima volta che serve)


def get_engine(ch):
    key = (ch["engine"], ch["voice"])
    if ch["engine"] == "piper":
        if key not in _engines:
            _engines[key] = PiperVoice.load(str(vc.HOME / "models" / ch["voice"]))
        return _engines[key]
    with _eng_lock:
        if "kokoro" not in _engines:
            from kokoro_onnx import Kokoro
            log("Carico Kokoro...")
            _engines["kokoro"] = Kokoro(str(vc.HOME / "models" / "kokoro-v1.0.onnx"), str(vc.HOME / "models" / "voices-v1.0.bin"))
            log("Kokoro pronto")
    return _engines["kokoro"]


def synth(text, ch):
    """Genera (audio int16, frequenza) a pezzi, una frase alla volta, con la voce scelta nel menu."""
    eng = get_engine(ch)
    speed = float(vc.cfg()["voice_speed"])          # riletta a ogni frase: il cursore della finestra vale subito
    if follow.playing and any(vc.SPEAK_DIR.glob("*.txt")):      # video: sono rimasto indietro, parlo più svelto
        speed *= 0.7
    if ch["engine"] == "piper":
        for chunk in eng.synthesize(text, SynthesisConfig(length_scale=speed)):
            yield chunk.audio_int16_array, chunk.sample_rate
        return
    for sent in [s for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]:
        s, sr = eng.create(sent, voice=ch["voice"], speed=1.0 / speed, lang=T["kokoro_lang"])
        yield (np.clip(s, -1, 1) * 32767).astype(np.int16), sr
reinit_req = threading.Event()    # il thread vocale chiede di riavviare PortAudio (dispositivo comparso dopo l'avvio)
reinit_done = threading.Event()
barge_active = False              # interruzione attiva per l'uscita CORRENTE (solo cuffie)
out_name = ""
ack_n = 0
last_out = ""                     # ultima uscita predefinita di Windows usata per parlare


def resolve_output():
    """(indice PortAudio, nome) dell'uscita da usare ORA.
    speaker in config = uscita fissa; vuoto = segue l'uscita predefinita di Windows al momento di parlare."""
    if C["speaker"]:
        idx = vc.find_device(C["speaker"], "output")
        return idx, sd.query_devices(idx)["name"]
    name = vc.default_output_name()
    idx = vc.match_output(name)
    global last_out
    changed = bool(last_out) and last_out != name       # cuffie staccate/attaccate: PortAudio tiene lo stato vecchio e resta muto
    last_out = name
    if idx is None or changed:        # dispositivo comparso/cambiato dopo l'avvio: riavvia l'audio e riprova
        log(f"Uscita cambiata -> '{name}': riavvio il sistema audio")
        reinit_done.clear(); reinit_req.set()
        if not reinit_done.wait(15):
            raise RuntimeError("riavvio audio scaduto")
        idx = vc.match_output(name)
        if idx is None:
            raise RuntimeError(f"Uscita predefinita di Windows '{name}' non trovata in PortAudio")
    return idx, name


stop_play = threading.Event()
previewing = False                          # sto leggendo una prova di voce: una più nuova la interrompe


def superseded():
    return previewing and any(vc.SPEAK_DIR.glob("*.preview.txt"))


spk_mode = False                            # vero quando parlo dalle casse (non dalle cuffie)


def stop_playback():
    stop_play.set()


def play(arr, srate, out_idx):
    """Riproduce `arr` (int16) a flusso: così so ESATTAMENTE cosa sta uscendo e lo passo al cancellatore d'eco."""
    pos = [0]
    done = threading.Event()
    stop_play.clear()

    def cb(outdata, frames, t, status):
        n = min(frames, len(arr) - pos[0])
        if stop_play.is_set():
            outdata[:] = 0
            raise sd.CallbackStop
        outdata[:] = 0
        outdata[:n, 0] = arr[pos[0]:pos[0] + n]
        pos[0] += n
        if n < frames:
            raise sd.CallbackStop

    with sd.OutputStream(samplerate=srate, device=out_idx, channels=1, dtype="int16", latency="low",
                         callback=cb, finished_callback=done.set):
        while not done.wait(0.1):
            if superseded():
                stop_play.set()


def say(text, who=0):          # who: la persona del video che sto doppiando (0 = sono io)
    global window_until, barge_active, out_name
    out_idx, out_name = resolve_output()
    b = C["barge_in"]
    head = vc.is_headphones(out_name)
    global spk_mode
    spk_mode = bool(C.get("speaker_barge", True))      # anche con la cuffia: interrompo solo se sento «Claude» (voci di fondo/TV non fermano più la voce)
    barge_active = (b is True) or (b == "auto" and (head or spk_mode))
    LIVE["output"] = out_name
    vc.conv_append("claude", f"{T['speaker'].format(who)}: {text}" if who else text)
    recent_spoken.append((time.time(), norm(text)))
    log(f"Uscita: {out_name} (interruzione {'attiva' if barge_active else 'spenta'})")
    speaking.set()
    try:
        def pieces():                                           # voce e velocità si rileggono a ogni pezzo di frase
            last = None
            for part in lang.segments(text):
                ch = vc.voice_for(who)
                now = (ch["engine"], ch["voice"], vc.cfg()["voice_speed"])
                if now != last:
                    log(f"Voce: {now[0]} / {now[1]} / durata x{now[2]}")
                    last = now
                yield from synth(part, ch)

        for arr, srate in pieces():
            if interrupt.is_set() or superseded():
                break
            fl = max(1, int(srate * 0.05))          # inviluppo reale del volume (blocchi da 50 ms) per l'onda della finestra
            LIVE["out_env"] = [round(float(min(1.0, np.sqrt(np.mean(arr[i:i + fl].astype(np.float32) ** 2)) / 9000.0)), 3)
                               for i in range(0, len(arr), fl)]
            LIVE["out_dt"] = 0.05
            LIVE["out_t0"] = time.time()
            play(arr, srate, out_idx)    # stop_playback() dal ramo barge-in lo fa ritornare subito
            LIVE["out_env"] = []
    finally:
        if not interrupt.is_set():
            time.sleep(0.5)           # lascia svanire l'eco prima di riascoltare
        window_until = 0.0        # finita la mia frase la finestra libera si chiude: il tuo prossimo messaggio deve iniziare con «Claude»
        speaking.clear()          # dopo che parlo NON si apre la finestra: serve sempre «Claude» (altrimenti il mio eco entra come tuo messaggio)


def user_has_floor(strict=False):
    """L'utente sta parlando a Claude: frase in corso, pausa appena fatta, o frasi raccolte con «Rifletto» non ancora inviate."""
    speaking_now = LIVE.get("in_speech") and (LIVE.get("valid") or not LIVE.get("checked"))
    if strict and (LIVE.get("in_speech") or time.time() - LIVE.get("sound_ts", 0) < 6.0):
        return True                  # per le notizie basta che tu stia parlando, anche senza il nome, e una pausa più lunga
    return bool(speaking_now or held or time.time() - LIVE.get("voice_ts", 0) < 3.0)


def wait_for_user(limit=90.0, strict=False):
    """Non parlare sopra chi sta parlando: il discorso andrebbe perso. Con frasi in attesa di «Invia» aspetto quanto serve;
    altrimenti ponytail: tetto fisso, per non restare muti se il microfono sente un rumore continuo."""
    end = time.time() + limit
    while user_has_floor(strict) and (held or time.time() < end) and not stop_flag.is_set():
        time.sleep(0.1)


def speaker_loop():
    while not stop_flag.is_set():
        # una alla volta, e le risposte a ciò che dici passano davanti alla traduzione del video in coda
        files = sorted(vc.SPEAK_DIR.glob("*.txt"), key=lambda p: (p.name.endswith(".video.txt"), p.name))[:1]
        for p in files:
            try:
                text = p.read_text(encoding="utf-8").strip()
                p.unlink(missing_ok=True)
            except OSError:                        # tolta nel frattempo («ferma il video»)
                continue
            if text:
                wait_for_user(300.0, True) if p.name.endswith(".news.txt") else wait_for_user()
                log(f"PARLA: {text[:160]}")
                global previewing
                previewing = p.name.endswith(".preview.txt")
                talking.set()
                set_status("speaking")
                try:
                    person = re.search(r"\.v(\d+)\.video\.txt$", p.name)
                    say(text, int(person.group(1)) if person else 0)
                finally:
                    talking.clear()
                if interrupt.is_set():            # presa di parola: scarta il resto di ciò che stava per dire
                    for q in vc.SPEAK_DIR.glob("*.txt"):
                        if not q.name.endswith(".video.txt"):      # la traduzione del video continua: la ferma solo «ferma il video»
                            q.unlink(missing_ok=True)
                    log("INTERROTTO dall'operatore: scartata la coda vocale")
                    vc.conv_append("note", T["interrupted"])
                    interrupt.clear()
                    set_status("listening")
                    break
                set_status("listening")
        time.sleep(0.25)


# ---------------- ingresso vocale ----------------
set_status("loading")
get_engine(vc.get_choice())       # precarica la voce scelta
log(f"Carico Whisper {C['whisper_model']} su {C['whisper_device']}/{C['whisper_compute']} ...")
whisper = WhisperModel(C["whisper_model"], device=C["whisper_device"], compute_type=C["whisper_compute"])
vad = SileroVoiceActivityDetector()
CH = vad.chunk_samples() if callable(vad.chunk_samples) else vad.chunk_samples
in_dev = vc.find_device(C["mic"], "input")


held = []                            # frasi raccolte con «Rifletto» acceso


def deliver(text, woke_early=False):     # woke_early: «Claude» già riconosciuto nel primo secondo
    global window_until
    words = norm(text)
    if not words:
        return
    if phantom(text) and not (woke_early or strip_wake(text)[1]):
        log(f"SCARTATO (frase inventata dal riconoscimento): {text[:100]}")
        LIVE.update(heard=text, heard_ts=time.time(), outcome="discarded")
        return
    parts = re.split(r"(?<=[.!?])\s+", text.strip())          # in coda a una frase vera Whisper ne inventa altre («Grazie a tutti»)
    while len(parts) > 1 and phantom(parts[-1]):
        parts.pop()
    text = " ".join(parts)
    if echo_like(text):
        log(f"SCARTATO (eco della mia voce): {text[:100]}")
        LIVE.update(heard=text, heard_ts=time.time(), outcome="discarded")
        return
    rest, woke = strip_wake(text)
    if not woke:                       # in una stanza rumorosa le voci di prima si attaccano alla tua: il nome vale anche a inizio di una frase dentro
        said = re.split(r"(?<=[.!?…])\s+", text.strip())
        for i in range(1, len(said)):
            later, found = strip_wake(" ".join(said[i:]))
            if found:
                rest, woke = later, True
                break
    if vc.HOLD.exists():               # «Rifletto»: niente tempo e niente «Claude», si raccoglie fino a «Invia»
        if follow.SELECTION.match(rest.strip()) or follow.COPIED.match(rest.strip()) or not held and follow.SEND.match(rest.strip()):        # «traduci» è un comando: si esegue subito
            return send(rest.strip(), True)
        if rest.strip():
            held.append(rest.strip())
            log(f"IN ATTESA ({len(held)}): {rest[:120]}")
            LIVE.update(heard=" ".join(held), heard_ts=time.time(), outcome="held", held=len(held))
        return
    if follow.answers(rest.strip()):    # la risposta a «In che lingua?» non ha bisogno del nome
        woke = True
    in_window = time.time() < window_until
    woke = woke or woke_early           # la trascrizione intera a volte perde o storpia il nome
    if not (woke or in_window):
        log(f"SCARTATO (nessuna attivazione): {text[:100]}")
        LIVE.update(heard=text, heard_ts=time.time(), outcome="discarded")
        vc.conv_append("discarded", text)
        return
    rest = rest.strip()
    if not rest:                       # solo la parola di attivazione: apre la finestra
        window_until = time.time() + C["conversation_window_s"]
        log("Attivazione senza frase: finestra aperta")
        return
    send(rest, woke)


def flush_held():
    """«Invia», o «Rifletto» spento: le frasi raccolte partono insieme, come un messaggio solo."""
    vc.SEND.unlink(missing_ok=True)
    if held:
        text = " ".join(held)
        held.clear()
        LIVE["held"] = 0
        send(text, True)


def flush_typed():
    """Il testo della casella nella finestra: va alla chat com'è (un link non diventa un comando)."""
    try:
        text = " ".join(vc.TYPED.read_text(encoding="utf-8").split())
        vc.TYPED.unlink()
    except OSError:
        return
    if text:
        send(text, True, typed_by_hand=True)


def send(rest, woke, typed_by_hand=False):
    global window_until
    if woke:                           # la finestra si prolunga SOLO con la parola di attivazione (o dopo che Claude parla): il rumore di fondo non la tiene aperta
        window_until = time.time() + C["conversation_window_s"]
    vc.conv_append("user", rest)       # subito nella cronologia: si vede che ho capito, anche se rispondo dopo
    LIVE["thinking"] = True
    try:
        private, rest, meant = router.understand(rest)
    finally:
        LIVE["thinking"] = False
    router.LOCAL_ONLY.set(private)          # regola senza eccezioni: non va a Claude né a un'altra IA
    woke = woke or private
    said = follow.command(rest) if woke else None
    target = vc.fixed_target()
    direct = bool(target) and not private and not router.addressed(rest)     # «Fisso»: va lì, salvo che tu dica a chi
    if said is None and meant and woke and not direct:     # detto con parole sue: il modello ha capito quale comando è
        said = follow.command(meant)
    if private and said is None:
        found = router.rules(rest)
        said = router.execute(*found) if found else router.answer_self(rest)
        said = T["r_no_claude"] if said is None else said
    if said is not None:
        log(f"CANALE: {rest[:100]} -> {said}")
        if said:
            vc.enqueue_speech(said, dedupe_s=0)
        return
    if direct:
        done = "" if router.type_at(target, rest) else T["fixed_gone"]
    else:
        done = router.handle(rest) if woke and (not typed_by_hand or router.addressed(rest)) else None       # comando al computer: fatto qui, non va a nessuna IA
    if done is not None:
        log(f"COMANDO: {rest[:100]} -> {done or 'fatto'}")
        LIVE.update(heard=rest, heard_ts=time.time(), outcome="sent")
        if done:
            vc.enqueue_speech(done, dedupe_s=0)
        return
    typed = to_web = False
    if not direct and web.wants() and not router.for_claude(rest):   # stai guardando il browser e una scheda è accesa: va alla chat della pagina
        web.send(rest)
        typed = to_web = True
        log(f"AL BROWSER: {rest[:100]}")
    elif not direct and web.needs_link() and not router.for_claude(rest):             # pagina di un'IA non ancora collegata: la collego e la frase la aspetta
        if web.link():
            vc.enqueue_speech(T["web_linking"], dedupe_s=0)
        web.send(rest)
        typed = to_web = True
        log(f"COLLEGO IL BROWSER: {rest[:100]}")
    if not typed and vc.own_claude():     # il mio Claude, sempre acceso: nessuna chat da cercare (anche le frasi di seguito, senza nome)
        try:
            agent.ask(rest, typed_by_hand)
            typed = True
        except Exception as e:
            log(f"ERRORE Claude interno: {e!r} -> passo alle chat")
    if not typed and C.get("type_into_focus", True) and woke:       # solo con «Claude»: un messaggio digitato conta come TUO, il rumore di fondo no
        try:
            if not typer.focused_chat_is_listening():  # chat col focus senza ascolto attivo: la sveglio digitando
                typed, info = typer.type_into_focus(f"[voce] {rest}")
                log(f"DIGITATO nella chat «{info}»: {rest[:100]}" if typed else f"DIGITAZIONE non fatta: {info} -> uso il Monitor")
        except Exception as e:
            log(f"ERRORE digitazione: {e!r} -> uso il Monitor")
    if not typed and woke:
        try:
            if not any(vc.watcher_alive(s) for s in vc.sessions_load()):     # nessuna chat in ascolto
                said = router.no_chat(rest)
                typed = True
                log(f"SENZA CHAT: {rest[:100]} -> {said or 'digitato in VS Code'}")
                if said:
                    vc.enqueue_speech(said, dedupe_s=0)
        except Exception as e:
            log(f"ERRORE senza chat: {e!r} -> resta in coda")
    if not typed:
        with open(vc.INBOX, "a", encoding="utf-8") as f:
            f.write(f"[voce#{int(time.time() * 1000)}] {rest}\n")   # numero = ms: serve a non rielaborare due volte la stessa frase
    with open(vc.HISTORY, "a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": time.time(), "text": rest, "woke": woke}, ensure_ascii=False) + "\n")
    log(f"INVIATO: {rest[:160]}")
    LIVE.update(heard=rest, heard_ts=time.time(), outcome="sent")
    if C.get("ack_phrases") and not speaking.is_set():     # «ricevuto» immediato: non sembra che il programma non reagisca
        global ack_n
        ack_n += 1
        vc.enqueue_speech(C["ack_phrases"][ack_n % len(C["ack_phrases"])], dedupe_s=0)
    elif C.get("router") and not speaking.is_set():        # con lo smistamento dico dove è andata
        vc.enqueue_speech(T["r_ask" if to_web else "r_claude"], dedupe_s=0)


def transcribe(pcm, strict=True):
    audio = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
    segs, _ = whisper.transcribe(
        audio, language=C["language"], beam_size=5, condition_on_previous_text=False,
        vad_filter=False, initial_prompt=vc.cfg()["prompt_hint"],
    )
    keep, dropped = [], []
    for s in segs:                     # scarta ciò di cui Whisper stesso è poco sicuro (rumore, TV, allucinazioni)
        if strict and (s.no_speech_prob > C["max_no_speech_prob"] or s.avg_logprob < C["min_avg_logprob"]):
            dropped.append(f"{s.text.strip()} [nsp={s.no_speech_prob:.2f} lp={s.avg_logprob:.2f}]")
        else:
            keep.append(s.text.strip())
    if dropped:
        log(f"SCARTATO (poco sicuro): {' | '.join(dropped)[:200]}")
    return " ".join(keep).strip()


def watch_shift():
    """Con «Rifletto» acceso un tocco di Maiusc vale «Invia». Solo un tocco breve e da solo: maiuscole e Maiusc+clic no."""
    key = ctypes.windll.user32.GetAsyncKeyState
    others = [vk for vk in range(1, 255) if vk not in (0x10, 0xA0, 0xA1)]      # tutto tranne i tre codici di Maiusc
    since, alone = 0.0, False
    while not stop_flag.is_set():
        time.sleep(0.02)
        if not vc.HOLD.exists():
            since = 0.0
            continue
        used = any([key(vk) & 0x8001 for vk in others])      # lista: leggo tutti, così il «premuto da prima» si azzera
        if key(0x10) & 0x8000:
            if not since:
                since, alone = time.time(), True
            alone = alone and not used
        elif since:
            if alone and not used and time.time() - since < 0.5:
                vc.SEND.touch()
            since = 0.0


# le frasi si eseguono una alla volta, fuori dall'ascolto: capire può richiedere mezzo minuto (modello che si carica) e intanto
# la finestra deve restare viva e il microfono aperto
orders = concurrent.futures.ThreadPoolExecutor(1)


def carry_out(text, early):
    try:
        deliver(text, early)
    except Exception as e:  # noqa: BLE001 — un errore in una frase non deve sparire in silenzio
        log(f"ERRORE frase: {e!r}")


def listen_loop():
    global window_until
    q = collections.deque()
    lock = threading.Lock()

    def cb(indata, frames, t, status):
        if status:
            log(f"audio status: {status}")
        with lock:
            q.append(bytes(indata))

    pre = collections.deque(maxlen=int(0.4 * SR / CH))
    roll = collections.deque(maxlen=int(1.5 * SR / CH))     # ultimi 1,5 s di microfono mentre parlo (controllo di «Claude» in continuo)
    roll_n, roll_step = 0, max(1, int(0.3 * SR / CH))
    roll_min = int(1.0 * SR / CH)                           # almeno 1 s di audio prima di trascrivere
    n_live = 0
    buf, in_speech, silence, speech_chunks, barge = [], False, 0, 0, 0
    checked = False                    # verdetto 'messaggio valido?' già dato per la frase in corso
    early = False                      # «Claude» riconosciuto all'inizio della frase in corso
    chk_n = 0                          # tentativi di cercare «Claude» nella frase in corso
    LIVE.update(valid=False, checked=False)
    sil_max = int(C["silence_end_s"] * SR / CH)
    vc.SEND.unlink(missing_ok=True)
    vc.TYPED.unlink(missing_ok=True)
    follow.start(log, whisper)
    set_status("listening")
    log(f"In ascolto. Parola di attivazione: {C['wake_name']}")
    with sd.RawInputStream(samplerate=SR, channels=1, dtype="int16", blocksize=CH, device=in_dev, callback=cb):
        while not stop_flag.is_set() and not reinit_req.is_set():
            with lock:
                chunk = q.popleft() if q else None
            if chunk is None:
                time.sleep(0.01)
                continue
            n_live += 1
            if n_live % 6 == 0:                # ~ogni 190 ms
                LIVE["level"] = float(min(1.0, np.sqrt(np.mean(np.frombuffer(chunk, dtype=np.int16).astype(np.float32) ** 2)) / 6000.0))
                LIVE["in_speech"] = in_speech
                write_live()
                if not in_speech and (vc.SEND.exists() or (held and not vc.HOLD.exists())):
                    flush_held()
                if vc.TYPED.exists():
                    flush_typed()
            if vc.MUTE.exists():               # microfono spento: ciò che arriva si butta (la casella di testo resta)
                if in_speech or roll or pre:
                    buf, in_speech, silence, speech_chunks, checked = [], False, 0, 0, False
                    LIVE.update(valid=False, checked=False, in_speech=False); vad.reset(); pre.clear(); roll.clear()
                LIVE["level"] = 0.0
                if n_live % 6:
                    continue
                LIVE["in_speech"] = False
                write_live()
                continue
            if not speaking.is_set():
                roll.clear()
            elif spk_mode and (not in_speech or not interrupt.is_set()):
                if in_speech:      # segmento già aperto da rumore di fondo prima che io parlassi: lo azzero, altrimenti il controllo di «Claude» resta saltato
                    buf, in_speech, silence, speech_chunks, checked = [], False, 0, 0, False
                    LIVE.update(valid=False, checked=False); vad.reset(); pre.clear()
                # casse: il microfono sente anche me. Ogni mezzo secondo trascrivo gli ultimi 2 s: se NON è ciò che sto dicendo io
                # (o c'è «Claude» che non è mia), stai parlando tu -> mi fermo e quel che hai detto resta l'inizio del tuo messaggio.
                roll.append(chunk)
                roll_n += 1
                if roll_n % roll_step == 0 and len(q) < roll_step and len(roll) >= roll_min and not interrupt.is_set():   # con arretrato non trascrivo: prima recupero, o lo stop arriva secondi dopo
                    pcm = b"".join(roll)
                    if np.sqrt(np.mean((np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0) ** 2)) > float(C.get("spk_min_rms", 0.01)):
                        try:
                            heard = transcribe(pcm, strict=False)   # il microfono sente anche me: Whisper è poco sicuro anche se «Claude» c'è; basta cercare quella parola
                        except Exception as e:
                            log(f"ERRORE trascrizione durante la mia voce: {e!r}"); heard = ""
                        # Con le casse il riconoscimento storpia la mia voce rientrata dal microfono: il confronto col testo che dico non basta.
                        # Mi fermo quindi solo se sento «Claude» (e non è un mio stesso eco).
                        # Il nome ferma la mia voce ovunque stia nella finestra (prima ci sono le mie parole); ma se la frase che sto
                        # dicendo lo contiene («Voice Operator»), è il mio eco e non conta.
                        said = bool(heard) and lang.says(heard, C["wake_words"]) and not phantom(heard) and not (
                            recent_spoken and lang.own_echo(heard, " ".join(recent_spoken[-1][1]) + " " + vc.cfg()["prompt_hint"], C["wake_words"])) and not (
                            recent_spoken and lang.says(" ".join(recent_spoken[-1][1]), C["wake_words"]))
                        if heard:
                            log(f"(mentre parlo) sento: {heard[:80]!r} nome={said}")
                        if said and vc.HOLD.exists():      # «Rifletto»: mi zittisco e basta, il resto lo detti tu
                            interrupt.set(); stop_playback()
                            log(f"STOP a voce: «{heard[:60]}»")
                            roll.clear()
                        elif said:
                            interrupt.set(); stop_playback()
                            log(f"PRESA DI PAROLA (casse): sento «{heard[:60]}»: interrompo")
                            in_speech, silence, speech_chunks, buf, barge = True, 0, len(roll), list(roll), 0
                            roll.clear()
                            window_until = time.time() + C["conversation_window_s"]
                            checked = True; LIVE.update(valid=True, checked=True)
                continue
            if speaking.is_set() and not in_speech:
                if not barge_active:
                    q.clear(); buf, in_speech, silence, speech_chunks = [], False, 0, 0; vad.reset(); pre.clear()
                    continue
                # cuffia: ascolto anche mentre parlo; voce continua per N blocchi = presa di parola
                pre.append(chunk)
                barge = barge + 1 if vad(chunk) >= C["vad_threshold"] else 0
                if barge >= C["barge_in_chunks"]:
                    interrupt.set(); stop_playback()
                    log("PRESA DI PAROLA: interrompo la voce")
                    in_speech, silence, speech_chunks, buf, barge = True, 0, barge, list(pre), 0
                    window_until = time.time() + C["conversation_window_s"]   # ha preso la parola: è un messaggio valido
                    checked = True; LIVE.update(valid=True, checked=True)
                continue
            p = vad(chunk)
            LIVE["vad"] = float(p)
            if not in_speech:
                pre.append(chunk)
                if p >= C["vad_threshold"]:
                    in_speech, silence, speech_chunks = True, 0, 1
                    buf = list(pre)
                    ok = time.time() < window_until or vc.HOLD.exists()     # conversazione aperta o «Rifletto» = valido subito; altrimenti decide «Claude»
                    checked = ok; LIVE.update(valid=ok, checked=ok)
                    chk_n, early = 0, False
            else:
                buf.append(chunk)
                if p >= C["vad_threshold"]:
                    silence, speech_chunks = 0, speech_chunks + 1
                else:
                    silence += 1
                dur = len(buf) * CH / SR
                if not checked and dur >= C["prefix_check_s"] * (chk_n + 1):
                    # verdetto anticipato: trascrivo solo l'inizio per sapere se c'è «Claude» (serve all'onda della finestra)
                    try:
                        head = transcribe(b"".join(buf), strict=False)   # 1 s di audio: Whisper è poco sicuro anche se giusto; qui serve solo cercare «Claude»
                    except Exception as e:
                        log(f"ERRORE trascrizione prefisso: {e!r}"); head = ""
                    ok = strip_wake(head)[1]
                    early = early or ok
                    chk_n += 1
                    log(f"PREFISSO ({dur:.1f}s): {head[:60]} -> {'valido' if ok else 'ignorato'}")
                    # senza «Claude» si riprova ogni secondo (fino a 5 volte): il primo secondo può essere un'allucinazione di Whisper
                    # o rumore, e la tua frase arriva dopo. Verdetto «ignorata» solo dopo l'ultimo tentativo.
                    checked = ok or chk_n >= 5; LIVE.update(valid=ok, checked=checked)
                if silence >= sil_max or dur >= C["max_speech_s"] or vc.SEND.exists():      # «Invia» chiude la frase in corso
                    if speech_chunks * CH / SR >= C["min_speech_s"]:
                        set_status("transcribing")
                        t0 = time.time()
                        try:
                            text = transcribe(b"".join(buf))
                        except Exception as e:      # errore esplicito, non muto
                            log(f"ERRORE trascrizione: {e!r}")
                            text = ""
                        log(f"HEARD ({time.time()-t0:.1f}s, {dur:.1f}s audio): {text}")
                        orders.submit(carry_out, text, early)
                        if LIVE.get("valid"):
                            LIVE["voice_ts"] = time.time()     # se riprendi dopo una pausa breve, non ti parlo sopra
                        set_status("listening")
                    LIVE["sound_ts"] = time.time()          # hai appena detto qualcosa, col nome o senza
                    buf, in_speech, silence, speech_chunks = [], False, 0, 0
                    checked = False; LIVE.update(valid=False, checked=False)
                    vad.reset(); pre.clear()


def prepare(limit=120):
    """Prima di mettermi in ascolto carico tutto ciò che serve: «In ascolto» vuol dire che puoi parlare e rispondo subito."""
    try:
        if T["kokoro_voices"] and (vc.HOME / "models" / "kokoro-v1.0.onnx").exists():
            get_engine({"engine": "kokoro", "voice": T["kokoro_voices"][0][0]})     # il cambio voce da menu è subito pronto
        if vc.own_claude():
            agent.prepare()
        if not (vc.cfg()["router"] and router.available()):
            return
        began = time.time()
        while time.time() - began < limit and not stop_flag.is_set():
            set_status("loading")                                                  # la finestra vede che sono vivo
            router.start()
            if router.request([{"role": "user", "content": "ok"}], 1, timeout=3) is not None:
                router.understand("che ore sono")                                  # la prima comprensione è la più lenta
                log(f"Modello locale pronto in {time.time() - began:.0f} s")
                return
            time.sleep(1)
        log("Modello locale non pronto: ascolto lo stesso")
    except Exception as e:  # noqa: BLE001 — meglio ascoltare senza un pezzo che non partire
        log(f"ERRORE preparazione: {e!r}")


if __name__ == "__main__":
    if vc.PIDFILE.exists():
        try:
            old = int(vc.PIDFILE.read_text())
        except ValueError:
            old = 0
        if old and vc.pid_alive(old):
            print(f"Già in esecuzione (pid {old})"); sys.exit(1)
    vc.PIDFILE.write_text(str(os.getpid()))
    threading.Thread(target=speaker_loop, daemon=True).start()
    threading.Thread(target=watch_shift, daemon=True).start()
    try:
        web.serve()                    # estensione del browser (web/extension)
        if vc.cfg()["router"]:
            router.start()             # carica subito il modello piccolo, se installato
    except OSError as e:
        log(f"Ponte web non avviato: {e!r}")
    prepare()
    try:
        while not stop_flag.is_set():
            listen_loop()
            if reinit_req.is_set():                    # riavvio di PortAudio per vedere i dispositivi nuovi
                sd._terminate(); sd._initialize()
                in_dev = vc.find_device(C["mic"], "input")
                reinit_req.clear(); reinit_done.set()
                log("Sistema audio riavviato")
    except KeyboardInterrupt:
        pass
    except Exception as e:
        log(f"ERRORE FATALE: {e!r}")
        raise
    finally:
        stop_flag.set(); set_status("stopped"); vc.PIDFILE.unlink(missing_ok=True)
