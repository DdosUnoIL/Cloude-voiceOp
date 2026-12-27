"""Con «Rifletto» acceso le frasi si raccolgono (anche senza «Claude») e partono insieme solo con «Invia».
Uso: python tests/test_hold.py  (estrae solo le funzioni: il ponte intero caricherebbe i modelli)"""
import ast
import pathlib
import tempfile
import time
import types

path = pathlib.Path(__file__).resolve().parents[1] / "src" / "bridge.py"
fns = [n for n in ast.parse(path.read_text(encoding="utf-8")).body if isinstance(n, ast.FunctionDef) and n.name in ("deliver", "flush_held")]
run = pathlib.Path(tempfile.mkdtemp())
sent = []
env = {"time": time, "held": [], "follow": types.SimpleNamespace(COPIED=types.SimpleNamespace(match=lambda t: None), SELECTION=types.SimpleNamespace(match=lambda t: t == "traduci"), SEND=types.SimpleNamespace(match=lambda t: None), answers=lambda t: False), "LIVE": {}, "window_until": 0.0, "log": lambda m: None, "norm": str.split,
       "re": __import__("re"), "phantom": lambda t: False, "echo_like": lambda t: False, "C": {"conversation_window_s": 25},
       "strip_wake": lambda t: (t.removeprefix("Claude "), t.startswith("Claude ")),
       "send": lambda rest, woke: sent.append((rest, woke)),
       "vc": types.SimpleNamespace(HOLD=run / "hold", SEND=run / "send", conv_append=lambda *a: None)}
exec(compile(ast.Module(fns, []), str(path), "exec"), env)

env["vc"].HOLD.touch()
env["deliver"]("Claude prima parte")
env["deliver"]("seconda parte senza nome")
assert sent == [] and env["LIVE"]["held"] == 2
env["deliver"]("traduci")                       # un comando parte subito, il resto resta in attesa
assert sent == [("traduci", True)] and len(env["held"]) == 2
sent.clear()
env["vc"].SEND.touch()
env["flush_held"]()
assert sent == [("prima parte seconda parte senza nome", True)] and not env["held"] and not env["vc"].SEND.exists()
env["flush_held"]()                         # niente in attesa: non parte nulla
assert len(sent) == 1

env["vc"].HOLD.unlink()                     # OFF: tutto come prima
env["deliver"]("frase senza nome")
env["deliver"]("Claude frase normale")
assert sent[1:] == [("frase normale", True)]
print("OK")
