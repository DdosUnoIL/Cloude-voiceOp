"""Autotest dei componenti SENZA microfono: Piper sintetizza frasi, VAD le vede, Whisper le ritrascrive.
Audio SINTETICO (non voce umana reale): misura che la catena funzioni e quanto sia veloce, non l'accuratezza sul parlato vero.
"""
import sys
import time

import lang
import voice_common as vc

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

vc.add_cuda_dlls()
import numpy as np  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402
from piper import PiperVoice  # noqa: E402
from pysilero_vad import SileroVoiceActivityDetector  # noqa: E402

C = vc.cfg()
PHRASES = lang.renamed(vc.tr()["selftest"], vc.cfg()["wake_name"])
voice = PiperVoice.load(str(vc.HOME / "models" / C["voice_model"]))
t0 = time.time()
model = WhisperModel(C["whisper_model"], device=C["whisper_device"], compute_type=C["whisper_compute"])
print(f"Whisper caricato su {C['whisper_device']} in {time.time()-t0:.1f}s")
vad = SileroVoiceActivityDetector()
CH = vad.chunk_samples() if callable(vad.chunk_samples) else vad.chunk_samples


def words(s):
    return lang.norm(s, C["language"])


def wer(ref, hyp):
    r, h = words(ref), words(hyp)
    d = [[0] * (len(h) + 1) for _ in range(len(r) + 1)]
    for i in range(len(r) + 1): d[i][0] = i
    for j in range(len(h) + 1): d[0][j] = j
    for i in range(1, len(r) + 1):
        for j in range(1, len(h) + 1):
            d[i][j] = min(d[i-1][j] + 1, d[i][j-1] + 1, d[i-1][j-1] + (r[i-1] != h[j-1]))
    return d[-1][-1] / max(1, len(r))


tot = []
for ph in PHRASES:
    t1 = time.time()
    chunks = list(voice.synthesize(ph))
    sr = chunks[0].sample_rate
    pcm = np.concatenate([c.audio_int16_array for c in chunks]).astype(np.float32) / 32768.0
    tts_s = time.time() - t1
    n = int(len(pcm) * 16000 / sr)
    pcm16 = np.interp(np.linspace(0, len(pcm) - 1, n), np.arange(len(pcm)), pcm).astype(np.float32)
    raw = (pcm16 * 32767).astype(np.int16).tobytes()
    vad.reset()
    probs = [vad(raw[i:i + CH * 2]) for i in range(0, len(raw) - CH * 2, CH * 2)]
    speech = sum(p > 0.5 for p in probs) * CH / 16000
    t2 = time.time()
    segs, _ = model.transcribe(pcm16, language=C["language"], beam_size=1, condition_on_previous_text=False,
                               initial_prompt=C["prompt_hint"])
    hyp = " ".join(s.text.strip() for s in segs)
    asr_s = time.time() - t2
    e = wer(ph, hyp)
    tot.append(e)
    if i_wake := lang.strip_wake(ph, C["language"], C["wake_words"])[1]:
        print(f"parola di attivazione riconosciuta: {lang.strip_wake(hyp, C['language'], C['wake_words'])[1]}")
    print(f"TTS {tts_s:.2f}s | audio {len(pcm)/sr:.1f}s, VAD voce {speech:.1f}s | ASR {asr_s:.2f}s | WER {e:.0%}\n  ref: {ph}\n  hyp: {hyp}")
print(f"WER medio {np.mean(tot):.0%} su {len(tot)} frasi sintetiche")
