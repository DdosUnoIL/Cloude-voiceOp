"""Il Claude del programma: un processo di Claude Code sempre acceso, solo per la voce. Le frasi gli arrivano dirette e ciò che
risponde si legge: niente chat da agganciare, niente Monitor che scade, niente terminali aperti al volo.
Gira in modalità «auto»: le azioni che il controllo di sicurezza di Claude non approva vengono rifiutate, non eseguite."""
import json
import os
import re
import shutil
import subprocess
import threading

import voice_common as vc
from hook_stop import spoken_block

STATE = vc.RUN / "agent.json"          # la conversazione da riprendere: sopravvive ai riavvii
_proc = None
_lock = threading.Lock()


def _prompt():
    name = vc.LANGS[vc.cfg()["language"]]["name"]
    return (f"You are the voice assistant of Voice Operator on this Windows PC. Do the whole request, every part of it. Your whole reply is read aloud: answer in {name}, in a few short "
            "plain sentences, without markdown, tables, code, paths or links, and without listing sources. Lines starting with [voce] are speech transcriptions and may "
            "contain mistakes: if unclear, ask to repeat. Before anything destructive, ask for confirmation typed from the keyboard "
            "(a line starting with [tastiera]).")


def _saved(state):
    try:
        return json.loads(state.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


# plugin di stile e di lavoro: in una conversazione a voce pesano soltanto (ogni risposta partiva da 78 mila token). security-guidance resta
LIGHT = ("superpowers@claude-plugins-official", "frontend-design@claude-plugins-official", "code-review@claude-plugins-official",
         "claude-code-setup@claude-plugins-official", "claude-mem@thedotmack", "caveman@caveman", "ponytail@ponytail",
         "learn-harness@oliphant-plugins", "voice-operator@cloude-voiceop")


def prepare():
    """Avvia il processo prima della prima frase."""
    with _lock:
        if not _proc or _proc.poll() is not None:
            _start()


def busy():
    """True mentre sta ancora lavorando a una tua richiesta."""
    return bool(_proc and _proc.poll() is None and _proc.pending)


def _start():
    global _proc
    c, saved = vc.cfg(), _saved(STATE)
    cwd = next((d for d in (c.get("agent_cwd"), saved.get("cwd")) if d and os.path.isdir(d)), None)
    if not cwd:            # la cartella dell'ultima chat in cui hai usato la voce
        cwd = next((s.get("cwd") for s in reversed(list(vc.sessions_load().values())) if os.path.isdir(s.get("cwd") or "")),
                   os.path.expanduser("~"))
    args = [shutil.which("claude"), "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
            "--permission-mode", "auto", "--strict-mcp-config", "--model", c["agent_model"],
            "--system-prompt", _prompt()]      # a voce solo il mio: quello di Claude Code pesa migliaia di token
    vc.RUN.mkdir(parents=True, exist_ok=True)
    light = vc.RUN / "agent-settings.json"           # valgono solo per questo processo, le tue impostazioni non cambiano
    light.write_text(json.dumps({"enabledPlugins": {name: False for name in LIGHT}}), encoding="utf-8")
    args += ["--settings", str(light)]
    args += ["--disable-slash-commands", "--tools", "PowerShell,Read,Edit,Write,Glob,Grep,WebSearch"]
    if saved.get("sid") and saved.get("cwd") == cwd:
        args += ["--resume", saved["sid"]]
    vc.RUN.mkdir(parents=True, exist_ok=True)
    with open(vc.RUN / "agent.err", "ab") as err:
        env = {**os.environ, "VOICE_OPERATOR_AGENT": "1"}
        env.update(CLAUDE_CODE_DISABLE_CLAUDE_MDS="1", CLAUDE_CODE_DISABLE_AUTO_MEMORY="1")
        _proc = subprocess.Popen(args, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, env=env, creationflags=0x08000000)
    _proc.pending = 0                                  # frasi mandate e non ancora concluse
    _proc.state, _proc.profile = STATE, c.get("agent_cwd")
    threading.Thread(target=_read, args=(_proc, cwd), daemon=True).start()


def handle(event, proc, cwd):
    """Un evento di Claude: il testo si legge appena arriva, senza aspettare la fine del lavoro."""
    kind = event.get("type")
    if kind == "system" and event.get("subtype") == "init":
        getattr(proc, "state", STATE).write_text(json.dumps({"sid": event.get("session_id"), "cwd": cwd}), encoding="utf-8")
    elif kind == "assistant" and not event.get("parent_tool_use_id"):
        for block in event.get("message", {}).get("content", []):
            text = block.get("text", "").strip() if block.get("type") == "text" else ""
            if not text:
                continue
            text = re.split(r"\n\s*(?:Sources|Fonti)\s*:", text)[0]       # l'elenco delle fonti non si legge
            say = spoken_block(text if "🔊" in text else "🔊 " + "\n".join(x for x in text.split("\n") if x.strip()))
            if len(text) > 700:
                vc.conv_append("note", text)           # la parte che non si legge resta nella finestra
            if say:
                vc.enqueue_speech(say, dedupe_s=0)
    elif kind == "result":
        proc.pending = 0                               # le frasi dette mentre lavorava finiscono nella stessa risposta
        vc.add_tokens("claude", vc.spent(event.get("usage") or {}))


def _read(proc, cwd):
    for line in proc.stdout:
        try:
            handle(json.loads(line.decode("utf-8", errors="replace")), proc, cwd)
        except Exception as e:                         # un evento strano non deve fermare l'ascolto
            print(f"ERRORE Claude interno: {e!r}", flush=True)
    if proc.pending:                                   # è morto senza rispondere: la prossima volta riparte da una conversazione nuova
        proc.state.unlink(missing_ok=True)
        vc.enqueue_speech(vc.tr()["r_claude_lost"], dedupe_s=0)


def ask(text, typed=False):
    """Manda una frase; se il processo non c'è lo avvia. Più frasi di seguito si accodano."""
    global _proc
    message = {"type": "user", "message": {"role": "user", "content": f"[{'tastiera' if typed else 'voce'}] {text}"}}
    with _lock:
        if _proc and _proc.poll() is None and not _proc.pending and _proc.profile != vc.cfg().get("agent_cwd"):
            _proc.stdin.close()                        # cartella cambiata: riparte da lì
            _proc = None
        if not _proc or _proc.poll() is not None:
            _start()
        _proc.pending += 1
        _proc.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
        _proc.stdin.flush()
