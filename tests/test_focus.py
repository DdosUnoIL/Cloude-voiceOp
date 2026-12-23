"""Controllo della scelta della chat attiva. Uso: python tests/test_focus.py [cartella del codice]"""
import os
import pathlib
import sys
import tempfile
import time

os.environ["VOICE_OPERATOR_HOME"] = tempfile.mkdtemp()
src = sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(src))

import voice_common as vc  # noqa: E402
import typer  # noqa: E402

vc.RUN = pathlib.Path(tempfile.mkdtemp())
vc.SESSIONS = vc.RUN / "sessions.json"
LONG = "Voice operator progetto workspace"
titles = {"a": LONG, "b": "Altra chat", "old": "Chat chiusa"}
vc.session_title = lambda path: titles.get(path, "")
typer.known_tabs = lambda: {t.lower() for t in titles.values()} | {"claude code"}


def look_at(window):
    vc.foreground_title = lambda: window


def beat(sid):
    (vc.RUN / f"watch.{sid}.alive").write_text(str(time.time()))


vc.session_claim("a", "c:/x/voice", "a")
vc.session_claim("b", "c:/x/voice", "b")          # più recente di "a"
beat("a")

look_at("Voice operator progetto … - voice - Visual Studio Code")      # VS Code tronca i nomi lunghi
assert typer.focused_chat_tab() is not None, "nome troncato non riconosciuto"
assert vc.active_session() == "a", vc.active_session()
assert typer.focused_chat_is_listening()

look_at("note.md - voice - Visual Studio Code")                       # un file aperto: mai digitare
assert typer.focused_chat_tab() is None

time.sleep(0.02)
vc.session_claim("old", "d:/altro", "old")        # ultima agganciata, ma nessuno in ascolto
look_at("Voice Operator")                         # finestra del programma, non VS Code
assert vc.active_session() == "a", "scelta una chat che non ascolta: " + vc.active_session()
print("OK")
