"""Mentre la voce parla lo stato resta «speaking», anche se il microfono si riavvia (cuffie collegate).
Uso: python tests/test_status.py [bridge.py]  (estrae solo set_status: il ponte intero caricherebbe i modelli)"""
import ast
import json
import pathlib
import sys
import threading
import time
import types

path = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parents[1] / "src" / "bridge.py")
fn = next(n for n in ast.parse(path.read_text(encoding="utf-8")).body if isinstance(n, ast.FunctionDef) and n.name == "set_status")
seen = []
env = {"os": __import__("os"), "time": time, "json": json, "talking": threading.Event(), "write_live": seen.append,
       "vc": types.SimpleNamespace(STATUS=types.SimpleNamespace(write_text=lambda *a, **k: None))}
exec(compile(ast.Module([fn], []), str(path), "exec"), env)

env["talking"].set()
env["set_status"]("speaking")
env["set_status"]("listening")          # è quello che fa il microfono quando il sistema audio riparte
assert seen[-1] == "speaking", seen
env["talking"].clear()
env["set_status"]("listening")
assert seen[-1] == "listening", seen
print("OK")
