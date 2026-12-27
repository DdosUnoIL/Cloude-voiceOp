"""Video dal vivo: il taglio cade sulla pausa, e al modello locale si dice da che lingua traduce."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))
import numpy as np

import follow
import router
import voice_common as vc

rate = follow.loopback.RATE
sound = np.full(8 * rate, 3000, np.int16)
sound[6 * rate: int(6.4 * rate)] = 10            # la pausa fra due frasi
head, rest = follow.split_at_pause(sound.tobytes())
assert 6 * rate * 2 <= len(head) <= int(6.4 * rate) * 2, len(head) / 2 / rate
assert head + rest == sound.tobytes()
assert follow.split_at_pause(b"\x00\x00" * 10) == (b"\x00\x00" * 10, b"")

asked = []
router.ready = lambda *a, **k: True
router.request = lambda messages, *a, **k: asked.append(messages[0]["content"]) or "Ciao"
vc.cfg = lambda: {"language": "it", "local_translate": True}
router.translate_here("שלום לכם")
router.translate_here("hello there")
assert "Hebrew text into" in asked[0], asked[0]
assert "user's text into" in asked[1], asked[1]


def words(text):
    return [type("W", (), {"word": " " + w})() for w in text.split()]


assert follow.period(words("uno due. tre quattro."), 8) == 2      # l'ultimo punto non conta: può essere il mio taglio
assert follow.period(words("uno due tre."), 8) == 0               # si aspetta il seguito
assert follow.period(words("uno, due tre"), 8) == 0
assert follow.period(words("uno, due tre"), 11) == 1              # troppo lungo: va bene una virgola
assert follow.period(words("uno due tre"), 25) is None            # troppo lungo e senza segni: tutto
assert not router.translate_here("x") is None
router.request = lambda *a, **k: "I cannot fulfill this request."
assert router.translate_here("x") is None                         # un rifiuto non è una traduzione
print("ok")
