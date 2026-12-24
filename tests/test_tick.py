"""L'animazione non si ferma mai: né se lo stato è illeggibile con «Rifletto» acceso, né per un errore in lettura.
Uso: python tests/test_tick.py"""
import os
import pathlib
import sys
import tempfile
import time
import tkinter as tk

os.environ["VOICE_OPERATOR_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import monitor_gui as g  # noqa: E402
import voice_common as vc  # noqa: E402

vc.RUN.mkdir(parents=True, exist_ok=True)
vc.HOLD.touch()
g.ctl = lambda *a: None
g.bridge_pid = lambda: os.getpid()
g.read_live = lambda: None                      # file riscritto proprio mentre lo leggo

root = tk.Tk()
app = g.App(root)
app.refresh()                                   # non deve sollevare


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        time.sleep(0.01)


def boom():
    raise RuntimeError("errore qualsiasi")


app.refresh = boom
root.report_callback_exception = lambda *a: None
pump(0.5)
before = app.n
pump(0.5)
assert app.n > before + 3, "l'animazione si è fermata"
root.destroy()
print("OK")
