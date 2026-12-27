"""Voce per Claude Code — parti comuni (percorsi, configurazione, DLL CUDA).

Il codice vive nel plugin (CODE); modelli, configurazione e stato vivono in DATA, fuori dal plugin,
così un aggiornamento non li cancella. DATA = %LOCALAPPDATA%\\VoiceOperator (o la variabile VOICE_OPERATOR_HOME).
Tutto il riconoscimento e la sintesi vocale girano in locale: l'audio non esce dal PC.
"""
import datetime
import re
import json
import os
import pathlib
import shutil
import time

from lang import LANGS, norm

CODE = pathlib.Path(__file__).resolve().parent
HOME = pathlib.Path(os.environ.get("VOICE_OPERATOR_HOME")
                    or pathlib.Path(os.environ.get("LOCALAPPDATA") or pathlib.Path.home() / "AppData" / "Local") / "VoiceOperator")
RUN = HOME / "run"
SPEAK_DIR = RUN / "speak"
INBOX = RUN / "inbox.txt"          # righe "[voce] testo" seguite dal Monitor di Claude
HISTORY = RUN / "history.jsonl"    # storico completo (con orari)
LOG = RUN / "bridge.log"
PIDFILE = RUN / "bridge.pid"
STATUS = RUN / "status.json"
TYPED = RUN / "typed.txt"           # testo scritto o incollato nella finestra: il ponte lo invia
CONV = RUN / "conversation.jsonl"  # cronologia completa (tu, Claude, scartate): la legge la finestra Voice Operator
HOLD = RUN / "hold.flag"           # «Rifletto» acceso: le frasi si raccolgono e partono solo con «Invia»
MUTE = RUN / "mute.flag"           # microfono spento dall'icona nella finestra
SEND = RUN / "send.flag"           # «Invia» premuto nella finestra
LIVE = RUN / "live.json"          # stato in tempo reale per la finestra Voice Operator

# Le chiavi che dipendono dalla lingua (parole di attivazione, voce, frasi) stanno in lang.py.
DEFAULT_CFG = {
    "wake_name": "Claude",          # parola di attivazione, si cambia dal menu della finestra
    "follow_list": [],              # canali già seguiti: stanno nel menu «Segui canale»
    "translate_to": "he", "local_translate": True, "reference": "claude", "translate_model": "haiku",     # modello di Claude che traduce i canali
    "own_claude": True,             # il programma tiene il suo Claude in sottofondo (agent.py); False = si aggancia alle chat
    "fixed_point": None,   # «Fisso»: il punto che hai cliccato; ogni richiesta viene scritta lì, salvo che tu dica diversamente
    "agent_model": "sonnet",        # il suo modello; "agent_cwd" in config.json sceglie la cartella in cui lavora
    "follow": [],                   # canali Telegram pubblici seguiti: i messaggi nuovi si leggono tradotti
    "router": False,                # comandi al computer (router.py): si accende dal menu della finestra
    "language": "it",               # "it" | "en": si cambia con `voice.ps1 lang <codice>` o dal menu della finestra
    # Dopo un'attivazione (o dopo che Claude ha finito di parlare) si può continuare senza ridirla.
    "conversation_window_s": 25,
    "mic": "",                      # sottostringa del nome dispositivo; vuoto = predefinito di Windows
    "speaker": "",                  # idem per l'uscita
    "whisper_model": "large-v3-turbo",
    "whisper_device": "cuda",       # "cuda" | "cpu" (nessun ripiego automatico: se fallisce lo dice)
    "whisper_compute": "float16",
    "voice_speed": 1.0,             # >1 = più lento (length_scale di Piper)
    # Barge-in: ascolta anche mentre Claude parla e lo interrompe. SOLO con cuffia chiusa (con gli altoparlanti si sentirebbe da solo).
    "barge_in": "auto",             # "auto" = attivo solo se l'uscita corrente è una cuffia; true/false = forzato
    "barge_in_chunks": 8,           # blocchi da 32 ms di voce continua = ~0,25 s
    "max_no_speech_prob": 0.6,       # sopra: probabilmente non è parlato
    "min_avg_logprob": -1.0,         # sotto: Whisper non è sicuro di ciò che ha capito
    "prefix_check_s": 1.0,           # dopo quanti secondi di voce si controlla se c'è «Claude» (l'onda parte solo se valido)
    "type_into_focus": True,     # se la chat col focus NON ha un ascolto attivo, digito io la frase (solo con «Claude» all'inizio; solo se la scheda attiva è una chat)
    "speaker_barge": True,      # casse: interrompi parlando sopra la mia voce (trascrivo il microfono e confronto con ciò che dico)
    "spk_min_rms": 0.01,
    "vad_threshold": 0.5,
    "silence_end_s": 0.9,           # pausa che chiude la frase
    "min_speech_s": 0.4,
    "max_speech_s": 30.0,
}


def _user_cfg():
    p = HOME / "config.json"
    return json.loads(p.read_text(encoding="utf-8-sig")) if p.exists() else {}      # tollera il BOM di Blocco note/PowerShell


def cfg():
    user = _user_cfg()
    lang = user.get("language", DEFAULT_CFG["language"])
    c = {**DEFAULT_CFG, **LANGS.get(lang, LANGS["en"])["cfg"], **user}
    name = c["wake_name"] = (str(c["wake_name"]).split() or ["Claude"])[0]
    if name.lower() != "claude":     # con Claude restano le varianti di come Whisper lo scrive
        c["wake_words"] = [name] if any("\u4e00" <= ch <= "\u9fff" for ch in name) else norm(name, lang)
        c["prompt_hint"] = c["prompt_hint"].replace("Claude", name)
    if c.get("user_name") and "welcome_message" not in user:     # il saluto ti chiama per nome, in ogni lingua
        c["welcome_message"] = LANGS.get(lang, LANGS["en"])["hello_name"].format(c["user_name"])
    return c


def tr():
    """Testi della lingua scelta."""
    return LANGS.get(cfg()["language"], LANGS["en"])


def download_voices(code):
    import urllib.request
    models = HOME / "models"
    models.mkdir(parents=True, exist_ok=True)
    for path in LANGS[code]["voices"]:
        for suffix in (".onnx.json", ".onnx"):
            out = models / (path.split("/")[-1] + suffix)
            if not out.exists():
                print(f"Downloading {out.name}", flush=True)
                part = out.with_name(out.name + ".part")
                urllib.request.urlretrieve(f"https://huggingface.co/rhasspy/piper-voices/resolve/main/{path}{suffix}", part)
                part.replace(out)


def set_language(code):
    """Scarica le voci mancanti, poi scrive la lingua in config.json mettendo da parte le personalizzazioni di ogni lingua."""
    if code not in LANGS:
        raise SystemExit(f"Unknown language '{code}'. Available: {', '.join(LANGS)}")
    download_voices(code)
    user = _user_cfg()
    old = user.get("language", DEFAULT_CFG["language"])
    if old != code:
        saved = user.setdefault("per_language", {})
        keep = saved.setdefault(old, {})
        for k in LANGS[code]["cfg"]:
            if k in user and user[k] not in ("", []):       # «spento» vale in tutte le lingue
                keep[k] = user.pop(k)
        user.update(saved.pop(code, {}))
    user["language"] = code
    HOME.mkdir(parents=True, exist_ok=True)
    (HOME / "config.json").write_text(json.dumps(user, ensure_ascii=False, indent=2), encoding="utf-8")


def version():
    """La versione dichiarata dal plugin (.claude-plugin/plugin.json)."""
    try:
        return json.loads((CODE.parent / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        return "?"


def set_option(key, value):
    HOME.mkdir(parents=True, exist_ok=True)
    (HOME / "config.json").write_text(json.dumps({**_user_cfg(), key: value}, ensure_ascii=False, indent=2), encoding="utf-8")


def own_claude():
    """True se le frasi per Claude vanno al processo del programma e le chat restano fuori."""
    return bool(cfg()["own_claude"] and shutil.which("claude"))


def fixed_target():
    """Il punto cliccato dove va ogni richiesta con «Fisso» acceso; None se è spento."""
    return cfg()["fixed_point"]


def set_user_name(name):
    """Il nome con cui l'assistente ti saluta; un saluto scritto a mano in precedenza lascia il posto a questo."""
    user = {**_user_cfg(), "user_name": name}
    if name:
        user.pop("welcome_message", None)
    HOME.mkdir(parents=True, exist_ok=True)
    (HOME / "config.json").write_text(json.dumps(user, ensure_ascii=False, indent=2), encoding="utf-8")


def set_wake_name(name):
    set_option("wake_name", name)


def add_cuda_dlls():
    """Rende visibili a ctranslate2 le DLL cuBLAS/cuDNN installate nel venv (pacchetti nvidia-*)."""
    import site
    roots = [pathlib.Path(p) for p in site.getsitepackages()]
    for r in roots:
        nv = r / "nvidia"
        if nv.is_dir():
            for b in nv.glob("*/bin"):
                os.add_dll_directory(str(b))
                os.environ["PATH"] = str(b) + os.pathsep + os.environ.get("PATH", "")


def pid_alive(pid):
    """Il processo `pid` esiste? (os.kill(pid, 0) NON funziona su Windows: solleva SystemError.)"""
    import ctypes
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x1000, False, int(pid))      # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    try:
        code = ctypes.c_ulong()
        return bool(k.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == 259   # STILL_ACTIVE
    finally:
        k.CloseHandle(h)


def enqueue_speech(text, dedupe_s=90, preview=False, news=False, video=False, who=0):   # news: notizia di un canale, aspetta che tu abbia finito   # dedupe_s=0: parla sempre; preview: prova di voce, conta solo l'ultima
    """Accoda `text` alla voce. Lo stesso testo entro `dedupe_s` secondi parla UNA volta sola
    (aggancio Stop e comando `say` possono scattare entrambi per la stessa risposta)."""
    import hashlib
    import time as _t
    text = (text or "").strip()
    if not text:
        return False
    h = hashlib.sha1(text.encode("utf-8")).hexdigest()
    mark = RUN / "last-spoken.json"
    try:
        m = json.loads(mark.read_text(encoding="utf-8"))
        if m.get("sha1") == h and _t.time() - m.get("ts", 0) < dedupe_s:
            return False
    except (OSError, ValueError):
        pass
    RUN.mkdir(exist_ok=True)
    SPEAK_DIR.mkdir(exist_ok=True)
    mark.write_text(json.dumps({"sha1": h, "ts": _t.time()}), encoding="utf-8")
    if preview:
        for old in SPEAK_DIR.glob("*.preview.txt"):
            old.unlink(missing_ok=True)
    tmp = SPEAK_DIR / f"{_t.time_ns()}{'.preview' if preview else '.news' if news else f'.v{who}.video' if video and who else '.video' if video else ''}.tmp"
    tmp.write_text(text, encoding="utf-8")
    tmp.rename(tmp.with_suffix(".txt"))
    return True


HEADPHONE_KEYS = ("cuffi", "headphone", "headset", "auricolar", "wh-1000", "airpods", "buds", "earbud")


def default_output_name():
    """Nome dell'uscita audio predefinita di Windows ADESSO (cambia quando si collegano le cuffie)."""
    import comtypes
    from pycaw.pycaw import AudioUtilities
    comtypes.CoInitialize()
    return AudioUtilities.GetSpeakers().FriendlyName


def match_output(friendly):
    """Indice PortAudio (preferendo MME) dell'uscita con quel nome, o None se PortAudio non la conosce ancora."""
    import sounddevice as sd
    f = friendly.lower()
    best = None
    for i, d in enumerate(sd.query_devices()):
        if d["max_output_channels"] <= 0:
            continue
        n = d["name"].lower()
        if f == n or f.startswith(n[:25]) and n[:25] in f:
            if d["hostapi"] == 0:
                return i
            best = best if best is not None else i
    return best


def is_headphones(name):
    n = (name or "").lower()
    return any(k in n for k in HEADPHONE_KEYS)


# ---- contatore dei token di oggi: locali (il modello sul PC) e di Claude (quelli che dichiara lui) ----
_read = {}          # trascrizione -> [byte già letti, {id messaggio: token}]


def _today():
    return time.strftime("%Y-%m-%d", time.gmtime())             # le trascrizioni datano in UTC


def tokens():
    try:
        data = json.loads((RUN / "tokens.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    return data if data.get("day") == _today() else {"day": _today(), "local": 0, "claude": 0}


def spent(usage):
    """I token di una risposta di Claude; le riletture dalla cache non si contano."""
    return sum(usage.get(k) or 0 for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens"))


def add_tokens(kind, n, speed=None):
    """speed: token al secondo dell'ultima risposta, se la conosco."""
    data = tokens()
    data[kind] += n
    if speed:
        data[kind + "_tps"] = speed
    RUN.mkdir(parents=True, exist_ok=True)
    (RUN / "tokens.json").write_text(json.dumps(data), encoding="utf-8")


STAMP = re.compile(rb'"timestamp":"([0-9T:.+-]+Z?)"')
_speed = [("", 0)]                             # ultima velocità di Claude letta dalle chat: (quando, token al secondo)


def _when(stamp):
    return datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()


def speed(kind):
    """Token al secondo dell'ultima risposta; 0 se non ancora misurata. Per Claude conta anche l'attesa: è indicativa."""
    return (kind == "claude" and _speed[0][1]) or tokens().get(kind + "_tps", 0)


def claude_tokens():
    """Traduzioni fatte da Claude più le risposte di oggi nelle chat agganciate alla voce (lette dalle loro trascrizioni)."""
    today, total = _today(), tokens()["claude"]
    for session in sessions_load().values():
        path = session.get("transcript", "")
        seen = _read.setdefault((today, path), [0, {}, None, {}])      # posizione, token per risposta, ora della riga prima, inizio risposta
        try:
            with open(path, "rb") as f:
                f.seek(seen[0])
                data = f.read()
        except OSError:
            continue
        end = data.rfind(b"\n") + 1                             # la riga a metà si legge la prossima volta
        seen[0] += end
        for line in data[:end].splitlines():
            before, stamp = seen[2], STAMP.search(line)
            seen[2] = stamp[1].decode() if stamp else before
            if b'"usage"' in line:
                try:
                    d = json.loads(line)
                    if d["timestamp"].startswith(today):
                        usage, mid = d["message"]["usage"], d["message"]["id"]
                        seen[1][mid] = spent(usage)                                     # una riga per blocco: stesso id
                        start = seen[3].setdefault(mid, before)
                        took = start and _when(d["timestamp"]) - _when(start)
                        if took and took > 1 and usage.get("output_tokens", 0) >= 50:   # risposte minime: misura senza senso
                            _speed[0] = max(_speed[0], (d["timestamp"], usage["output_tokens"] / took))
                except (ValueError, KeyError, TypeError, AttributeError):
                    pass
        total += sum(seen[1].values())
    return total


def asked_recently():
    """True se l'ultima cosa che ho detto è una domanda di poco fa: la risposta va a chi l'ha fatta."""
    try:
        with open(CONV, "rb") as f:
            f.seek(max(0, CONV.stat().st_size - 8000))
            lines = f.read().decode("utf-8", errors="replace").splitlines()
        last = next(d for d in map(json.loads, reversed(lines)) if d["kind"] == "claude")
    except (OSError, ValueError, KeyError, StopIteration):
        return False
    return last["text"].rstrip().endswith("?") and time.time() - last["ts"] < 120


def conv_append(kind, text):
    """Aggiunge una voce alla cronologia. kind: user | claude | discarded | note."""
    import time as _t
    RUN.mkdir(exist_ok=True)
    with open(CONV, "a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": _t.time(), "kind": kind, "text": text}, ensure_ascii=False) + "\n")


def recall(sid, limit=30, max_chars=4000):
    """Ciò che è stato detto altrove da quando la chat `sid` era ferma: serve a chi passa dal terminale a VS Code o apre una chat nuova.
    "" se nel frattempo nessun'altra chat è stata usata."""
    reg = sessions_load()
    since = reg.get(sid, {}).get("active", 0)
    if sid in reg and not any(s != sid and v.get("active", 0) > since for s, v in reg.items()):
        return ""
    try:
        with open(CONV, "rb") as f:
            f.seek(max(0, f.seek(0, 2) - 65536))       # solo la coda: il file cresce per sempre
            raw = f.read().decode("utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    out = []
    for ln in raw:
        try:
            e = json.loads(ln)
            if e["kind"] in ("user", "claude") and e["ts"] > since:
                out.append(f"{e['kind']}: {' '.join(str(e['text']).split())}")
        except (ValueError, KeyError, TypeError):
            pass
    return "\n".join(out[-limit:])[-max_chars:]


CHOICE = RUN / "voice-choice.json"


def list_voices():
    """Voci selezionabili dal menu, solo della lingua scelta: [{label, engine, voice}]."""
    out = []
    for p in sorted((HOME / "models").glob(f"{cfg()['language']}_*.onnx")):
        if p.with_suffix(".onnx.json").exists():
            nome = p.stem.split("-")[1].capitalize()
            q = p.stem.split("-")[-1]
            out.append({"label": f"{nome} — Piper ({q})", "engine": "piper", "voice": p.name})
    if (HOME / "models" / "kokoro-v1.0.onnx").exists():
        for v, nome in tr()["kokoro_voices"]:
            out.append({"label": f"{nome} — Kokoro ({tr()['natural']})", "engine": "kokoro", "voice": v})
    return out


def get_choice():
    try:
        d = json.loads(CHOICE.read_text(encoding="utf-8-sig"))
        if any(v["engine"] == d.get("engine") and v["voice"] == d.get("voice") for v in list_voices()):   # scelta di un'altra lingua: ignorata
            return d
    except (OSError, ValueError):
        pass
    return {"engine": "piper", "voice": cfg()["voice_model"]}


def voice_for(who=0):
    """La voce per la persona numero `who` di un video: la prima (e tutto il resto) quella scelta, le altre a turno."""
    chosen = get_choice()
    if not cfg().get("video_voices"):        # spenta di serie: in diretta la seconda persona arriva a metà e confonde
        return chosen
    others = sorted((x for x in list_voices()[::-1] if x["voice"] != chosen["voice"]), key=lambda x: "x_low" in x["voice"])
    return chosen if who < 2 or not others else others[(who - 2) % len(others)]


def set_choice(engine, voice):
    RUN.mkdir(exist_ok=True)
    CHOICE.write_text(json.dumps({"engine": engine, "voice": voice}), encoding="utf-8")


# cursore della finestra: -100 (lento) .. 0 (normale) .. +100 (veloce). voice_speed è la DURATA: >1 = più lento
def speed_from_slider(pos):
    return round(2 ** (-pos * 0.007), 3)


def slider_from_speed(speed):
    import math
    return max(-100, min(100, round(-math.log2(float(speed)) / 0.007)))


def set_speed(pos):
    user = _user_cfg()
    user["voice_speed"] = speed_from_slider(pos)
    HOME.mkdir(parents=True, exist_ok=True)
    (HOME / "config.json").write_text(json.dumps(user, ensure_ascii=False, indent=2), encoding="utf-8")


def ensure_dirs():
    RUN.mkdir(exist_ok=True)
    SPEAK_DIR.mkdir(exist_ok=True)


def find_device(substr, kind):
    """Indice del dispositivo audio il cui nome contiene `substr` (kind: 'input'|'output'). None = predefinito."""
    if not substr:
        return None
    import sounddevice as sd
    key = "max_input_channels" if kind == "input" else "max_output_channels"
    for i, d in enumerate(sd.query_devices()):
        if d[key] > 0 and substr.lower() in d["name"].lower():
            return i
    raise RuntimeError(f"Dispositivo audio '{substr}' ({kind}) non trovato: usa `voice.ps1 devices`.")


# ---- sessioni Claude agganciate alla voce + scelta della chat ATTIVA (a cui va il messaggio vocale) ----
SESSIONS = RUN / "sessions.json"


def sessions_load():
    try:
        d = json.loads(SESSIONS.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _sessions_save(d):
    RUN.mkdir(exist_ok=True)
    tmp = SESSIONS.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, SESSIONS)


def session_claim(sid, cwd="", transcript=""):
    """Aggancia la sessione `sid` (cartella `cwd`, file di trascrizione `transcript`) alla voce: può parlare e ricevere i messaggi vocali."""
    import time as _t
    d = sessions_load()
    now = _t.time()
    old = d.get(sid, {})
    d[sid] = {"cwd": cwd or old.get("cwd", ""), "transcript": transcript or old.get("transcript", ""), "claimed": now, "active": now}
    _sessions_save(d)


def session_touch(sid, cwd="", transcript=""):
    """L'operatore ha scritto in questa chat: è la chat «selezionata» (solo se già agganciata)."""
    import time as _t
    d = sessions_load()
    if sid in d:
        d[sid]["active"] = _t.time()
        if cwd:
            d[sid]["cwd"] = cwd
        if transcript:
            d[sid]["transcript"] = transcript
        _sessions_save(d)


def session_title(transcript):
    """Nome che Claude Code dà alla chat (è quello che compare nella scheda e nel titolo della finestra). '' = chat senza nome."""
    import re as _re
    try:
        with open(transcript, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 400_000))
            tail = f.read().decode("utf-8", errors="replace")
    except OSError:
        return ""
    m = _re.findall(r'"type":"(?:ai-title|custom-title)"[^}]*?"(?:aiTitle|customTitle)":"((?:[^"\\]|\\.)*)"', tail)
    return json.loads('"' + m[-1] + '"') if m else ""


def foreground_title():
    try:
        import ctypes
        u = ctypes.windll.user32
        h = u.GetForegroundWindow()
        n = u.GetWindowTextLengthW(h)
        buf = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(h, buf, n + 1)
        return buf.value
    except Exception:
        return ""


def tab_matches(tab, title):
    """La scheda `tab` è la chat `title`? VS Code tronca i nomi lunghi con «…» nel titolo della finestra."""
    tab, title = tab.strip().lower(), title.strip().lower()
    if tab.endswith("…"):
        return len(tab) > 1 and title.startswith(tab[:-1].rstrip())
    return tab == title


def watcher_alive(sid):
    """Il Monitor di quella chat batte ancora?"""
    import time as _t
    try:
        return _t.time() - float((RUN / f"watch.{sid}.alive").read_text()) < 10.0
    except (OSError, ValueError):
        return False


def active_session():
    """Id della chat a cui mandare il messaggio vocale = quella che l'operatore sta GUARDANDO.
    Il titolo della finestra in primo piano contiene il nome della scheda attiva («<nome chat> - <cartella> - Visual Studio Code»):
    fra le sessioni agganciate scelgo quella con la cartella e il nome della chat uguali (le chat ancora senza nome si
    mostrano come «Claude Code»). A pari merito, o se la finestra in primo piano non c'entra (parli senza guardare lo
    schermo), l'ultima chat in cui l'operatore ha scritto. Nessuna agganciata -> None."""
    reg = sessions_load()
    if not reg:
        return None
    title = foreground_title().lower()

    def folder(v):
        return os.path.basename(str(v.get("cwd", "")).rstrip("\\/")).lower()

    cand = [s for s, v in reg.items() if folder(v) and f" - {folder(v)} - visual studio code" in " - " + title]
    if len(cand) > 1:                                  # più chat nella stessa finestra: la scheda attiva le distingue
        tab = title.split(" - " + folder(reg[cand[0]]))[0].strip()
        named = [s for s in cand if tab and tab_matches(tab, session_title(reg[s].get("transcript", "")))]
        generic = [s for s in cand if not session_title(reg[s].get("transcript", ""))] if tab in ("claude code", "") else []
        cand = named or generic or cand
    pool = cand or [s for s in reg if watcher_alive(s)] or list(reg)   # mai una chat chiusa se un'altra ascolta
    return max(pool, key=lambda s: reg[s].get("active", 0))
