"""Digita una frase nella chat di Claude Code che ha il focus (Windows, SendInput).

Sicurezza: scrive SOLO se la finestra in primo piano è VS Code e la scheda attiva è una chat nota (nome preso dalle
trascrizioni di Claude Code, oppure «Claude Code» per le chat senza nome). Con un file aperto non scrive niente.
Solo libreria standard.
"""
import ctypes
import pathlib
import time
from ctypes import wintypes

import voice_common as vc

PROJECTS = pathlib.Path.home() / ".claude" / "projects"
_cache = {"t": 0.0, "tabs": set()}

KEYEVENTF_UNICODE, KEYEVENTF_KEYUP, VK_RETURN = 0x0004, 0x0002, 0x0D


class _KI(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _MI(ctypes.Structure):          # serve solo a dare all'unione la dimensione corretta
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _U(ctypes.Union):
    _fields_ = [("ki", _KI), ("mi", _MI)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def known_tabs():
    """Nomi di scheda delle chat note (ricalcolati al massimo ogni 20 s)."""
    if time.time() - _cache["t"] < 20:
        return _cache["tabs"]
    tabs = {"claude code"}
    try:
        files = sorted(PROJECTS.glob("*/*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)[:60]
        for p in files:
            t = vc.session_title(str(p)).strip().lower()
            if t:
                tabs.add(t)
    except OSError:
        pass
    _cache.update(t=time.time(), tabs=tabs)
    return tabs


def focused_chat_tab():
    """Nome della scheda se in primo piano c'è VS Code su una chat nota; altrimenti None."""
    parts = vc.foreground_title().split(" - ")
    if len(parts) < 2 or parts[-1].strip().lower() != "visual studio code":
        return None
    tab = " - ".join(parts[:-2] if len(parts) > 2 else parts[:1]).strip().lower()
    return tab if any(vc.tab_matches(tab, t) for t in known_tabs()) else None


def focused_chat_is_listening():
    """True se la chat col focus è agganciata E il suo Monitor è attivo (battito recente): in quel caso la frase passa dal Monitor, non si digita."""
    tab = focused_chat_tab()
    sid = vc.active_session()
    if tab is None or not sid:
        return False
    reg = vc.sessions_load()
    if sid not in reg:
        return False
    title = vc.session_title(reg[sid].get("transcript", "")) or "claude code"
    if not vc.tab_matches(tab, title):
        return False                      # la chat «attiva» per il Monitor non è quella col focus
    try:
        return time.time() - float((vc.RUN / f"watch.{sid}.alive").read_text()) < 10.0
    except (OSError, ValueError):
        return False


def _send(inputs):
    arr = (_INPUT * len(inputs))(*inputs)
    return ctypes.windll.user32.SendInput(len(inputs), arr, ctypes.sizeof(_INPUT))


def _key(vk=0, scan=0, flags=0):
    i = _INPUT(type=1)
    i.u.ki = _KI(vk, scan, flags, 0, 0)
    return i


def write(text, delay=0.0):
    """Digita il testo nella finestra in primo piano, senza Invio. False se Windows ha rifiutato i tasti."""
    ev = []
    for ch in text:
        for code in (ord(ch),) if ord(ch) < 0x10000 else (0xD800 + ((ord(ch) - 0x10000) >> 10), 0xDC00 + ((ord(ch) - 0x10000) & 0x3FF)):
            ev.append(_key(0, code, KEYEVENTF_UNICODE))
            ev.append(_key(0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
    if not delay:
        return _send(ev) == len(ev)
    for i in range(0, len(ev), 2):          # un carattere alla volta: il Blocco note di Windows 11 perde quelli mandati in blocco
        if _send(ev[i:i + 2]) != 2:
            return False
        time.sleep(delay)
    return True


def press(*vks):
    """Preme insieme i tasti virtuali e li rilascia."""
    ext = {0x2D: 1}                       # Ins «vero», non quello del tastierino: senza, Ctrl+Ins non copia
    _send([_key(v, 0, ext.get(v, 0)) for v in vks] + [_key(v, 0, KEYEVENTF_KEYUP | ext.get(v, 0)) for v in reversed(vks)])


def type_into_focus(text):
    """(True, nome_scheda) se ha digitato e premuto Invio; (False, motivo) altrimenti."""
    tab = focused_chat_tab()
    if tab is None:
        return False, f"il focus non è su una chat (finestra: {vc.foreground_title()[:60]!r})"
    text = " ".join(str(text).split())[:600]
    if not text:
        return False, "testo vuoto"
    if not write(text):
        return False, "SendInput ha rifiutato i tasti"
    time.sleep(0.15)
    if focused_chat_tab() != tab:           # il focus è cambiato mentre scrivevo: non premo Invio
        return False, "il focus è cambiato durante la scrittura: Invio NON premuto"
    _send([_key(VK_RETURN), _key(VK_RETURN, 0, KEYEVENTF_KEYUP)])
    return True, tab
