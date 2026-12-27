"""Gli eventi del Claude del programma: si legge il testo pulito, la conversazione si salva, i token si contano."""
import json
import os
import pathlib
import sys
import tempfile

os.environ["VOICE_OPERATOR_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import agent  # noqa: E402

said, notes = [], []
agent.vc.enqueue_speech = lambda text, **k: said.append(text)
agent.vc.conv_append = lambda kind, text: notes.append(text)
agent.vc.RUN.mkdir(parents=True, exist_ok=True)
proc = type("P", (), {"pending": 1})()


def text(t, **extra):
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": t}]}, **extra}


agent.handle({"type": "system", "subtype": "init", "session_id": "abc"}, proc, "C:/x")
assert json.loads(agent.STATE.read_text()) == {"sid": "abc", "cwd": "C:/x"}
agent.handle(text("**Fatto**.\n\nHo aperto `tutto`."), proc, "C:/x")
assert said == ["Fatto . Ho aperto tutto."] or said == ["Fatto. Ho aperto tutto."], said
agent.handle(text("Trovato.\n\nSources:\n- una pagina"), proc, "C:/x")
assert said.pop() == "Trovato."
agent.handle(text("lavoro di un aiutante", parent_tool_use_id="t1"), proc, "C:/x")
assert len(said) == 1
agent.handle(text("dettagli a video\n\n🔊 Solo questo."), proc, "C:/x")
assert said[-1] == "Solo questo."
agent.handle({"type": "result", "usage": {"input_tokens": 3, "output_tokens": 4}}, proc, "C:/x")
assert proc.pending == 0 and agent.vc.tokens()["claude"] == 7
print("OK")
