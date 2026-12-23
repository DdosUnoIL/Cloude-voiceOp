"""La sfera di luce della finestra: un fotogramma PPM calcolato con numpy, mostrato con tk.PhotoImage."""
import colorsys
import functools

import numpy as np

ANGLES = np.linspace(-np.pi, np.pi, 720, dtype=np.float32)


@functools.lru_cache(maxsize=4)
def _polar(size):
    """Solo i pixel dentro il cerchio: indice nell'immagine, raggio 0..1 e angolo (indice in ANGLES)."""
    y, x = (np.mgrid[0:size, 0:size].astype(np.float32) - (size - 1) / 2) / (size / 2)
    r = np.hypot(x, y).ravel()
    inside = np.flatnonzero(r < 1)
    a = np.arctan2(y, x).ravel()[inside]
    return inside, r[inside], ((a + np.pi) / (2 * np.pi) * 719).astype(np.intp)


def _rgb(h, light):
    return [v * 255 for v in colorsys.hls_to_rgb(h % 1.0, light, 0.95)]


def frame(size, amp, phase, color, bg):
    """`amp` 0..1 = volume; `color` e `bg` sono #rrggbb. Ritorna i byte di un'immagine PPM size x size."""
    inside, r, ai = _polar(size)
    hue = colorsys.rgb_to_hls(*(int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)))[0]
    base = np.array([int(bg[i:i + 2], 16) for i in (1, 3, 5)], np.float32)
    edge = 2.0 / size                                           # un pixel, in unità di raggio
    breath = 0.012 * np.sin(phase * 0.6)                        # anche in silenzio la sfera respira
    weights = np.empty((13, len(r)), np.float32)                # quanto di ogni colore va in ogni pixel
    colors = []
    for k in range(5):                                          # cinque veli con bordo luminoso
        wob = np.sin(ANGLES * (3 + k) + phase * (1 + k * 0.3)) * np.cos(ANGLES * 2 - phase * 0.5)
        radius = (0.42 + k * 0.052 + breath + amp * (0.075 + k * 0.03) * wob).astype(np.float32)[ai]
        d = r - radius
        weights[2 * k] = np.minimum(np.maximum(0.5 - d / edge, 0), 1) * (0.07 + 0.05 * np.minimum(r / radius, 1) ** 3)
        thin = d * d / (edge * edge * 1.4)
        wide = d * d / 0.002
        weights[2 * k + 1] = 0.62 / (1 + thin * thin) + 0.14 / (1 + wide * wide)
        colors += [_rgb(hue + k * 0.038, 0.55), _rgb(hue + k * 0.038, 0.66)]
    core = np.maximum(1 - r / (0.46 + amp * 0.24), 0)
    weights[10] = core * np.sqrt(core)
    weights[11] = core * core * core * core
    weights[12] = (0.06 + 0.1 * amp) / (1 + (r / 0.6) ** 8)     # alone
    colors += [_rgb(hue, 0.58), [230, 230, 230], _rgb(hue, 0.5)]
    light = weights.T @ np.array(colors, np.float32)
    fade = np.minimum((1 - r) / 0.16, 1)[:, None]               # ai bordi torna lo sfondo
    img = np.empty((size * size, 3), np.uint8)
    img[:] = base
    img[inside] = base + (np.minimum(light + base, 255) - base) * fade
    return b"P6 %d %d 255\n" % (size, size) + img.tobytes()
