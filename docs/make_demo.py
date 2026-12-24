"""Render the README demo (docs/demo.mp4 + docs/demo.gif).

The window on the right is the real monitor_gui, driven with a scripted state; the chat on the left is drawn,
and both voices are synthesized with Kokoro. Nothing private is read: the window runs on a throwaway data folder.

Needs: the Voice Operator venv, Pillow, and ffmpeg on PATH.
    uv run --python "%LOCALAPPDATA%\\VoiceOperator\\.venv\\Scripts\\python.exe" --with pillow python docs/make_demo.py
"""
import ctypes
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import tkinter as tk
import wave
from ctypes import wintypes

import numpy as np
from PIL import Image, ImageDraw, ImageFont

DOCS = pathlib.Path(__file__).resolve().parent
MODELS = pathlib.Path(os.environ["LOCALAPPDATA"]) / "VoiceOperator" / "models"
TMP = pathlib.Path(tempfile.mkdtemp(prefix="voiceop-demo-"))
os.environ["VOICE_OPERATOR_HOME"] = str(TMP)
(TMP / "run").mkdir()
(TMP / "config.json").write_text(json.dumps({"language": "en", "welcome_message": "", "router": True}), encoding="utf-8")
sys.path.insert(0, str(DOCS.parent / "src"))

import monitor_gui as gui      # noqa: E402
import voice_common as vc      # noqa: E402
from kokoro_onnx import Kokoro  # noqa: E402

SR, FPS, W, H = 24000, 15, 1280, 720
USER, CLAUDE = "am_michael", "af_heart"
SPOKEN = ("user", "hold")

# (who, spoken text, text shown in the chat, caption); "scene" changes the left panel: (title, address or None, web site)
SCRIPT = [
    ("scene", ("Install — one file", None, ""), None, "New: one-file setup"),
    ("work", 3.2, "> VoiceOperator-Setup.cmd\n● Downloading the latest release\n● Python 3.11, packages, Whisper, voices, local model\n● Voice Operator is ready",
     "Double click: it installs everything, Python included"),
    ("scene", ("The local model decides", None, ""), None, "New: a small model on your PC sorts what you say"),
    ("user", "Operator, do you prefer rain or sunshine?", None, "Small talk stays on your PC"),
    ("work", 1.6, "● Local model: light question, I answer it", "No tokens spent"),
    ("claude", "Sunshine. But a rainy evening is nice too.", None, "No tokens spent"),
    ("scene", ("Dictation into any program", None, "", "Visual Studio Code"), None, "New: computer commands"),
    ("shot", "vscode-notes"),
    ("user", "Operator, open notes.", None, "Open programs, sites, documents, windows"),
    ("work", 1.6, "● Opened", "Done on the PC, no AI needed for clear commands"),
    ("user", "Operator, type: see you tomorrow at nine.", None, "Dictate into any program"),
    ("work", 2.0, "● Typed where the cursor is", "The window shows where your words go"),
    ("user", "Operator, click File.", None, "Click buttons by name"),
    ("work", 1.8, "● Clicked “File”\n● Delete, pay and permissions stay on the keyboard", "Risky actions are never done by voice"),
    ("scene", ("Pictures — on your PC", None, ""), None, "New: it can look at pictures"),
    ("user", "Operator, look at the screen.", None, "The image never leaves your computer"),
    ("claude", "A code editor is open, with a terminal below running the tests.", None, "Described by the local model"),
    ("scene", ("Claude Code — chat", None, ""), None, "Work goes to Claude Code"),
    ("shot", "vscode-code"),
    ("user", "Operator, the login test is failing. Can you find out why?", None, "Project questions go to your chat"),
    ("work", 2.2, "● Reading tests/test_login.py\n● Reading src/auth.py", "Claude Code works as usual"),
    ("claude", "Found it. The token expiry check was wrong. I fixed it, and all twelve tests pass.", None, "…and answers out loud"),
    ("scene", ("Gemini — in your browser", "gemini.google.com", "Gemini"), None, "Web chats: Firefox, Chrome and Edge"),
    ("shot", "gemini-empty"),
    ("user", "Operator, open Gemini and ask for a mushroom risotto recipe.", None, "Open the page and ask in one sentence"),
    ("work", 1.6, "● Opening Gemini, typing the question", "No Claude Code needed"),
    ("shot", "gemini-answer"),
    ("claude", "Toast the rice, add stock a little at a time, and stir in the mushrooms.", None, "The answer is read aloud"),
    ("scene", ("ChatGPT — take your time", "chatgpt.com", "ChatGPT"), None, "Thinking and Send"),
    ("shot", "chatgpt-answer"),
    ("hold", "Operator, give me an idea for dinner.", None, "Thinking ON: pauses send nothing"),
    ("hold", "Something with tomatoes, and quick.", None, "Press Send when you are done"),
    ("send", 1.4, None, "Press Send when you are done"),
    ("claude", "Try a quick tomato and garlic pasta. Twenty minutes.", None, "Every answer on these pages is read aloud. Say your wake name to stop it"),
    ("scene", ("Yours", None, ""), None, "Version 1.7.1"),
    ("work", 3.4, "● Your own wake name, 10 languages\n● Italiano, English, Español, Français, Deutsch\n● Português, Русский, Chinese, Arabic, Hebrew\n● Speech, voices and the small model run on your PC",
     "github.com/DdosUnoIL/Cloude-voiceOp"),
]

vc.list_voices = lambda: [{"label": "Heart — Kokoro (more natural)", "engine": "kokoro", "voice": CLAUDE}]
vc.get_choice = lambda: {"engine": "kokoro", "voice": CLAUDE}
vc.active_session = lambda: "demo"
vc.sessions_load = lambda: {"demo": {"transcript": "", "cwd": "my-project"}}
vc.session_title = lambda path: "Fix login test"
vc.watcher_alive = lambda sid: True
SCENE = {"title": "Claude Code — chat", "url": None, "site": "", "target": None, "shot": None}
gui.router.dictation_target = lambda: SCENE["target"]
gui.web.wants = lambda: bool(SCENE["site"])
gui.web.site = lambda: SCENE["site"]
gui.bridge_pid = lambda: os.getpid()
gui.ctl = lambda *a: None


def font(size, bold=False, mono=False):
    name = "consola.ttf" if mono else ("segoeuib.ttf" if bold else "segoeui.ttf")
    return ImageFont.truetype(f"C:/Windows/Fonts/{name}", size)


def envelope(audio, t):
    i = int(t * SR)
    chunk = audio[i:i + SR // 20]
    return float(min(1.0, np.sqrt(np.mean(chunk ** 2)) * 6)) if len(chunk) else 0.0


def grab(root):
    """The window's own pixels (PrintWindow), so nothing else on the screen can end up in the video."""
    u, g = ctypes.windll.user32, ctypes.windll.gdi32
    for f in (u.GetAncestor, u.GetWindowDC, g.CreateCompatibleDC, g.CreateCompatibleBitmap, g.SelectObject):
        f.restype = ctypes.c_void_p
    hwnd = ctypes.c_void_p(u.GetAncestor(ctypes.c_void_p(root.winfo_id()), 2))
    r = wintypes.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    wdc = ctypes.c_void_p(u.GetWindowDC(hwnd))
    mdc = ctypes.c_void_p(g.CreateCompatibleDC(wdc))
    bmp = ctypes.c_void_p(g.CreateCompatibleBitmap(wdc, w, h))
    g.SelectObject(mdc, bmp)
    u.PrintWindow(hwnd, mdc, 2)
    head = (ctypes.c_uint32 * 10)(40, w, ctypes.c_uint32(-h).value, 1 | 32 << 16, 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(w * h * 4)
    g.GetDIBits(mdc, bmp, 0, h, buf, head, 0)
    g.DeleteObject(bmp)
    g.DeleteDC(mdc)
    u.ReleaseDC(hwnd, wdc)
    img = Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1)
    return img.crop((8, 0, w - 8, h - 8))          # invisible resize borders


def wrap(d, text, f, width):
    out = []
    for para in text.split("\n"):
        line = ""
        for word in para.split():
            if line and d.textlength(f"{line} {word}", font=f) > width:
                out.append(line)
                line = word
            else:
                line = f"{line} {word}".strip()
        out.append(line)
    return out


def compose(window, chat, caption):
    img = Image.new("RGB", (W, H), "#05060a")
    d = ImageDraw.Draw(img)
    d.text((40, 22), "Voice Operator", font=font(30, bold=True), fill="#eef1fb")
    right = 844 if SCENE["shot"] else 624              # con una schermata vera il pannello si allarga e la finestra si stringe
    d.rounded_rectangle((40, 84, right, 640), 12, fill="#14151b", outline="#2a2d3a")
    d.text((60, 98), SCENE["title"], font=font(15, bold=True), fill="#8791b0")
    y = 136
    if SCENE["url"]:
        d.rounded_rectangle((60, 126, right - 20, 156), 15, fill="#0b0c11", outline="#2a2d3a")
        d.text((76, 132), SCENE["url"], font=font(14), fill="#8791b0")
        y = 174
    shown = chat
    if SCENE["shot"]:                                   # schermata vera sopra, le ultime due righe della conversazione sotto
        picture = Image.open(DOCS / "shots" / f"{SCENE['shot']}.jpg")
        k = min((right - 80) / picture.width, (580 - y) / picture.height)
        picture = picture.resize((int(picture.width * k), int(picture.height * k)), Image.LANCZOS)
        img.paste(picture, (40 + (right - 40 - picture.width) // 2, y))
        y += picture.height + 10
        shown = chat[-1:]
    for who, text in shown:
        f = font(16 if not SCENE["shot"] else 14, mono=who == "work")
        lines = wrap(d, text, f, right - 124)
        hh = len(lines) * 24 + 16
        if who != "work":
            d.rounded_rectangle((60, y, right - 20, y + hh), 8, fill={"user": "#12341f", "claude": "#241a3f"}[who])
        colour = {"user": "#baf5d0", "claude": "#dcc8ff", "work": "#8791b0"}[who]
        for i, line in enumerate(lines):
            d.text((74, y + 8 + i * 24), line, font=f, fill=colour)
        y += hh + 12
    width = W - right - 40
    window = window.resize((width, round(window.height * width / window.width)), Image.LANCZOS)
    img.paste(window, (right + 24, 84 + (556 - window.height) // 2))
    f = font(24, bold=True)
    d.text(((W - d.textlength(caption, font=f)) / 2, 654), caption, font=f, fill="#c58bff")
    note = "Scripted demo: real app window and real screens from clean profiles, synthetic voices"
    d.text((W - 40 - d.textlength(note, font=font(12)), 696), note, font=font(12), fill="#5b6378")
    return img


def main():
    tts = Kokoro(str(MODELS / "kokoro-v1.0.onnx"), str(MODELS / "voices-v1.0.bin"))
    steps = []
    for who, *what in SCRIPT:
        if who != "shot":
            what, shown, caption = what
        if who == "shot":
            steps.append((who, np.zeros(int(0.4 * SR), np.float32), what[0], steps[-1][3]))
            continue
        if who in ("work", "send", "scene"):
            audio = np.zeros(int((1.4 if who == "scene" else what) * SR), np.float32)
            shown = what if who == "scene" else shown
        else:
            audio, sr = tts.create(what, voice=USER if who in SPOKEN else CLAUDE, speed=1.0, lang="en-us")
            assert sr == SR
            shown = what
        steps.append((who, np.asarray(audio, np.float32), shown, caption))

    ctypes.windll.shcore.SetProcessDpiAwareness(0)
    root = tk.Tk()
    gui.App(root)

    def state(**kw):
        d = {"ts": time.time(), "window_until": 0, "level": 0.0, "in_speech": False, **kw}
        tmp = vc.LIVE.with_suffix(".tmp")
        tmp.write_text(json.dumps(d), encoding="utf-8")
        try:
            os.replace(tmp, vc.LIVE)
        except OSError:
            pass                    # the window is reading it: keep the previous frame's state

    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(TMP / "silent.mp4")],
                          stdin=subprocess.PIPE)
    chat, track, frames = [], [], 0
    for _ in range(20):             # let the window paint its first "Listening" state
        state(state="listening")
        root.update()
        time.sleep(0.05)
    clock = time.time()

    def frame(caption):
        nonlocal frames, clock
        frames += 1
        clock += 1 / FPS            # real-time pacing: the window animates on its own timer
        while time.time() < clock:
            root.update()
            time.sleep(0.005)
        root.update()
        ff.stdin.write(compose(grab(root), chat, caption).tobytes())

    held = []

    def say(kind, text):
        chat.append((kind, text))
        with open(vc.CONV, "a", encoding="utf-8") as f:
            f.write(json.dumps({"kind": kind, "text": text, "ts": time.time()}) + "\n")

    for who, audio, shown, caption in steps:
        audio = np.concatenate([audio, np.zeros(int(0.6 * SR), np.float32)])
        n = int(np.ceil(len(audio) / SR * FPS))
        audio = np.pad(audio, (0, n * SR // FPS - len(audio)))
        track.append(audio)
        speech = len(audio) / SR - 0.6
        if who == "shot":
            SCENE["shot"] = shown
        elif who == "scene":
            SCENE["target"] = SCENE["shot"] = None
            SCENE.update(zip(("title", "url", "site", "target"), shown))
            chat.clear()
        elif who == "claude":
            say(who, shown)
            env = [round(envelope(audio, i * 0.05), 3) for i in range(int(len(audio) / SR * 20))]
            t0 = time.time()
        elif who == "work":
            chat.append((who, shown))
        elif who == "hold":
            vc.HOLD.write_text("1")
        elif who == "send":
            vc.HOLD.unlink(missing_ok=True)
            chat.clear()
            say("user", " ".join(held))
        for i in range(n):
            t = i / FPS
            waiting = {"held": len(held), "heard": " ".join(held)} if who == "hold" and held else {}
            if who in SPOKEN and t < speech:
                state(state="listening", in_speech=True, valid=True, checked=True, level=envelope(audio, t), **waiting)
            elif who == "claude" and t < speech:
                state(state="speaking", out_env=env, out_t0=t0, out_dt=0.05, barge_in=True, output="Headphones")
            elif who == "work":
                state(state="transcribing" if t < 0.6 else "listening", valid=True)
            else:
                state(state="listening", **waiting)
            if who in SPOKEN and abs(t - speech) < 0.5 / FPS:      # end of sentence
                if who == "user":
                    say(who, shown)
                else:
                    held.append(shown.removeprefix("Operator, "))
                    chat[:] = [("user", " ".join(held) + " …")]
            frame(caption)
    ff.stdin.close()
    assert ff.wait() == 0
    root.destroy()

    pcm = (np.clip(np.concatenate(track), -1, 1) * 32767).astype(np.int16)
    with wave.open(str(TMP / "sound.wav"), "wb") as w:
        w.setparams((1, 2, SR, 0, "NONE", ""))
        w.writeframes(pcm.tobytes())
    mp4, gif = DOCS / "demo.mp4", DOCS / "demo.gif"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(TMP / "silent.mp4"), "-i", str(TMP / "sound.wav"),
                    "-c:v", "copy", "-c:a", "aac", "-shortest", "-movflags", "+faststart", str(mp4)], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp4), "-vf",
                    "fps=6,scale=800:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=128[p];[b][p]paletteuse=dither=bayer",
                    str(gif)], check=True)
    print(f"{frames} frames, {frames / FPS:.0f} s -> {mp4} ({mp4.stat().st_size // 1024} KB), {gif.name} ({gif.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
