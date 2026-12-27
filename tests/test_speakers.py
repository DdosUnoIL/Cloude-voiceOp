"""Più persone in un video: ognuna il suo numero e la sua voce."""
import os
import pathlib
import sys
import tempfile
from types import SimpleNamespace as N

os.environ["VOICE_OPERATOR_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import numpy as np  # noqa: E402

import speakers  # noqa: E402
import voice_common as vc  # noqa: E402

# impronta finta: il «timbro» è il volume del pezzo
embed = lambda a: np.eye(3)[int(round(float(a.mean()) * 10)) - 1]
rate = 48000
level = lambda x, s: np.full(int(s * rate), int(x * 32768), np.int16)
pcm = np.concatenate([level(0.1, 3), level(0.2, 3), level(0.1, 3), level(0.3, 1.5)]).tobytes()
word = lambda text, start, end: N(word=" " + text, start=start, end=end)
words = [word("Ciao.", 0.0, 3.0), word("Salve", 3.0, 4.0), word("a tutti.", 4.0, 6.0), word("Bene.", 6.0, 9.0),
         word("Sì.", 9.0, 10.5)]

voices = speakers.Voices(embed)
got = voices.turns(pcm, rate, words)
# l'ultima frase è troppo corta per aprire una voce nuova: resta a chi parlava
assert got == [(0, "Ciao."), (1, "Salve a tutti."), (0, "Bene. Sì.")], got
assert len(voices.sums) == 2

# senza modello: una sola persona, e non servono i tempi delle parole
assert speakers.Voices().turns(b"", rate, [N(word=" uno"), N(word=" due")]) == [(0, "uno due")]

# ogni persona la sua voce; la prima tiene quella scelta dal menu
models = vc.HOME / "models"
models.mkdir(parents=True, exist_ok=True)
for name in ("it_IT-paola-medium.onnx", "it_IT-riccardo-x_low.onnx"):
    (models / name).write_bytes(b"")
    (models / (name + ".json")).write_bytes(b"")
(models / "kokoro-v1.0.onnx").write_bytes(b"")
vc.set_choice("piper", "it_IT-paola-medium.onnx")
assert vc.voice_for(2)["voice"] == "it_IT-paola-medium.onnx"         # di serie una voce sola
vc.set_option("video_voices", True)
names = [vc.voice_for(n)["voice"] for n in (0, 1, 2, 3, 4, 5)]
assert names[0] == names[1] == "it_IT-paola-medium.onnx" and len(set(names[1:5])) == 4, names
assert names[4] == "it_IT-riccardo-x_low.onnx" and names[5] == names[2], names

vc.enqueue_speech("ciao", dedupe_s=0, video=True, who=2)
assert [p.name.split(".", 1)[1] for p in vc.SPEAK_DIR.glob("*.video.txt")] == ["v2.video.txt"]
print("ok")
