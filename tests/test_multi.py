"""Mentre traduce un video fa anche altro: le risposte passano davanti, e solo «ferma» butta la traduzione in coda."""
import os
import pathlib
import sys
import tempfile

os.environ["VOICE_OPERATOR_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import follow  # noqa: E402

vc = follow.vc
vc.enqueue_speech("primo pezzo del video", dedupe_s=0, video=True)
vc.enqueue_speech("risposta a una domanda", dedupe_s=0)
order = sorted(vc.SPEAK_DIR.glob("*.txt"), key=lambda p: (p.name.endswith(".video.txt"), p.name))
assert order[0].read_text(encoding="utf-8") == "risposta a una domanda" and order[1].name.endswith(".video.txt"), order
assert follow.command("basta") == "" and follow.halt.is_set()
assert [p.name.endswith(".video.txt") for p in vc.SPEAK_DIR.glob("*.txt")] == [False]
print("OK")
