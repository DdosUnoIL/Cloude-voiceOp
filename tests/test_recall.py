"""Testo scritto e memoria fra chat: python tests/test_recall.py"""
import json
import os
import pathlib
import sys
import tempfile
import time

os.environ["VOICE_OPERATOR_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import voice_common as vc  # noqa: E402

vc.RUN.mkdir(parents=True, exist_ok=True)
vc.session_claim("cli")
time.sleep(0.02)
vc.conv_append("user", "ricorda la canzone")
vc.conv_append("discarded", "rumore")
assert vc.recall("cli") == ""                                  # sempre la stessa chat: niente da ripetere
assert vc.recall("vscode") == "user: ricorda la canzone"       # chat nuova
time.sleep(0.02)
vc.session_claim("vscode")
assert vc.recall("cli") == "user: ricorda la canzone"          # torno indietro dopo aver usato l'altra
print("OK")
