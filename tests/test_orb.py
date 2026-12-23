import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import numpy as np
import orb


def lit(amp):
    data = orb.frame(200, amp, 1.0, "#c58bff", "#0e1220")
    head, body = data.split(b"\n", 1)
    assert head == b"P6 200 200 255" and len(body) == 200 * 200 * 3
    px = np.frombuffer(body, np.uint8).reshape(200, 200, 3)
    assert tuple(px[0, 0]) == (14, 18, 32)          # the corners are the card background
    return int((px.sum(axis=2) > 180).sum())


assert lit(1.0) > lit(0.0) > 0                      # the sphere grows with the voice
print("OK")
