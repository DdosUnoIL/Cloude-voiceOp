"""Un video che ricomincia da capo non si traduce due volte."""
import os
import pathlib
import sys
import tempfile

os.environ["VOICE_OPERATOR_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import follow  # noqa: E402

first = "during the judicial reform they were very political and suddenly they allow it".split()
assert follow.repeated("During the judicial reform, they were very political.", first)
assert follow.repeated("they were very political and suddenly they allow", first)
assert not follow.repeated("the minister said the government will meet tomorrow morning", first)
assert not follow.repeated("yes, very political", first)

# un reel che ricomincia a metà di un pezzo: si riconosce dalle prime parole
opening = "did you already kill an old one today which old one you did not know that".split()
past = opening + "to be in the party you have to kill old people what else".split()
says = lambda text: [type("W", (), {"word": " " + w})() for w in text.split()]
assert follow.restart(says("never heard such a thing did you just kill an old won today which"), past) == (5, False)
assert follow.restart(says("well did you already kill an old one today which old one you did not know"), past) == (1, True)
# un ritornello: comincia come l'inizio, poi va avanti diverso
assert follow.restart(says("did you already kill an old one and then the government fell apart because nobody cared"), past) == (None, False)
assert follow.restart(says("never heard such"), past) == (None, False)
assert follow.restart(says("did you already kill an old one today"), opening) == (None, False)      # all'inizio non si ferma

# l'ascolto intero, con microfono e modelli finti: ogni pezzo nuovo si traduce, al secondo pezzo già sentito si ferma
heard = iter(["one two three four five six", "seven eight nine ten eleven twelve", "one two three four five six", "seven eight nine ten eleven twelve"])
said, errors = [], []
notes = []
follow.vc.conv_append = lambda kind, text: notes.append(text)


def fake(self, *a, **k):
    words = [type("P", (), {"word": " " + w, "end": 0.0})() for w in next(heard).split()]
    return [type("S", (), {"words": words})()], None


follow.whisper = type("W", (), {"transcribe": fake})()
follow.router.translate = lambda text: "T " + text.split()[0]
follow.vc.enqueue_speech = lambda text, **k: said.append(text)
follow.log = errors.append
follow.save_wave = lambda *a: None
follow.period = lambda words, seconds: None      # ogni pezzo è già un periodo intero
follow.record = lambda piece: [piece(b"xx") for _ in range(4)] and True
follow.halt.clear()
follow.live_video()
assert notes == ["one two three four five six", "seven eight nine ten eleven twelve"]
assert said == ["T one", "T seven", follow.vc.tr()["r_video_done"]] and errors == ["DIRETTA: il video si ripete, mi fermo"], (said, errors)
print("OK")
