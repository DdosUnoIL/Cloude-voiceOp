"""Aggancio PreToolUse: (1) aggancia la sessione alla voce, (2) racconta a voce cosa sto facendo.

Solo libreria standard. Mai errori verso Claude Code (qualsiasi problema -> run/hook.log, uscita 0).
 - AGGANCIO: se il comando Bash/PowerShell contiene `voice.ps1 claim`, questa sessione diventa LA sessione vocale
   (run/sessions.json). Le sessioni non agganciate restano mute; riceve i messaggi vocali la chat ATTIVA.
 - NARRAZIONE: per la sola sessione agganciata, a ogni strumento importante accoda una frase breve
   ("Leggo il file bridge punto py"). Al massimo una ogni 7 s, mai se la voce sta ancora parlando o ha altro in coda.
"""
import json
import os
import pathlib
import re
import sys
import time

HOME = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HOME))
import voice_common  # noqa: E402

RUN = voice_common.RUN

MIN_GAP_S = 7.0


def note(msg):
    try:
        RUN.mkdir(exist_ok=True)
        with open(RUN / "hook.log", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} pretool: {msg}\n")
    except OSError:
        pass


def pron(name):
    """Nome file pronunciabile: voice_common.py -> 'voice common punto py'."""
    base = os.path.basename(str(name).replace("\\", "/"))
    return re.sub(r"[_\-]+", " ", base).replace(".", " punto ").strip()


def phrase(tool, inp):
    if tool == "Read":
        return f"Leggo il file {pron(inp.get('file_path', ''))}."
    if tool in ("Edit", "MultiEdit"):
        return f"Modifico il file {pron(inp.get('file_path', ''))}."
    if tool == "Write":
        return f"Scrivo il file {pron(inp.get('file_path', ''))}."
    if tool == "Grep":
        return "Cerco nel codice."
    if tool == "Glob":
        return "Cerco dei file."
    if tool in ("Bash", "PowerShell"):
        d = str(inp.get("description", "")).strip()
        return (d if 4 < len(d) <= 100 else "Eseguo un comando.").rstrip(".") + "."
    if tool == "Agent":
        d = str(inp.get("description", "")).strip()
        return f"Avvio un agente: {d}." if d else "Avvio un agente."
    if tool == "WebSearch":
        return "Cerco sul web."
    if tool == "Skill":
        return f"Uso la skill {pron(inp.get('skill', ''))}."
    return ""        # altri strumenti: silenzio


def narration_on():
    try:
        return bool(json.loads((RUN / "narration.json").read_text(encoding="utf-8-sig")).get("on", True))
    except (OSError, ValueError):
        return True     # predefinito: acceso


def main():
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
    except ValueError:
        return
    sid = data.get("session_id")
    tool = data.get("tool_name", "")
    inp = data.get("tool_input") or {}

    # 1) aggancio della sessione alla voce
    if tool in ("Bash", "PowerShell") and "voice.ps1" in str(inp.get("command", "")) and re.search(r"voice\.ps1['\"]?\s+claim\b", str(inp.get("command", ""))):
        voice_common.session_claim(sid, data.get("cwd", ""), data.get("transcript_path", ""))
        return

    # 2) narrazione, solo per la sessione agganciata
    if not sid or sid not in voice_common.sessions_load() or voice_common.active_session() != sid or not narration_on():
        return          # solo la chat attiva racconta cosa fa
    st = RUN / "status.json"
    try:
        stj = json.loads(st.read_text(encoding="utf-8"))
        if stj.get("state") in ("stopped",) or not voice_common.pid_alive(stj["pid"]):
            return
    except (OSError, ValueError, KeyError):
        return
    text = phrase(tool, inp)
    if not text:
        return
    ts = RUN / "narrate.ts"
    try:
        if time.time() - float(ts.read_text()) < MIN_GAP_S:
            return
    except (OSError, ValueError):
        pass
    if stj.get("state") == "speaking" or any(voice_common.SPEAK_DIR.glob("*.txt")):
        return          # niente accumulo: la narrazione non deve restare indietro rispetto al lavoro
    if voice_common.enqueue_speech(text, dedupe_s=0):
        ts.write_text(str(time.time()))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # mai rompere Claude Code
        note(f"errore: {e!r}")
    sys.exit(0)
