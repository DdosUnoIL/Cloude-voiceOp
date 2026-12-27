"""«Fisso»: ogni richiesta va al bersaglio scelto, salvo che sia detto a chi."""
import ast
import json
import pathlib
import threading
import time
import types

path = pathlib.Path(__file__).resolve().parents[1] / "src" / "bridge.py"
fns = [n for n in ast.parse(path.read_text(encoding="utf-8")).body if isinstance(n, ast.FunctionDef) and n.name == "send"]
went, target = [], ["finestra"]
nothing = lambda *a, **k: None
vc = types.SimpleNamespace(conv_append=nothing, fixed_target=lambda: target[0], own_claude=lambda: True, enqueue_speech=nothing, cfg=dict,
                           HISTORY=None, INBOX=None)
router = types.SimpleNamespace(understand=lambda t: (False, t, None), LOCAL_ONLY=types.SimpleNamespace(set=nothing),
                               addressed=lambda t: t.startswith("per il computer"), handle=lambda t: went.append("pc") or "",
                               type_at=lambda point, t: went.append(point) or point != "chiusa", for_claude=lambda t: False)
env = {"time": time, "json": json, "vc": vc, "router": router, "follow": types.SimpleNamespace(command=nothing), "LIVE": {}, "window_until": 0.0,
       "web": types.SimpleNamespace(wants=lambda: True, needs_link=lambda: False, send=lambda t: went.append("web")),
       "agent": types.SimpleNamespace(ask=lambda t, typed=False: went.append("claude code")), "speaking": threading.Event(), "log": nothing, "T": {"r_ask": "", "r_claude": "", "fixed_gone": "sparita"},
       "C": {"conversation_window_s": 25, "ack_phrases": []}, "open": lambda *a, **k: __import__("io").StringIO()}
exec(compile(ast.Module(fns, []), str(path), "exec"), env)


def sent(text):
    went.clear()
    env["send"](text, True)
    return went


assert sent("apri il blocco note") == ["finestra"], went
assert sent("per il computer apri il blocco note") == ["pc"], went
target[0] = "chiusa"
assert sent("che tempo fa") == ["chiusa"], went                    # non ripiega su Claude
target[0] = None
assert sent("apri il blocco note") == ["pc"], went
print("OK")
