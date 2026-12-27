"""«Segui»: i messaggi nuovi di un canale Telegram pubblico, tradotti nella tua lingua e letti. Si legge la pagina pubblica
t.me/s/<canale>: niente schermo, niente account, niente segnato come letto. Solo canali pubblici: gruppi e chat private no."""
import contextvars
import ctypes
import difflib
import functools
import html
import importlib.util
import json
import os
import pathlib
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import wave

from lang import LANGS
import loopback
import router
import speakers
import typer
import voice_common as vc

EVERY_S = 30
MAX_VIDEO = 100 * 1024 * 1024
CHUNK = 700             # caratteri trascritti per volta: la voce comincia senza aspettare la fine del video
whisper = None          # il modello del ponte, che lo passa a start()
waiting = 0.0           # fino a quando aspetto il link di un video
halt = threading.Event()
playing = []            # traduzioni di video in corso: intanto le notizie aspettano
log = print             # il registro del ponte, che lo passa a start()
MAX_NEW = 3             # un canale molto attivo non deve parlare senza fine: solo gli ultimi
LINK = re.compile(r"^(?:https?://)?t\.me/(?:s/)?([A-Za-z]\w{3,31})/?$")
FOLLOW = re.compile(r"^(?:segui|follow)\s+(?:(?:il\s+|the\s+)?(?:canale|channel)[\s,]+)?@?([A-Za-z]\w{3,31})(?:\s+(?:su|on)\s+telegram)?[.!]?$", re.I)
UNFOLLOW = re.compile(r"^(?:smetti di seguire|non seguire più|stop following|unfollow)\b(?:\s+(?:il\s+|the\s+)?(?:canale|channel))?[\s,:]*(.*?)[.!]?$", re.I)
WRITE = re.compile(r"^(?:scrivi|write)\s+(?:nel|sul|in the|on the)\s+(?:canale|channel)\b[\s,:]*(.+)$", re.I | re.S)
VIDEO = re.compile(r"^(?:traduci|traducimi|translate)\s+(?:il\s+|the\s+|l'ultimo\s+|questo\s+|this\s+)?video\b", re.I)
STOP_VIDEO = re.compile(r"^(?:(?:ferma|stop|basta|interrompi|smetti di ascoltare)\s+(?:il\s+|the\s+)?video|smetti di ascoltare)\b", re.I)
URL = re.compile(r"https?://[^\s\"'<>]+")
POST = re.compile(r"^https?://t\.me/(?:s/)?([A-Za-z]\w{3,31})/(\d+)")
CDN = re.compile(r"^https://[^/]+\.(?:telesco\.pe|telegram-cdn\.org|cdn-telegram\.org)/")
FILE = re.compile(r'[A-Za-z]:\\[^"<>|?*\r\n]+?\.(?:mp4|mkv|mov|webm|avi)\b', re.I)      # «Copia come percorso»
SELECTION = re.compile(r"^(?:tradu[cz]+\w*|traduce|translate)(?:\s+(?:il\s+|la\s+|the\s+|this\s+|questo\s+|questa\s+)?"
                       r"(?:testo|messaggio|selezione|text|message|selection|it))?(?:[\s,]+(?:e\s+leggi(?:melo)?|and read it))?[.!]?$", re.I)
# «ho copiato un testo, traducilo e leggimelo»: comunque lo dica, lo fa il programma e non va a nessuna IA
COPIED = re.compile(r"^(?!.*\bvideo\b)(?=.*\b(?:tradu\w*|ebr\w+|arabo|inglese|russo))(?=.*\b(?:appunti|copiat[oa]|la copia|clipboard))", re.I | re.S)
NAMES = {"it": "italiano|italian", "he": "ebraico|hebrew", "en": "inglese|english", "es": "spagnolo|spanish", "fr": "francese|french",
         "de": "tedesco|german", "pt": "portoghese|portuguese", "ru": "russo|russian", "zh": "cinese|chinese", "ar": "arabo|arabic"}
LANGUAGE = re.compile(r"\b(?:" + "|".join(NAMES.values()) + r")\b", re.I)
TO_LANG = re.compile(r"^(?:tradu\w*|translate)\b(?!.*\bvideo\b).*\b(?:in|to|into)\s+(?:" + "|".join(NAMES.values()) + r")\b(?:\s*[:,]\s*(?P<said>.{4,}))?", re.I | re.S)
pending = {}                             # testo in attesa che tu dica la lingua
SEND = re.compile(r"^(?:in ?via|invialo|inviala|send(?: it)?)(?:\s+(?:il\s+|the\s+)?(?:messaggio|message))?[.!]?$", re.I)
ELSEWHERE = re.compile(r"youtube|facebook|instagram|tiktok|twitter|social|link", re.I)
LISTEN = re.compile(r"^(?:ascolta|ascoltare|listen to)\s+(?:il\s+|the\s+|questo\s+|this\s+)?video\b", re.I)
LIVE_VIDEO = re.compile(r"^(?:prova (?:a|ad) )?(?:(?:avvia|fai partire|play)\b.{0,20}?\b(?:e|and)\s+)?(?:ascolta\w*|tradu\w+|listen to|translate)\b.*\b(?:tempo reale|diretta|real time|live)\b", re.I)
QUIET_S = 7             # silenzio che chiude l'ascolto del video
ALIASES = {"ynet": "ynetalerts", "inet": "ynetalerts"}     # come il riconoscimento vocale scrive i nomi


def during_video(run):
    @functools.wraps(run)
    def wrapped(*args):
        playing.append(run)
        try:
            return run(*args)
        finally:
            playing.remove(run)
    return wrapped


def go(run, *args):
    """Un thread che si porta dietro la regola della richiesta («non passarlo a Claude»)."""
    threading.Thread(target=contextvars.copy_context().run, args=(run, *args), daemon=True).start()


def following():
    v = vc.cfg().get("follow") or []
    return [v] if isinstance(v, str) else list(v)


def local_video(text):
    """Il percorso di un video sul PC scritto in `text`, se il file c'è."""
    found = FILE.search(text)
    return found.group(0) if found and os.path.isfile(found.group(0)) else None


def channel(word, among=None):
    """Il canale già noto chiamato così, anche se il riconoscimento lo storpia un po'; altrimenti None."""
    low = word.lower().strip(" .,:!")
    low = ALIASES.get(low, low)
    known = {x.lower(): x for x in (vc.cfg()["follow_list"] if among is None else among)}
    near = [low] if low in known else difflib.get_close_matches(low, known, 1, 0.6)
    return known[near[0]] if near else None


def follow(name):
    name = ALIASES.get(name.lower(), name)
    try:
        posts = fetch(name)
    except OSError:
        posts = []
    if not posts:                                        # nome sbagliato, o gruppo privato: la pagina pubblica non c'è
        return vc.tr()["r_notfound"].format(name)
    vc.set_option("follow_list", list(dict.fromkeys([*vc.cfg()["follow_list"], name])))
    vc.set_option("follow", [*[x for x in following() if x != name], name])
    return vc.tr()["r_follow"].format(name)


def command(text):
    """Frase o testo della casella: None se non riguarda i canali o i video, altrimenti la risposta da dire ("" = sto facendo)."""
    global waiting
    text = text.strip()
    found = URL.search(text)
    if found and time.time() < waiting:                  # il link che aspettavo, incollato nella casella
        return translate_video(found.group(0))
    if local_video(text) and FILE.fullmatch(text.strip('"')):      # solo il percorso, incollato nella casella
        halt.clear()
        go(synced_link, local_video(text))
        return ""
    queued = list(vc.SPEAK_DIR.glob("*.video.txt"))
    if STOP_VIDEO.match(text) or (playing or queued) and text.lower().strip(" .!") in ("ferma", "fermati", "stop", "basta"):
        halt.set()
        for piece in queued:                             # anche ciò che era ancora da leggere
            piece.unlink(missing_ok=True)
        waiting = 0.0
        return ""
    if LIVE_VIDEO.match(text):
        halt.clear()
        copied = clipboard()
        link = found or URL.search(copied)
        source = local_video(text) or local_video(copied) or link and link.group(0)
        if source and shutil.which("ffplay"):                # lo avvio io, al passo con la traduzione
            go(synced_link, source)
            return ""
        if not source and following() and shutil.which("ffplay"):      # nessun link: avvio l'ultimo video dei canali seguiti
            go(latest_video, following()[::-1])
            return ""
        go(live_video)     # non scaricabile: lo avvii tu
        return vc.tr()["r_listen"]
    if LISTEN.match(text):
        halt.clear()
        go(live_video)
        return vc.tr()["r_listen"]
    if VIDEO.match(text):
        link = found or URL.search(clipboard())
        if link:
            return translate_video(link.group(0))
        if following() and not ELSEWHERE.search(text):
            halt.clear()
            go(video, following()[::-1])     # dall'ultimo aggiunto
            return ""
        waiting = time.time() + 90
        go(wait_link, clipboard())
        return vc.tr()["r_copy_link"]
    if answers(text):
        go(translate_text, pending["text"], named_language(text), "clipboard" if pending["source"] == "selection" else pending["source"])
        return ""
    if COPIED.match(text):
        go(read_copied, named_language(text))
        return ""
    wanted = TO_LANG.match(text)
    if wanted and wanted["said"]:                        # «traduci in ebraico: …»
        go(translate_text, wanted["said"], named_language(text), "spoken")
        return ""
    if wanted or SELECTION.match(text):
        go(translate_selection, named_language(text))
        return ""
    if SEND.match(text):
        leave_own_window()
        typer.press(0x0D)
        return vc.tr()["r_sent"]
    m = LINK.match(text) or FOLLOW.match(text)
    if m:
        return follow(m.group(1))
    m = UNFOLLOW.match(text)
    if m:
        said = m.group(1).strip()
        if not said or said.lower() in ("tutti", "tutto", "nessuno", "all", "everything"):
            vc.set_option("follow", [])
            return vc.tr()["r_unfollow"]
        name = channel(said.replace(" ", ""), following())
        if not name:                                     # non indovino: meglio non togliere quello sbagliato
            return vc.tr()["r_notfound"].format(said)
        vc.set_option("follow", [x for x in following() if x != name])
        return vc.tr()["r_unfollow_one"].format(name)
    m = WRITE.match(text)
    if m:
        first, _, rest = m.group(1).partition(" ")
        name, message = (channel(first), rest) if channel(first) else ((following() or [""])[-1], m.group(1))
        if not name or not message.strip():
            return vc.tr()["r_who"]
        go(write, name, message.strip())
        return ""
    return None


def front_program():
    """Nome del file del programma in primo piano, minuscolo."""
    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    pid, buf, size = ctypes.c_ulong(), ctypes.create_unicode_buffer(500), ctypes.c_ulong(500)
    u.GetWindowThreadProcessId(u.GetForegroundWindow(), ctypes.byref(pid))
    handle = k.OpenProcess(0x1000, False, pid.value)
    k.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size))
    k.CloseHandle(handle)
    return pathlib.Path(buf.value).name.lower()


def write(name, message):
    """Traduce nella lingua del canale, lo apre in Telegram e scrive. Invio non si preme mai: mandi tu."""
    try:
        posts = fetch(name)
    except OSError:
        posts = []
    out = router.translate(message, sample=posts[-1][1][:400]) if posts else None
    if out:
        os.startfile(f"tg://resolve?domain={name}")          # name è solo lettere, cifre e _
        time.sleep(2.5)
        if front_program() == "telegram.exe" and typer.write(out):
            vc.conv_append("note", f"{name}: {out}")
            vc.enqueue_speech(vc.tr()["r_typed"], dedupe_s=0)
            return
    fail("why_telegram" if out else router.why if posts else "why_channel")


def parse(page):
    """[(numero, testo)] dei messaggi con del testo, dal più vecchio."""
    out = []
    for block in page.split('data-post="')[1:]:
        num = re.match(r'[^/"]+/(\d+)"', block)
        body = re.search(r'js-message_text"[^>]*>(.*?)</div>', block, re.S)
        if num and body:
            text = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", body.group(1))).split())
            out.append((int(num.group(1)), text))
    return out


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30)


def page_of(name):
    with get(f"https://t.me/s/{name}") as r:
        return r.read().decode("utf-8", errors="replace")


def fetch(name):
    return parse(page_of(name))


def last_video(page):
    """L'indirizzo dell'ultimo video della pagina, solo dai server di Telegram; None se non ce n'è."""
    found = re.findall(r'<video[^>]*\ssrc="(https://[^"/]+\.(?:telesco\.pe|telegram-cdn\.org|cdn-telegram\.org)/[^"]+)"', page)
    return html.unescape(found[-1]) if found else None


def clipboard(limit=2000):
    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    u.GetClipboardData.restype = k.GlobalLock.restype = ctypes.c_void_p
    k.GlobalLock.argtypes = k.GlobalUnlock.argtypes = [ctypes.c_void_p]
    if not u.OpenClipboard(None):
        return ""
    try:
        handle = u.GetClipboardData(13)                  # CF_UNICODETEXT
        pointer = handle and k.GlobalLock(handle)
        if not pointer:
            return ""
        try:
            return ctypes.wstring_at(pointer)[:limit]
        finally:
            k.GlobalUnlock(handle)
    finally:
        u.CloseClipboard()


def leave_own_window():
    """Se davanti c'è la mia finestra, torno a quella sotto: il testo selezionato è lì."""
    if not vc.foreground_title().startswith("Voice Operator"):
        return
    u = ctypes.windll.user32
    u.GetWindow.restype = u.GetForegroundWindow.restype = ctypes.c_void_p
    u.GetWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    u.IsWindowVisible.argtypes = u.IsIconic.argtypes = u.SetForegroundWindow.argtypes = [ctypes.c_void_p]
    u.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    u.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
    window, title = u.GetForegroundWindow(), ctypes.create_unicode_buffer(200)
    while window := u.GetWindow(window, 2):                  # la successiva, sotto
        u.GetWindowTextW(window, title, 200)
        # niente barre e finestrelle sempre in primo piano (0x8) o di servizio (0x80)
        if (u.IsWindowVisible(window) and not u.IsIconic(window) and title.value not in ("", "Program Manager")
                and not title.value.startswith("Voice Operator") and not u.GetWindowLongW(window, -20) & 0x88):
            typer.press(0xE8)                                # un tasto muto: dopo un mio tasto Windows lascia cambiare finestra (Alt aprirebbe il menu)
            u.SetForegroundWindow(window)
            time.sleep(0.3)
            return


def set_clipboard(text):
    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    k.GlobalAlloc.restype = k.GlobalLock.restype = u.SetClipboardData.restype = ctypes.c_void_p
    k.GlobalLock.argtypes = k.GlobalUnlock.argtypes = [ctypes.c_void_p]
    u.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    data = ctypes.create_unicode_buffer(text)
    handle = k.GlobalAlloc(2, ctypes.sizeof(data))                # GMEM_MOVEABLE: poi è di Windows
    ctypes.memmove(k.GlobalLock(handle), data, ctypes.sizeof(data))
    k.GlobalUnlock(handle)
    if u.OpenClipboard(None):
        try:
            u.EmptyClipboard()
            u.SetClipboardData(13, handle)
        finally:
            u.CloseClipboard()


def copy_selection():
    """Il testo selezionato nel programma in primo piano. Ctrl+Ins e non Ctrl+C: in un terminale Ctrl+C interrompe."""
    set_clipboard("")
    typer.press(0x11, 0x2D)
    time.sleep(0.3)
    return clipboard(8000).strip()                       # un post lungo di Facebook ci sta


def named_language(text):
    """Il codice della lingua nominata nella frase («in ebraico», «inglese»), o None."""
    found = LANGUAGE.search(text)
    return found and next(code for code, words in NAMES.items() if re.fullmatch(words, found.group(0), re.I))


def answers(text):
    """True se è la risposta a «In che lingua?»: poche parole con il nome di una lingua, entro un minuto."""
    return bool(pending and time.time() - pending["at"] < 60 and len(text.split()) <= 5 and named_language(text))


def translate_selection(named=None):
    """«Traduci» sul testo selezionato (o, se non c'è niente, su quello negli appunti)."""
    # ponytail: degli appunti rimetto solo il testo; immagini o file copiati prima si perdono
    leave_own_window()
    before = clipboard()
    try:
        text = copy_selection()
        if not text and front_program() != "code.exe":      # niente selezionato: il testo appena scritto nella casella
            typer.press(0x11, 0x41)
            text = copy_selection()
    finally:
        set_clipboard(before)
    if not text:
        return translate_text(before.strip(), named, "clipboard")
    translate_text(text, named, "selection")


def read_copied(named=None):
    translate_text(clipboard(8000).strip(), named, "clipboard")


def translate_text(text, named, source):
    """Testo straniero: nella tua lingua (o in quella nominata). Testo già nella tua: nella lingua nominata, altrimenti in quella
    del menu; se il menu non ne ha una, la chiedo. `source`: da dove viene ("selection", "clipboard", "spoken")."""
    pending.clear()
    if not text or len(text) >= 7900:                    # oltre sarebbe tagliato: meglio non tradurre a metà
        return vc.enqueue_speech(vc.tr()["r_select"], dedupe_s=0)
    mine = vc.cfg()["language"]
    written = router.language_of(text)
    to = named or (mine if written != mine else vc.cfg()["translate_to"])
    if to not in LANGS or to == written == mine:
        pending.update(text=text, source=source, at=time.time())
        return vc.enqueue_speech(vc.tr()["r_which_lang"], dedupe_s=0)
    if to == mine:
        out = router.translate(text)                     # verso la tua lingua: il modello sul PC
    elif written == mine:
        done = router.translate(text, other=to)
        out = done and done[1]
    else:
        out = router.translate_here(text, to)
    if not out:
        return fail(router.why)
    vc.conv_append("note", out)
    if to == mine:
        return vc.enqueue_speech(out, dedupe_s=0)
    before = clipboard()
    set_clipboard(out)
    if source != "selection":                            # resta negli appunti, da incollare dove vuoi
        return vc.enqueue_speech(vc.tr()["r_in_clipboard"], dedupe_s=0)
    typer.press(0x11, 0x56)                              # al posto della selezione
    time.sleep(0.5)
    vc.enqueue_speech(vc.tr()["r_translated"], dedupe_s=0)
    set_clipboard(before)


def wait_link(before):
    """Aspetta che copi il link del video (o che lo incolli nella casella, vedi command)."""
    global waiting
    while time.time() < waiting:
        time.sleep(1)
        now = clipboard()
        found = now != before and URL.search(now)
        if found:
            translate_video(found.group(0))
            return


def translate_video(url):
    global waiting
    waiting = 0.0
    halt.clear()
    said = vc.tr()["r_video"].rstrip(".。")
    vc.conv_append("note", f"{said} ({url})")                  # nella finestra il link intero, da copiare
    vc.enqueue_speech(f"{said}: {url.split('/')[2].removeprefix('www.')}", dedupe_s=0)    # a voce solo il sito
    go(video_link, url)
    return ""


def install_tool():
    """True se yt-dlp c'è, o se dici «Sì» alla finestrella e si installa. Senza il tuo «Sì» non si scarica niente."""
    if importlib.util.find_spec("yt_dlp"):
        return True
    yes = ctypes.windll.user32.MessageBoxW(None, vc.tr()["r_need_tool"], "Voice Operator", 0x4 | 0x20 | 0x10000 | 0x40000) == 6
    if not yes:
        return False
    uv = shutil.which("uv")
    cmd = [uv, "pip", "install", "--python", sys.executable, "yt-dlp"] if uv else [sys.executable, "-m", "pip", "install", "yt-dlp"]
    subprocess.run(cmd, capture_output=True, timeout=600, creationflags=subprocess.CREATE_NO_WINDOW)
    importlib.invalidate_caches()
    return bool(importlib.util.find_spec("yt_dlp"))


def save(url, clip):
    with get(url) as r:
        data = r.read(MAX_VIDEO + 1)
    if len(data) <= MAX_VIDEO:
        clip.write_bytes(data)


def chunks(pieces, size=CHUNK):
    """I segmenti di Whisper riuniti in blocchi di circa `size` caratteri."""
    out = ""
    for piece in pieces:
        out = f"{out} {piece.strip()}".strip()
        if len(out) >= size:
            yield out
            out = ""
    if out:
        yield out


@during_video
def speak_clip(clip, name):
    """Whisper ascolta sul PC (il video non si riproduce), poi un blocco alla volta si traduce e si legge.
    "" se ho detto qualcosa, altrimenti la chiave del motivo."""
    speech, _ = whisper.transcribe(str(clip), vad_filter=True)
    said, why = False, "why_speech"
    for heard in chunks(s.text for s in speech):
        if halt.is_set():
            return ""
        out = router.translate(heard)
        if out and not halt.is_set():
            vc.conv_append("note", f"{name} (video): {out}")
            vc.enqueue_speech(out, dedupe_s=0, video=True)
            said = True
        elif not out:
            why = router.why
    return "" if said else why


def fail(why, error=None):
    """«Non riesco a tradurre» da solo non serve: dico sempre anche perché."""
    text = f"{vc.tr()['r_translate_no']} {vc.tr()[why]}"
    if error:
        text = f"{text} ({type(error).__name__})"
        log(f"VIDEO {error!r}")
    vc.enqueue_speech(text, dedupe_s=0)


def no_download():
    return "why_download" if importlib.util.find_spec("yt_dlp") else "why_tool"


def louder(block):
    """Riporta il parlato a un volume buono anche se il video è basso."""
    import numpy as np
    a = np.frombuffer(block, np.int16).astype(np.float32)
    peak = float(np.abs(a).max()) if a.size else 0.0
    return (a * min(30.0, 20000 / peak) if peak else a).astype(np.int16).tobytes()


def split_at_pause(pcm):
    """(fino al punto più quieto degli ultimi 3 secondi, il resto): tagliando lì la frase non si spezza a metà parola."""
    import numpy as np
    a = np.abs(np.frombuffer(pcm, np.int16).astype(np.int32))
    step = loopback.RATE // 5
    ends = range(max(step, len(a) - 3 * loopback.RATE), len(a) - step, step // 2)
    if not ends:
        return pcm, b""
    at = (min(ends, key=lambda i: a[i:i + step].mean()) + step // 2) * 2
    return pcm[:at], pcm[at:]


def record(piece, wait_s=90, max_s=3600):
    """Ascolta ciò che il PC suona, tranne la mia voce, e passa a `piece` pezzi di 4-8 secondi tagliati sulle pause.
    Finisce dopo QUIET_S secondi di silenzio. False se non ha sentito niente."""
    import numpy as np
    got, loud = [], 0.0
    with loopback.Capture() as capture:
        start = cut = time.time()
        while not halt.is_set() and time.time() - start < max_s:
            time.sleep(0.01)     # oltre i 20 ms Windows butta via l'audio non ancora letto
            data = capture.read()
            got.append(data)
            if data and np.abs(np.frombuffer(data, np.int16).astype(np.int32)).mean() > 15:    # il video può essere basso
                loud = time.time()
            now = time.time()
            if loud <= cut:
                if now - cut > 1:                       # niente di nuovo: tengo solo l'ultimo secondo
                    got, cut = got[-100:], now - 1
            elif now - cut > 4 and now - loud > 0.3:
                piece(louder(b"".join(got)))
                got, cut = [], now
            elif now - cut > 8:                                  # nessun silenzio vero: taglio nel punto più quieto
                head, rest = split_at_pause(b"".join(got))
                piece(louder(head))
                got, cut = [rest], now - len(rest) / 2 / loopback.RATE
            if now - (loud or start) > (QUIET_S if loud else wait_s):
                break
    if loud > cut and not halt.is_set():
        piece(louder(b"".join(got)))
    return bool(loud)


def save_wave(path, block):
    with wave.open(str(path), "wb") as w:
        w.setparams((1, 2, loopback.RATE, 0, "NONE", ""))
        w.writeframes(block)


def period(words, seconds):
    """Quante parole fanno un periodo finito. L'ultima non fa testo: Whisper mette il punto anche dove ho tagliato io,
    quindi un punto vale solo se dopo si è sentito altro. 0 = aspetto il resto; None = troppo lungo, si traduce tutto."""
    for marks, after in ((".?!\u2026", 0), (",;", 9)):
        if seconds > after:
            for i in range(len(words) - 2, -1, -1):
                if words[i].word.strip().endswith(tuple(marks)):
                    return i + 1
    return 0 if seconds < 15 else None


def repeated(heard, before):
    """True se le parole appena sentite c'erano già: un video che ricomincia da capo. `before` = parole sentite fin qui."""
    words = re.findall(r"\w+", heard.lower())
    if len(words) < 5:                  # poche parole si ripetono anche parlando
        return False
    blocks = difflib.SequenceMatcher(None, before, words, autojunk=False).get_matching_blocks()
    return sum(b.size for b in blocks if b.size >= 3) >= 0.7 * len(words)


def restart(words, before):
    """(da quale parola il video sembra ricominciato o None, se è certo). Per i reel, che girano da soli: la fine e il nuovo
    inizio arrivano nello stesso pezzo, che nel suo insieme sembra nuovo. Certo solo con 12 parole uguali all'inizio: un
    ritornello comincia allo stesso modo ma poi continua diverso, quindi finché sono meno si aspetta il seguito."""
    if len(before) < 20:            # troppo presto: le prime parole sono ancora quelle appena dette
        return None, False
    now = ["".join(re.findall(r"\w+", w.word.lower())) for w in words]
    best, at, sure = 0.75, None, False      # a lettere, non a parole: al secondo giro Whisper scrive qualcosa di diverso
    for i in range(len(now) - 4):
        heard = now[i:i + 12]
        for skip in range(5):       # il nuovo giro può aver perso le primissime parole
            score = difflib.SequenceMatcher(None, " ".join(before[skip:skip + len(heard)]), " ".join(heard), autojunk=False).ratio()
            if score > best:
                best, at, sure = score, max(0, i - skip), len(heard) == 12
    return at, sure


@during_video
def live_video():
    """Diretta di un video che avvii tu: mentre suona, i pezzi si traducono e si leggono con qualche secondo di ritardo."""
    if sum(x.__name__ == "live_video" for x in playing) > 1:      # sto già ascoltando: due ascolti direbbero tutto doppio
        return
    pieces, said, why = queue.Queue(), [], ["why_speech"]
    before, again, looped = [], [0], []
    voices = speakers.Voices()

    def work(folder):
        kept, item = b"", b""                       # kept: l'audio del periodo ancora a metà, da riascoltare col seguito
        while item is not None:
            item = pieces.get()                     # None = video finito: si traduce anche ciò che è rimasto
            audio = kept + (item or b"")
            if halt.is_set() or not audio:
                continue
            clip = pathlib.Path(folder, "piece.wav")
            try:
                kept = b""
                save_wave(clip, audio)
                speech, _ = whisper.transcribe(str(clip), vad_filter=True, word_timestamps=True)
                words = [w for s in speech for w in s.words]
                again_at, again_sure = restart(words, before)
                if again_sure:                      # dico solo ciò che viene prima del nuovo inizio, poi smetto
                    words = words[:again_at]
                cut = None if item is None or again_sure else period(words, len(audio) / 2 / loopback.RATE)
                if again_at is not None and not again_sure and item is not None:
                    cut = again_at                  # sospetto: tengo da lì e decido quando ho sentito il seguito
                if cut == 0:
                    kept = audio if words else b""
                    continue
                if cut:
                    kept = audio[int(words[cut - 1].end * loopback.RATE) * 2:]
                    words = words[:cut]
                heard = "".join(w.word for w in words).strip()
                if repeated(heard, before):
                    again[0] += 1
                    if again[0] > 1:        # due pezzi di fila già sentiti: è ricominciato, smetto di ascoltare
                        log("DIRETTA: il video si ripete, mi fermo")
                        looped.append(1)
                        halt.set()
                    continue
                again[0] = 0
                before.extend(re.findall(r"\w+", heard.lower()))
                for n, part in voices.turns(audio, loopback.RATE, words) if heard else []:
                    out = router.translate(part)
                    if out and not halt.is_set():
                        person = n + 1 if voices.sums or speakers.model() else 0      # numerata dalla prima frase, non da metà video
                        label = f"{vc.tr()['speaker'].format(person)} · " if person else ""
                        vc.conv_append("note", label + part)        # l'originale: solo scritto, in giallo
                        vc.enqueue_speech(out, dedupe_s=0, video=True, who=person)      # la finestra la mostra quando la leggo
                        said.append(1)
                    else:
                        why[0] = router.why
                if again_sure:
                    log("DIRETTA: il video si ripete, mi fermo")
                    looped.append(1)
                    halt.set()
            except Exception as e:  # noqa: BLE001 — un pezzo perso non ferma la diretta
                log(f"DIRETTA {e!r}")

    ok, error = False, None
    try:
        with tempfile.TemporaryDirectory() as folder:
            worker = threading.Thread(target=contextvars.copy_context().run, args=(work, folder,), daemon=True)
            worker.start()
            try:
                ok = record(pieces.put)
            finally:
                pieces.put(None)
                worker.join(120)
    except Exception as e:  # noqa: BLE001 — Windows troppo vecchio, nessuna uscita audio
        error = e
    if not halt.is_set() and not (ok and said):
        fail("why_error" if error else why[0] if ok else "why_silence", error)
    elif said and (looped or not halt.is_set()):      # in coda alle traduzioni; se l'hai fermato tu non lo ripeto
        vc.enqueue_speech(vc.tr()["r_video_done"], dedupe_s=0, video=True)


def download(url, folder, pattern):
    """Il file del video nella cartella: quelli di Telegram dalla pagina pubblica, gli altri con yt-dlp.
    "" se è troppo grande per la pagina pubblica, None se non riesce."""
    if os.path.isfile(url):                              # già sul PC: si usa dov'è
        return pathlib.Path(url)
    post = POST.match(url)
    if CDN.match(url):
        save(url, pathlib.Path(folder, "video.mp4"))
    elif post:
        with get(f"https://t.me/{post.group(1)}/{post.group(2)}?embed=1&mode=tme") as r:
            source = last_video(r.read().decode("utf-8", errors="replace"))
        if not source:
            return ""
        save(source, pathlib.Path(folder, "video.mp4"))
    elif not install_tool():
        return None
    else:
        subprocess.run([sys.executable, "-m", "yt_dlp", "-f", pattern, "--no-playlist", "--max-filesize", "100M",
                        "-o", str(pathlib.Path(folder, "video.%(ext)s")), "--", url],
                       capture_output=True, timeout=600, creationflags=subprocess.CREATE_NO_WINDOW)
    return next((x for x in pathlib.Path(folder).glob("video.*") if x.suffix != ".part"), None)


@during_video
def video_link(url):
    """Un video dal link, letto tradotto senza riprodurlo."""
    try:
        with tempfile.TemporaryDirectory() as folder:
            clip = download(url, folder, "bestaudio/best")
            if clip == "":
                return vc.enqueue_speech(vc.tr()["r_too_big"], dedupe_s=0)
            why = speak_clip(clip, "link") if clip else no_download()
            if why:
                fail(why)
    except Exception as e:  # noqa: BLE001 — rete, formato, video senza audio: lo dico a voce
        fail("why_error", e)


def timed(segments, size=180):
    """(secondo d'inizio, testo) a blocchi brevi: più sono corti, più la voce sta al passo."""
    start, out = 0.0, ""
    for s in segments:
        start = start if out else s.start
        out = f"{out} {s.text.strip()}".strip()
        if len(out) >= size or out.endswith((".", "?", "!")) and len(out) > 60:
            yield start, out
            out = ""
    if out:
        yield start, out


def latest_video(names):
    """«Avvialo tu» senza un link: l'ultimo video scaricabile dei canali seguiti, dall'ultimo aggiunto."""
    for name in names:
        try:
            url = last_video(page_of(name))
        except OSError as e:
            log(f"VIDEO {name}: {e!r}")
            continue
        if url:
            vc.enqueue_speech(vc.tr()["r_latest"].format(name), dedupe_s=0)
            return synced_link(url)
    fail("why_novideo")


@during_video
def synced_link(url):
    """Diretta di un video scaricabile: lo riproduco io senza audio e leggo la traduzione, al suo secondo."""
    try:
        with tempfile.TemporaryDirectory() as folder:
            clip = download(url, folder, "best[height<=720]/best")
            if clip == "":                                   # troppo grande: lo avvii tu nell'app e io ascolto il PC
                vc.enqueue_speech(vc.tr()["r_listen"], dedupe_s=0)
                return live_video()
            if not clip:
                return fail(no_download())
            speech, _ = whisper.transcribe(str(clip), vad_filter=True)
            ready, why = queue.Queue(), ["why_speech"]

            def translate_ahead():
                try:
                    for start, heard in timed(speech):
                        if halt.is_set():
                            break
                        out = router.translate(heard)
                        if out:
                            ready.put((start, out))
                        else:
                            why[0] = router.why
                finally:
                    ready.put(None)

            worker = threading.Thread(target=contextvars.copy_context().run, args=(translate_ahead,), daemon=True)
            worker.start()
            while ready.qsize() < 2 and worker.is_alive() and not halt.is_set():     # un po' di vantaggio prima di partire
                time.sleep(0.2)
            if not ready.qsize() or ready.queue[0] is None:       # deque: niente fette
                return fail(why[0])
            player = subprocess.Popen([shutil.which("ffplay"), "-autoexit", "-loglevel", "quiet", "-window_title", "Voice Operator - video",
                                       "-an", str(clip)])
            try:
                t0 = time.time()
                while not halt.is_set() and player.poll() is None:
                    item = ready.queue[0] if ready.qsize() else ()
                    if item is None:
                        break
                    if item and time.time() - t0 >= item[0]:
                        vc.enqueue_speech(ready.get()[1], dedupe_s=0)
                    time.sleep(0.2)
                while player.poll() is None and not halt.is_set():
                    time.sleep(0.3)
            finally:
                player.kill()
                player.wait(10)
    except Exception as e:  # noqa: BLE001
        fail("why_error", e)


def video(names):
    """Il video più recente del primo canale che ne ha uno. Si scarica, si traduce, si legge e il file si cancella."""
    why, error = "why_novideo", None
    try:
        for name in names:
            url = last_video(page_of(name))
            if url:
                with tempfile.TemporaryDirectory() as folder:
                    clip = pathlib.Path(folder, "video.mp4")
                    save(url, clip)
                    why = speak_clip(clip, name) if clip.exists() else "why_download"
                break
    except Exception as e:  # noqa: BLE001
        why, error = "why_error", e
    if why:
        fail(why, error)


def news(posts, last):
    """I messaggi da leggere: la prima volta solo l'ultimo."""
    return posts[-1:] if last is None else [p for p in posts if p[0] > last][-MAX_NEW:]


def seen():
    """L'ultimo messaggio già letto di ogni canale: resta anche chiudendo il programma o togliendo il canale."""
    try:
        return json.loads((vc.RUN / "follow_seen.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def mark(name, num):
    vc.RUN.mkdir(parents=True, exist_ok=True)
    (vc.RUN / "follow_seen.json").write_text(json.dumps({**seen(), name: num}), encoding="utf-8")


def loop(log):
    checked, due = set(), 0
    while True:
        time.sleep(2)
        if playing:                                                  # prima finisce il video, poi le notizie
            continue
        names = following()
        checked &= set(names)                                        # un canale appena aggiunto si legge subito
        if time.time() < due and set(names) <= checked:
            continue
        due = time.time() + EVERY_S
        for name in names:
            try:
                checked.add(name)
                for num, text in news(fetch(name), seen().get(name)):
                    if playing or name not in following():
                        break
                    out = router.translate(text)
                    if out:
                        vc.conv_append("note", f"{name}: {out}")
                        vc.enqueue_speech(f"{name}. {out}" if len(names) > 1 else out, dedupe_s=0, news=True)
                    mark(name, num)
            except OSError as e:
                log(f"SEGUI {name}: {e!r}")


def start(logger, model=None):
    global whisper, log
    whisper, log = model, logger
    threading.Thread(target=loop, args=(logger,), daemon=True).start()
