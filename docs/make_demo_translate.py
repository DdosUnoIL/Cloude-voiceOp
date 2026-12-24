"""Video per i social (docs/demo_traduzione.mp4): «segui canale» e traduzione di un video, in italiano.

Finestre vere e catena vera: il canale pubblico t.me/s/ynetalerts in un Chrome a profilo vuoto, Whisper che ascolta, Claude
che traduce, la voce di Voice Operator. Il video in ebraico è di prova, creato qui con una voce sintetica: niente di altri.

    uv run --python "%LOCALAPPDATA%\\VoiceOperator\\.venv\\Scripts\\python.exe" --with pillow --with websocket-client python docs/make_demo_translate.py
"""
import json
import shutil
import subprocess
import time
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import make_demo as demo          # finestra, cattura e cartella dati di prova

gui, router, vc, TMP, W, H, FPS = demo.gui, demo.router, demo.vc, demo.TMP, demo.W, demo.H, demo.FPS
SR = demo.SR
(TMP / "config.json").write_text(json.dumps({"language": "it", "welcome_message": "", "user_name": "", "wake_name": "Operatore",
                                             "follow": [], "follow_list": []}), encoding="utf-8")
import follow                     # noqa: E402
from faster_whisper import WhisperModel   # noqa: E402
from piper import PiperVoice      # noqa: E402

HEBREW = ["ברוכים הבאים לסרטון הניסיון שלנו", "היום נראה איך התוכנה מתרגמת מעברית לאיטלקית", "אפשר לעקוב אחרי ערוצים ולשמוע כל הודעה בשפה שלך"]
VOICES = demo.REAL / "models"


def font(n, bold=False):
    return ImageFont.truetype(f"C:/Windows/Fonts/{'segoeuib' if bold else 'segoeui'}.ttf", n)


def resample(audio, rate):
    n = int(len(audio) * SR / rate)
    return np.interp(np.linspace(0, len(audio), n, endpoint=False), np.arange(len(audio)), audio).astype(np.float32)


def piper(voice, text):
    chunks = list(voice.synthesize(text))
    return resample(np.concatenate([c.audio_float_array for c in chunks]), chunks[0].sample_rate)


class Recorder(demo.Recorder):
    card = None                   # funzione che disegna il video di prova al posto della finestra

    def compose(self):
        hwnd, self.hwnd = self.hwnd, None if self.card else self.hwnd
        caption, self.caption, line, self.line = self.caption, "", self.line, ""
        img = super().compose()
        self.hwnd, self.caption, self.line = hwnd, caption, line
        d = ImageDraw.Draw(img)
        d.rectangle((0, 634, W, H), fill="#05060a")
        if self.card:
            self.card(d)
        for y, text, f, colour in ((640, line, font(19), "#dfe4f5"), (672, caption, font(23, True), "#c58bff")):
            while text and d.textlength(text, font=f) > W - 80:
                text = text[:-4].rstrip() + "…"
            d.text(((W - d.textlength(text, font=f)) / 2, y), text, font=f, fill=colour)
        d.text((14, 704), "Registrazione di finestre vere · voci sintetiche", font=font(11), fill="#4d5569")
        return img

    def play(self, audio, line, pan=(1.0, 1.0), speaking=True):
        """Mette `audio` nella colonna sonora da ora (pan = sinistra, destra) senza fermare la registrazione."""
        self.tick()
        self.audio.append((self.now(), audio, pan))
        self.line = line
        if speaking:
            env = [round(float(min(1, np.sqrt(np.mean(audio[i:i + SR // 20] ** 2)) * 6)), 3) for i in range(0, len(audio), SR // 20)]
            self.live = {"state": "speaking", "out_env": env, "out_t0": time.time(), "out_dt": 0.05, "barge_in": True, "output": "Cuffie"}
        return self.now() + len(audio) / SR

    def until(self, moment):
        while self.now() < moment:
            self.tick()
        self.live = {"state": "listening"}

    def save(self):
        self.ff.stdin.close()
        assert self.ff.wait() == 0
        track = np.zeros((int(self.frames / FPS * SR) + SR, 2), np.float32)
        for begin, audio, pan in self.audio:
            i = int(begin * SR)
            piece = audio[:len(track) - i]
            track[i:i + len(piece)] += piece[:, None] * np.array(pan, np.float32)
        with wave.open(str(TMP / "sound.wav"), "wb") as w:
            w.setparams((2, 2, SR, 0, "NONE", ""))
            w.writeframes((np.clip(track, -1, 1) * 32767).astype(np.int16).tobytes())
        out = demo.DOCS / "demo_traduzione.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(TMP / "silent.mp4"), "-i", str(TMP / "sound.wav"),
                        "-c:v", "copy", "-c:a", "aac", "-shortest", "-movflags", "+faststart", str(out)], check=True)
        print(f"{self.frames / FPS:.0f} s -> {out.stat().st_size // 1024} KB")


def main():
    tts = demo.Kokoro(str(VOICES / "kokoro-v1.0.onnx"), str(VOICES / "voices-v1.0.bin"))
    operator = PiperVoice.load(str(VOICES / "it_IT-paola-medium.onnx"))
    hebrew = PiperVoice.load(str(VOICES / "he_IL-saspeech-medium.onnx"))
    whisper = WhisperModel("large-v3-turbo", device="cuda", compute_type="int8_float16")

    def me(text):
        audio, sr = tts.create(text, voice="im_nicola", speed=1.0, lang="it")
        return resample(np.asarray(audio, np.float32), sr)

    # ---- preparato prima: ciò che serve è vero ma l'attesa non interessa a chi guarda ----
    posts = [p for p in follow.fetch("ynetalerts") if len(p[1]) > 25][-2:]
    news = [(router.translate(text.split("למבזק")[0].strip(" 🔴>")) or "").replace("🔴", "").strip() for _, text in posts]
    assert all(news), "traduzione delle notizie non riuscita"

    pieces = [piper(hebrew, t) for t in HEBREW]
    gap = np.zeros(int(1.2 * SR), np.float32)
    clip = np.concatenate([x for p in pieces for x in (p, gap)])
    with wave.open(str(TMP / "clip.wav"), "wb") as w:
        w.setparams((1, 2, SR, 0, "NONE", ""))
        w.writeframes((np.clip(clip, -1, 1) * 32767).astype(np.int16).tobytes())
    speech, _ = whisper.transcribe(str(TMP / "clip.wav"), language="he", vad_filter=True)
    timeline = [(start, router.translate(heard)) for start, heard in follow.timed(speech, 60)]
    assert timeline and all(t for _, t in timeline), "traduzione del video non riuscita"

    chrome = demo.Chrome()
    time.sleep(2)
    web = next(h for h in demo.windows("Google Chrome") if demo.title(h).startswith("about:blank"))
    demo.u32.MoveWindow(demo.wintypes.HWND(web), 60, 40, 1100, 760, True)
    root = demo.tk.Tk()
    gui.App(root)
    root.geometry("+1400+40")
    for _ in range(20):
        root.update()
        time.sleep(0.05)
    r = Recorder(root, tts)
    try:
        def user(text, caption):
            r.caption = caption
            r.log("user", text)
            r.until(r.play(me(text), "Tu: " + text, speaking=False) + 0.4)

        def answer(text, line=None):
            r.log("claude", text)
            r.until(r.play(piper(operator, text), line or "Voice Operator: " + text) + 0.6)

        chrome.open("https://t.me/s/ynetalerts")
        r.hwnd = web
        r.caption = "Canali in ebraico, e tu parli solo italiano?"
        r.wait(5)
        chrome.run("window.scrollTo(0, document.body.scrollHeight)")
        r.wait(2)
        user("Operatore, segui il canale ynet.", "Segui un canale: basta dirlo")
        vc.set_option("follow", ["ynetalerts"])
        vc.set_option("follow_list", ["ynetalerts"])
        answer("Seguo il canale ynetalerts.")
        r.caption = "Ogni notizia nuova arriva tradotta e letta in italiano"
        for text in news:
            answer(text)
        r.wait(1)

        # ---- il video ----
        r.hwnd = None
        level = np.array([np.sqrt(np.mean(clip[i:i + SR // FPS] ** 2)) for i in range(0, len(clip), SR // FPS)])
        state = {"start": None}

        def card(d):
            d.rounded_rectangle((60, 60, 900, 580), 24, fill="#111a33", outline="#2b3a66", width=2)
            d.text((100, 92), "VIDEO DI PROVA IN EBRAICO", font=font(26, True), fill="#8fa8ff")
            elapsed = 0 if state["start"] is None else max(0, r.now() - state["start"])
            at = int(elapsed * FPS)
            for k in range(60):
                i = at - 59 + k
                h = 6 + (min(1.0, level[i] * 7) * 180 if 0 <= i < len(level) else 0)
                d.rounded_rectangle((110 + k * 12.5, 300 - h / 2, 118 + k * 12.5, 300 + h / 2), 4, fill="#35e0c2")
            t, shown = 0.0, ""
            for text, audio in zip(HEBREW, pieces):
                if t <= elapsed and state["start"] is not None:
                    shown = text[::-1]                    # solo lettere ebraiche: invertite si leggono da destra
                t += (len(audio) + len(gap)) / SR
            d.text((480 - d.textlength(shown, font=font(28)) / 2, 450), shown, font=font(28), fill="#ffffff")

        r.card = card
        r.wait(1)
        user("Operatore, traduci in tempo reale.", "Un video in ebraico? Traduzione mentre va")
        state["start"] = r.now()
        r.caption = "Senti solo la traduzione, in italiano"
        busy = 0.0
        for start, text in timeline:
            r.until(max(state["start"] + start + 1.0, busy))
            r.log("claude", text)
            busy = r.play(piper(operator, text), "Voice Operator: " + text) + 0.2
        r.until(max(busy, state["start"] + len(clip) / SR) + 0.8)

        r.card, r.hwnd, r.line = None, web, "Open source · Windows · traduzioni con Claude"
        r.caption = "github.com/DdosUnoIL/Cloude-voiceOp"
        r.wait(5)
        r.save()
    finally:
        root.destroy()
        chrome.send("Browser.close")
        chrome.proc.terminate()
    time.sleep(3)
    shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    main()
