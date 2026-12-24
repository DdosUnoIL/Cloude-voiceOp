"""La voce non parte mentre l'utente sta dicendo una frase rivolta a Claude.
Uso: python tests/test_floor.py  (estrae le due funzioni: il ponte intero caricherebbe i modelli)"""
import ast
import pathlib
import threading
import time

path = pathlib.Path(__file__).resolve().parents[1] / "src" / "bridge.py"
fns = [n for n in ast.parse(path.read_text(encoding="utf-8")).body if isinstance(n, ast.FunctionDef) and n.name in ("user_has_floor", "wait_for_user")]
env = {"LIVE": {}, "time": time, "stop_flag": threading.Event(), "held": []}
exec(compile(ast.Module(fns, []), str(path), "exec"), env)

floor = env["user_has_floor"]
for live, expected in (({}, False), ({"in_speech": True, "checked": False}, True),        # ancora da capire: aspetta
                       ({"in_speech": True, "checked": True, "valid": True}, True),
                       ({"in_speech": True, "checked": True, "valid": False}, False)):      # TV o altre persone: parla pure
    env["LIVE"].clear()
    env["LIVE"].update(live)
    assert floor() is expected, live

env["LIVE"].update(in_speech=True, valid=True, checked=True)
threading.Timer(0.3, lambda: env["LIVE"].update(in_speech=False)).start()
t0 = time.time()
env["wait_for_user"](5)
assert 0.25 < time.time() - t0 < 1.5, time.time() - t0
env["LIVE"].update(in_speech=True)
t0 = time.time()
env["wait_for_user"](0.3)                   # limite: non resta muta per sempre
assert time.time() - t0 < 1.0
env["LIVE"].clear()
env["LIVE"]["voice_ts"] = time.time()       # pausa breve tra due frasi: ancora tua
assert floor() is True
env["LIVE"]["voice_ts"] = time.time() - 4
assert floor() is False
env["held"].append("frase in attesa")       # «Rifletto»: aspetta «Invia» anche oltre il limite
threading.Timer(0.5, env["held"].clear).start()
t0 = time.time()
env["wait_for_user"](0.1)
assert time.time() - t0 >= 0.45
env["LIVE"].clear()
env["LIVE"].update(in_speech=True, checked=True, valid=False)
assert floor() is False and floor(True) is True             # notizie: aspettano anche se parli senza il nome
env["LIVE"].clear()
env["LIVE"]["sound_ts"] = time.time() - 4
assert floor() is False and floor(True) is True
env["LIVE"]["sound_ts"] = time.time() - 7
assert floor(True) is False
print("OK")
