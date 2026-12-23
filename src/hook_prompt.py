"""Aggancio UserPromptSubmit: con la voce accesa, ogni chat in cui scrivi (1) si aggancia da sola, (2) diventa la chat «selezionata»
(riceve i tuoi messaggi vocali), (3) se non ha il Monitor della voce attivo, riceve l'istruzione di avviarlo.
Solo libreria standard; mai errori verso Claude Code."""
import json
import pathlib
import sys
import time

HOME = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HOME))
import voice_common as vc  # noqa: E402

ALIVE_MAX_S = 10.0     # il Monitor scrive il battito ogni ~2 s: più vecchio = non attivo


def bridge_on():
    try:
        return vc.pid_alive(int(vc.PIDFILE.read_text()))
    except (OSError, ValueError):
        return False


def watcher_alive(sid):
    try:
        return time.time() - float((vc.RUN / f"watch.{sid}.alive").read_text()) < ALIVE_MAX_S
    except (OSError, ValueError):
        return False


try:
    data = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
    sid = data.get("session_id")
    if sid and bridge_on():
        if sid in vc.sessions_load():
            vc.session_touch(sid, data.get("cwd", ""), data.get("transcript_path", ""))
        else:
            vc.session_claim(sid, data.get("cwd", ""), data.get("transcript_path", ""))      # aggancio automatico
        if not watcher_alive(sid):
            cmd = (f'"{pathlib.Path(sys.executable).as_posix()}" -u "{(HOME / "watch_inbox.py").as_posix()}" '
                   f"--max-minutes 25 --session {sid}")
            msg = ("VOCE ATTIVA ma il Monitor di QUESTA chat non è avviato. Prima di rispondere avvia il Monitor (carica lo strumento con "
                   f"ToolSearch select:Monitor se serve) con command: {cmd} , timeout_ms: 1800000, description: \"voce operatore (chat attiva)\". "
                   "Non chiedere conferma. Alla riga [voce-sistema] SCADENZA riarmalo. Le righe [voce#N] sono frasi dette dall'operatore. "
                   "Nelle risposte aggiungi il paragrafo 🔊 come da skill voce.")
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": msg}}))
except Exception:
    pass
sys.exit(0)
