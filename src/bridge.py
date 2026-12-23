"""Ponte vocale: microfono -> Whisper (locale) -> inbox.txt ; coda speak/ -> Piper (locale) -> altoparlanti.

Un solo processo, perché il microfono va spento mentre Claude parla (niente eco).
Nessun ripiego silenzioso: se un modello o un dispositivo manca, esce con errore esplicito nel log.
"""
import collections
import datetime
import difflib
import json
import os
import re
import sys
import threading
import time

import voice_common as vc
import typer

vc.ensure_dirs()
vc.add_cuda_dlls()
import numpy as np  # noqa: E402
import sounddevice as sd  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402
from pysilero_vad import SileroVoiceActivityDetector  # noqa: E402
from piper import PiperVoice  # noqa: E402
from piper.config import SynthesisConfig  # noqa: E402

C = vc.cfg()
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


def set_status(state, **extra):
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
    if state:
        LIVE["state"] = state
    tmp = vc.LIVE.with_suffix(".tmp")
    try:
        tmp.write_text(json.dumps(LIVE, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, vc.LIVE)
    except OSError:
        pass


_UN = "zero uno due tre quattro cinque sei sette otto nove dieci undici dodici tredici quattordici quindici sedici diciassette diciotto diciannove".split()
_TENS = {2: "venti", 3: "trenta", 4: "quaranta", 5: "cinquanta", 6: "sessanta", 7: "settanta", 8: "ottanta", 9: "novanta"}


def _num_it(n):
    """Numero 0-99 in lettere (Whisper scrive «1, 2, 3», io dico «uno, due, tre»: vanno confrontati alla pari)."""
    if n < 20:
        return _UN[n]
    t, u = divmod(n, 10)
    base = _TENS[t]
    if u == 0:
        return base
    if u in (1, 8):
        base = base[:-1]
    return base + ("tre" if u == 3 else _UN[u])


def norm(s):
    return [_num_it(int(w)) if w.isdigit() and int(w) < 100 else w for w in re.sub(r"[^\w\s]", " ", s.lower()).split()]


recent_spoken = collections.deque(maxlen=8)   # (istante, parole) di ciò che ho detto io: serve a riconoscere il mio stesso eco


def phantom(text):
    """True se la trascrizione è una delle frasi che Whisper INVENTA quando sente solo rumore o eco («Grazie.», «Grazie a tutti»)."""
    t = " ".join(norm(text))
    return bool(t) and any(t == p or t.startswith(p + " ") and len(t.split()) <= len(p.split()) + 1 for p in C["phantoms"])


def echo_like(text):
    """True se la frase sentita è (in gran parte) ciò che Claude ha appena detto: eco delle casse nel microfono.
    Misura: quante parole sentite compaiono, nello stesso ordine, in una mia frase recente."""
    w = norm(text)
    if not w:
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
    """Ritorna (testo_senza_wake, trovato). Nelle prime 3 parole vale ogni variante di C["wake_words"] ("Claude, ...", "Ok Claude, ...").
    Dopo la terza parola («... Claude, ...») valgono solo le varianti CHIARE: parole comuni come «operatore» o «closed» non attivano a metà frase."""
    words = norm(text)
    for i, w in enumerate(words[:3]):
        if w in C["wake_words"]:
            m = re.search(r"\b" + re.escape(w) + r"\b\W*", text, re.IGNORECASE)
            rest = text[m.end():] if m else text
            return rest.lstrip(" ,.:;!-"), True
    for w in words[3:]:
        if w in _WAKE_MID and w in C["wake_words"]:
            m = re.search(r"\W*\b" + re.escape(w) + r"\b\W*", text, re.IGNORECASE)
            if m:
                return (text[:m.start()].rstrip() + " " + text[m.end():].lstrip(" ,.:;!-")).strip(), True
    return text, False


_WAKE_MID = ("claude", "clod", "clode", "klaud", "claudio")   # varianti non ambigue, valide in qualsiasi punto della frase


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
    if ch["engine"] == "piper":
        for chunk in eng.synthesize(text, syn_cfg):
            yield chunk.audio_int16_array, chunk.sample_rate
        return
    for sent in [s for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]:
        s, sr = eng.create(sent, voice=ch["voice"], speed=1.0 / float(C["voice_speed"]), lang="it")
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
syn_cfg = SynthesisConfig(length_scale=float(C["voice_speed"]))


stop_play = threading.Event()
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
        outdata[:n, 0] = arr[pos[0]:pos[0] + n]
        outdata[n:] = 0
        pos[0] += n
        if n < frames:
            raise sd.CallbackStop

    with sd.OutputStream(samplerate=srate, device=out_idx, channels=1, dtype="int16", latency="low",
                         callback=cb, finished_callback=done.set):
        done.wait()


def say(text):
    global window_until, barge_active, out_name
    out_idx, out_name = resolve_output()
    b = C["barge_in"]
    head = vc.is_headphones(out_name)
    global spk_mode
    spk_mode = bool(C.get("speaker_barge", True))      # anche con la cuffia: interrompo solo se sento «Claude» (voci di fondo/TV non fermano più la voce)
    barge_active = (b is True) or (b == "auto" and (head or spk_mode))
    LIVE["output"] = out_name
    vc.conv_append("claude", text)
    recent_spoken.append((time.time(), norm(text)))
    log(f"Uscita: {out_name} (interruzione {'attiva' if barge_active else 'spenta'})")
    speaking.set()
    try:
        ch = vc.get_choice()                                    # la voce si cambia dal menu, senza riavviare
        log(f"Voce: {ch['engine']} / {ch['voice']}")
        for arr, srate in synth(text, ch):
            if interrupt.is_set():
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


def speaker_loop():
    while not stop_flag.is_set():
        files = sorted(p for p in vc.SPEAK_DIR.glob("*.txt"))
        for p in files:
            try:
                text = p.read_text(encoding="utf-8").strip()
            finally:
                p.unlink(missing_ok=True)
            if text:
                log(f"PARLA: {text[:160]}")
                set_status("speaking")
                say(text)
                if interrupt.is_set():            # presa di parola: scarta il resto di ciò che stava per dire
                    for q in vc.SPEAK_DIR.glob("*.txt"):
                        q.unlink(missing_ok=True)
                    log("INTERROTTO dall'operatore: scartata la coda vocale")
                    vc.conv_append("note", "(interrotto da te: il resto non è stato detto)")
                    interrupt.clear()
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


def deliver(text):
    global window_until
    words = norm(text)
    if not words:
        return
    if phantom(text) and not strip_wake(text)[1]:
        log(f"SCARTATO (frase inventata dal riconoscimento): {text[:100]}")
        LIVE.update(heard=text, heard_ts=time.time(), outcome="discarded")
        return
    if echo_like(text):
        log(f"SCARTATO (eco della mia voce): {text[:100]}")
        LIVE.update(heard=text, heard_ts=time.time(), outcome="discarded")
        return
    in_window = time.time() < window_until
    rest, woke = strip_wake(text)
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
    if woke:                           # la finestra si prolunga SOLO con la parola di attivazione (o dopo che Claude parla): il rumore di fondo non la tiene aperta
        window_until = time.time() + C["conversation_window_s"]
    typed = False
    if C.get("type_into_focus", True) and woke:       # solo con «Claude»: un messaggio digitato conta come TUO, il rumore di fondo no
        try:
            if not typer.focused_chat_is_listening():  # chat col focus senza ascolto attivo: la sveglio digitando
                typed, info = typer.type_into_focus(f"[voce] {rest}")
                log(f"DIGITATO nella chat «{info}»: {rest[:100]}" if typed else f"DIGITAZIONE non fatta: {info} -> uso il Monitor")
        except Exception as e:
            log(f"ERRORE digitazione: {e!r} -> uso il Monitor")
    if not typed:
        with open(vc.INBOX, "a", encoding="utf-8") as f:
            f.write(f"[voce#{int(time.time() * 1000)}] {rest}\n")   # numero = ms: serve a non rielaborare due volte la stessa frase
    with open(vc.HISTORY, "a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": time.time(), "text": rest, "woke": woke}, ensure_ascii=False) + "\n")
    log(f"INVIATO: {rest[:160]}")
    LIVE.update(heard=rest, heard_ts=time.time(), outcome="sent")
    vc.conv_append("user", rest)
    if C.get("ack_phrases") and not speaking.is_set():     # «ricevuto» immediato: non sembra che il programma non reagisca
        global ack_n
        ack_n += 1
        vc.enqueue_speech(C["ack_phrases"][ack_n % len(C["ack_phrases"])], dedupe_s=0)


def transcribe(pcm, strict=True):
    audio = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
    segs, _ = whisper.transcribe(
        audio, language=C["language"], beam_size=1, condition_on_previous_text=False,
        vad_filter=False, initial_prompt=C["prompt_hint"],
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
    chk_n = 0                          # tentativi di cercare «Claude» nella frase in corso
    LIVE.update(valid=False, checked=False)
    sil_max = int(C["silence_end_s"] * SR / CH)
    set_status("listening")
    log(f"In ascolto. Parola di attivazione: {C['wake_words'][0]}")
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
                if roll_n % roll_step == 0 and len(roll) >= roll_min and not interrupt.is_set():
                    pcm = b"".join(roll)
                    if np.sqrt(np.mean((np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0) ** 2)) > float(C.get("spk_min_rms", 0.01)):
                        try:
                            heard = transcribe(pcm, strict=False)   # il microfono sente anche me: Whisper è poco sicuro anche se «Claude» c'è; basta cercare quella parola
                        except Exception as e:
                            log(f"ERRORE trascrizione durante la mia voce: {e!r}"); heard = ""
                        # Con le casse il riconoscimento storpia la mia voce rientrata dal microfono: il confronto col testo che dico non basta.
                        # Mi fermo quindi solo se sento «Claude» (e non è un mio stesso eco).
                        strange = bool(heard) and strip_wake(heard)[1] and not phantom(heard) and not echo_like(heard)
                        if heard:
                            log(f"(mentre parlo) sento: {heard[:80]!r} wake={strip_wake(heard)[1]} phantom={phantom(heard)} eco={echo_like(heard)}")
                        if strange:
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
                    ok = time.time() < window_until            # conversazione aperta = valido subito; altrimenti decide la parola di attivazione
                    checked = ok; LIVE.update(valid=ok, checked=ok)
                    chk_n = 0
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
                    chk_n += 1
                    log(f"PREFISSO ({dur:.1f}s): {head[:60]} -> {'valido' if ok else 'ignorato'}")
                    # senza «Claude» si riprova ogni secondo (fino a 5 volte): il primo secondo può essere un'allucinazione di Whisper
                    # o rumore, e la tua frase arriva dopo. Verdetto «ignorata» solo dopo l'ultimo tentativo.
                    checked = ok or chk_n >= 5; LIVE.update(valid=ok, checked=checked)
                if silence >= sil_max or dur >= C["max_speech_s"]:
                    if speech_chunks * CH / SR >= C["min_speech_s"]:
                        set_status("transcribing")
                        t0 = time.time()
                        try:
                            text = transcribe(b"".join(buf))
                        except Exception as e:      # errore esplicito, non muto
                            log(f"ERRORE trascrizione: {e!r}")
                            text = ""
                        log(f"HEARD ({time.time()-t0:.1f}s, {dur:.1f}s audio): {text}")
                        deliver(text)
                        set_status("listening")
                    buf, in_speech, silence, speech_chunks = [], False, 0, 0
                    checked = False; LIVE.update(valid=False, checked=False)
                    vad.reset(); pre.clear()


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
    if (vc.HOME / "models" / "kokoro-v1.0.onnx").exists():          # precarico Kokoro in sottofondo: il cambio voce da menu è subito pronto
        threading.Thread(target=lambda: get_engine({"engine": "kokoro", "voice": "if_sara"}), daemon=True).start()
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
