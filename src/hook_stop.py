"""Aggancio Stop di Claude Code: a fine turno accoda alla voce il paragrafo marcato con 🔊.

Solo libreria standard (parte ad ogni fine turno di OGNI sessione). Parla soltanto se:
  1. il ponte vocale è acceso (run/status.json con pid vivo), e
  2. l'ultimo messaggio dell'assistente contiene un paragrafo che inizia con 🔊.
Le sessioni che non usano la voce non scrivono mai 🔊, quindi restano mute.
Mai errori verso Claude Code: qualsiasi problema va in run/hook.log ed esce con codice 0.
"""
import json
import os
import pathlib
import re
import sys
import time

HOME = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HOME))
import voice_common  # noqa: E402  (solo libreria standard)

RUN = voice_common.RUN


def note(msg):
    try:
        RUN.mkdir(exist_ok=True)
        with open(RUN / "hook.log", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
    except OSError:
        pass


def bridge_alive():
    try:
        st = json.loads((RUN / "status.json").read_text(encoding="utf-8"))
        if st.get("state") == "stopped":
            return False
        return voice_common.pid_alive(st["pid"])
    except (OSError, ValueError, KeyError):
        return False


def last_assistant_text(data):
    t = data.get("last_assistant_message")
    if isinstance(t, str) and t.strip():
        return t
    path = data.get("transcript_path")
    if not path or not os.path.exists(path):
        return ""
    with open(path, "r", encoding="utf-8") as f:
        lines = f.readlines()
    for line in reversed(lines):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        msg = e.get("message") if isinstance(e, dict) else None
        if e.get("type") == "assistant" and isinstance(msg, dict):
            parts = [b.get("text", "") for b in msg.get("content", []) if isinstance(b, dict) and b.get("type") == "text"]
            txt = "\n".join(p for p in parts if p).strip()
            if txt:
                return txt
    return ""


def spoken_block(text):
    m = re.search(r"🔊\s*(.+?)(?:\n\s*\n|\Z)", text, re.S)
    if not m:
        return ""
    s = m.group(1)
    s = re.sub(r"```.*?```", " ", s, flags=re.S)
    s = re.sub(r"`([^`]*)`", r"\1", s)
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"https?://\S+", " ", s)
    s = re.sub(r"[*_#>|]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:700]


def main():
    if voice_common.own_claude() or os.environ.get("VOICE_OPERATOR_AGENT"):
        return          # la voce la fa il Claude del programma: le chat restano mute
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")   # stdin di Windows non è UTF-8 per default: l'emoji 🔊 si rovinerebbe
    except ValueError:
        return
    alive = bridge_alive()
    reg = voice_common.sessions_load()     # sessioni agganciate alla voce (voice.ps1 claim): le altre restano mute
    if reg and data.get("session_id") not in reg:
        alive = False
    text = last_assistant_text(data) if alive else ""
    say = spoken_block(text) if alive else ""
    # diagnostica: prova che l'aggancio è davvero partito da QUESTA sessione (le impostazioni si leggono all'avvio della sessione)
    try:
        (RUN / "hook-last.json").write_text(json.dumps({"ts": time.time(), "keys": sorted(data.keys()), "bridge_alive": alive,
                                                        "found_block": bool(say), "session": data.get("session_id")}), encoding="utf-8")
    except OSError:
        pass
    if not say:
        return
    voice_common.enqueue_speech(say)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # mai rompere Claude Code
        note(f"errore hook: {e!r}")
    sys.exit(0)
