"""Con le cuffie non c'è eco: una frase che ripete le parole appena dette dalla voce è dell'utente.
Uso: python tests/test_echo.py  (estrae solo echo_like: il ponte intero caricherebbe i modelli)"""
import ast
import collections
import difflib
import pathlib
import time
import types

path = pathlib.Path(__file__).resolve().parents[1] / "src" / "bridge.py"
fn = next(n for n in ast.parse(path.read_text(encoding="utf-8")).body if isinstance(n, ast.FunctionDef) and n.name == "echo_like")
said = "la regola vale in tutti i progetti e chiedo conferma solo per le cose distruttive"
env = {"time": time, "difflib": difflib, "norm": str.split, "out_name": "Altoparlanti (Realtek)",
       "vc": types.SimpleNamespace(is_headphones=lambda n: "Cuffie" in n),
       "recent_spoken": collections.deque([(time.time(), said.split())])}
exec(compile(ast.Module([fn], []), str(path), "exec"), env)
heard = "chiedo conferma solo per le cose distruttive"

assert env["echo_like"](heard) is True          # casse: il confronto resta
env["out_name"] = "Cuffie (WH-1000XM3)"
assert env["echo_like"](heard) is False, "con le cuffie la frase dell'utente viene persa"
print("OK")

import pathlib, sys  # noqa: E402
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import lang  # noqa: E402
assert lang.says("uno due tre Operatore", ["operatore"]) and lang.says("Benvenuto in Voice Operator", ["operatore"])
assert not lang.says("opera in corso", ["operatore"]) and lang.says("ciao Claude", ["claude"])
print("OK nome")
