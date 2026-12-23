"""Per ogni lingua: scarica le voci, la voce dice tre frasi, Whisper le riascolta. Serve il setup fatto.
Uso: <venv>\\Scripts\\python.exe tests/roundtrip.py [codici...]   (cambia la lingua in VOICE_OPERATOR_HOME e poi la ripristina)"""
import pathlib
import subprocess
import sys

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
import voice_common as vc  # noqa: E402
from lang import LANGS  # noqa: E402

before = vc.cfg()["language"]
failed = []
for code in sys.argv[1:] or list(LANGS):
    print(f"===== {code}", flush=True)
    vc.set_language(code)
    if subprocess.run([sys.executable, str(SRC / "selftest.py")]).returncode:
        failed.append(code)
vc.set_language(before)
sys.exit(f"Fallite: {failed}" if failed else 0)
