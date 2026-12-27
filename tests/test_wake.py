"""Se «Claude» è stato riconosciuto nel primo secondo, la frase passa anche se la trascrizione finale lo perde.
Uso: python tests/test_wake.py  (estrae solo deliver: il ponte intero caricherebbe i modelli)"""
import ast
import json
import pathlib
import threading
import time
import types

path = pathlib.Path(__file__).resolve().parents[1] / "src" / "bridge.py"
fns = [n for n in ast.parse(path.read_text(encoding="utf-8")).body if isinstance(n, ast.FunctionDef) and n.name in ("deliver", "send")]
sent = []
vc = types.SimpleNamespace(conv_append=lambda kind, text: sent.append((kind, text)), INBOX=None, HISTORY=None, HOLD=pathlib.Path("nessun-hold"), own_claude=lambda: False, fixed_target=lambda: None)
env = {"time": time, "json": json, "vc": vc, "router": types.SimpleNamespace(handle=lambda t: None, understand=lambda t: (False, t, None), LOCAL_ONLY=types.SimpleNamespace(set=lambda v: None)), "follow": types.SimpleNamespace(command=lambda t: None, answers=lambda t: False), "web": types.SimpleNamespace(wants=lambda: False, needs_link=lambda: False), "window_until": 0.0, "LIVE": {}, "speaking": threading.Event(),
       "C": {"type_into_focus": False, "conversation_window_s": 25, "ack_phrases": []},
       "re": __import__("re"), "norm": str.split, "phantom": lambda t: False, "echo_like": lambda t: False, "log": lambda m: None,
       "strip_wake": lambda t: (t, False),           # la trascrizione finale non contiene il nome
       "open": lambda *a, **k: __import__("io").StringIO()}
exec(compile(ast.Module(fns, []), str(path), "exec"), env)

env["deliver"]("mi senti", False)
assert sent[-1] == ("discarded", "mi senti"), sent
env["deliver"]("mi senti", True)
assert sent[-1] == ("user", "mi senti"), sent
print("OK")

# una frase inventata in coda non rovina il comando
said, env["phantom"], env["send"] = [], lambda t: t.startswith("Grazie"), lambda t, woke: said.append(t)
env["deliver"]("Apri una pagina vuota in blocco note. Grazie a tutti", True)
assert said == ["Apri una pagina vuota in blocco note."], said

# il nome dopo le voci della stanza vale lo stesso
env["window_until"], said[:] = 0.0, []
env["strip_wake"] = lambda t: (t.split(", ", 1)[1], True) if t.startswith("Operatore, ") else (t, False)
env["deliver"]("Ok, adesso possiamo... Operatore, apri il blocco note.")
assert said == ["apri il blocco note."], said
print("OK nome a metà")
