"""Chi parla in un video: un'impronta di ogni voce, confrontata con quelle già sentite. Tutto sul PC, sul processore.
Senza il modello (installazione vecchia) è come se parlasse sempre la stessa persona."""
import numpy as np

import voice_common as vc

SAME = 0.5                  # somiglianza minima: nelle prove la stessa voce sta sopra 0,65, voci diverse sotto 0,4
NEW_S, KNOWN_S = 2.0, 1.0   # secondi per aprire una voce nuova e per riconoscerne una: sotto, l'impronta non è affidabile
PAUSE_S = 0.3
MAX_VOICES = 8
RATE = 16000
_model = None               # None = non ancora provato, False = non disponibile


def model():
    global _model
    if _model is None:
        path = vc.HOME / "models" / "speaker.onnx"
        _model = False
        if path.exists():
            try:
                import sherpa_onnx
                _model = sherpa_onnx.SpeakerEmbeddingExtractor(
                    sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(path), num_threads=2))
            except Exception:  # noqa: BLE001 — pacchetto mancante o file rotto: la traduzione va avanti lo stesso
                pass
    return _model


def fingerprint(samples):
    """Impronta (lunga 1) di `samples`, float a 16 kHz."""
    stream = model().create_stream()
    stream.accept_waveform(RATE, samples)
    stream.input_finished()
    v = np.array(model().compute(stream))
    return v / (np.linalg.norm(v) or 1)


class Voices:
    """Le voci sentite in UN video."""

    def __init__(self, embed=None):
        self.embed, self.sums, self.last = embed, [], 0

    def who(self, samples, seconds):
        """0, 1, 2…: la persona che dice questa frase."""
        if seconds < KNOWN_S:
            return self.last
        v = (self.embed or fingerprint)(samples)
        scores = [float(v @ s) / float(np.linalg.norm(s)) for s in self.sums]
        best = int(np.argmax(scores)) if scores else 0
        if scores and (scores[best] >= SAME or len(scores) >= MAX_VOICES):
            self.sums[best] = self.sums[best] + v
        elif seconds >= NEW_S:
            best = len(self.sums)
            self.sums.append(v)
        else:
            return self.last
        self.last = best
        return best

    def turns(self, pcm, rate, words):
        """[(persona, testo)] dalle parole di Whisper (con i tempi) e dall'audio int16 in cui stanno. `rate` multiplo di 16 kHz."""
        text = lambda group: "".join(w.word for w in group).strip()
        if not words or not (self.embed or model()):
            return [(0, text(words))] if words else []
        step = rate // RATE
        a = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
        a = a[:len(a) // step * step].reshape(-1, step).mean(axis=1)
        phrases = [[words[0]]]
        for before, word in zip(words, words[1:]):
            if before.word.strip().endswith((".", "?", "!", "\u2026")) or word.start - before.end > PAUSE_S:
                phrases.append([])
            phrases[-1].append(word)
        out = []
        for group in phrases:
            start, end = group[0].start, group[-1].end
            n = self.who(a[int(start * RATE):int(end * RATE)], end - start)
            if out and out[-1][0] == n:
                out[-1][1].extend(group)
            else:
                out.append((n, list(group)))
        return [(n, text(group)) for n, group in out]
