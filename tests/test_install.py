"""L'installatore in sola verifica: su una cartella vuota segnala il problema, scrive il log e non installa nulla.
Uso: python tests/test_install.py"""
import os
import pathlib
import subprocess
import tempfile

repo = pathlib.Path(__file__).resolve().parents[1]
home = pathlib.Path(tempfile.mkdtemp())
r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(repo / "scripts" / "install.ps1"), "-Check", "-Quiet"],
                   env={**os.environ, "VOICE_OPERATOR_HOME": str(home)}, capture_output=True, timeout=120)
assert r.returncode == 1, r
assert "PROBLEM:" in (home / "install.log").read_text(encoding="utf-8-sig")
assert not (home / ".venv").exists()
print("OK")
