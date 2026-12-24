"""Record the README demo (docs/demo.mp4 + docs/demo.gif): a real recording of real windows.

Each sentence goes to the program's own router, which really switches windows, types and clicks; the local model really
answers and looks; Claude Code really fixes a bug in a throwaway project; Gemini and ChatGPT really answer in a Chrome
with an empty profile. Voices are synthesized with Kokoro. Only the demo windows are captured (PrintWindow), never the
desktop. Do not touch keyboard or mouse while it runs.

Needs: Voice Operator venv, ffmpeg, VS Code, Chrome, Claude Code.
    uv run --python "%LOCALAPPDATA%\\VoiceOperator\\.venv\\Scripts\\python.exe" --with pillow --with websocket-client python docs/make_demo.py
"""
import base64
import ctypes
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import urllib.request
import wave
from ctypes import wintypes

import numpy as np
import websocket
from PIL import Image, ImageDraw, ImageFont

ctypes.windll.shcore.SetProcessDpiAwareness(1)
DOCS = pathlib.Path(__file__).resolve().parent
REAL = pathlib.Path(os.environ["LOCALAPPDATA"]) / "VoiceOperator"
TMP = pathlib.Path(tempfile.mkdtemp(prefix="voiceop-demo-"))
os.environ["VOICE_OPERATOR_HOME"] = str(TMP)
(TMP / "run").mkdir()
(TMP / "config.json").write_text(json.dumps({"language": "en", "welcome_message": "", "router": True, "wake_name": "Operator"}), encoding="utf-8")
sys.path.insert(0, str(DOCS.parent / "src"))

import monitor_gui as gui      # noqa: E402
import router                  # noqa: E402
import voice_common as vc      # noqa: E402
from kokoro_onnx import Kokoro  # noqa: E402

router.LLM = REAL / "llm"
router.VL, router.MMPROJ = router.LLM / router.VL.name, router.LLM / router.MMPROJ.name
router.PORT = 8767             # the running program keeps its own model on 8766

SR, FPS, W, H = 24000, 12, 1280, 720
USER, VOICE = "am_michael", "af_heart"
u32 = ctypes.windll.user32

# ---- the Voice Operator window (real, on a throwaway data folder) ----
vc.list_voices = lambda: [{"label": "Heart — Kokoro (more natural)", "engine": "kokoro", "voice": VOICE}]
vc.get_choice = lambda: {"engine": "kokoro", "voice": VOICE}
vc.active_session = lambda: "demo"
vc.sessions_load = lambda: {"demo": {"transcript": "", "cwd": "demo-project"}}
vc.session_title = lambda path: "Fix login test"
vc.watcher_alive = lambda sid: True
TARGET = {"site": "", "program": None}
gui.router.dictation_target = lambda: TARGET["program"]
gui.web.wants = lambda: bool(TARGET["site"])
gui.web.site = lambda: TARGET["site"]
gui.bridge_pid = lambda: os.getpid()
gui.ctl = lambda *a: None


# ---- capture ----
def grab(hwnd):
    """The window's own pixels (PrintWindow), so nothing else on the screen can end up in the video."""
    g = ctypes.windll.gdi32
    for f in (u32.GetWindowDC, g.CreateCompatibleDC, g.CreateCompatibleBitmap, g.SelectObject):
        f.restype = ctypes.c_void_p
    h_ = ctypes.c_void_p(hwnd)
    r = wintypes.RECT()
    u32.GetWindowRect(h_, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    wdc = ctypes.c_void_p(u32.GetWindowDC(h_))
    mdc = ctypes.c_void_p(g.CreateCompatibleDC(wdc))
    bmp = ctypes.c_void_p(g.CreateCompatibleBitmap(wdc, w, h))
    g.SelectObject(mdc, bmp)
    u32.PrintWindow(h_, mdc, 2)
    head = (ctypes.c_uint32 * 10)(40, w, ctypes.c_uint32(-h).value, 1 | 32 << 16, 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(w * h * 4)
    g.GetDIBits(mdc, bmp, 0, h, buf, head, 0)
    g.DeleteObject(bmp)
    g.DeleteDC(mdc)
    u32.ReleaseDC(h_, wdc)
    return Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1).crop((8, 0, w - 8, h - 8))


def title(h):
    t = ctypes.create_unicode_buffer(300)
    u32.GetWindowTextW(h, t, 300)
    return t.value


def windows(part):
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(h, _):
        if u32.IsWindowVisible(h) and part in title(h):
            found.append(h)
        return True

    u32.EnumWindows(each, 0)
    return found


def front(hwnd):
    """The demo window really is in front: no key ever goes anywhere else."""
    for _ in range(10):
        if u32.GetForegroundWindow() == hwnd:
            return
        router.focus(hwnd)
        time.sleep(0.4)
    raise SystemExit("the demo window is not in front: stopped, nothing typed")


# ---- demo windows ----
PROJECT = TMP / "demo-project"
FILES = {
    "notes.txt": "",
    "src/__init__.py": "",
    "src/auth.py": '''import time

TOKENS = {"ada": ("s3cret", time.time() + 3600)}


def login(user, token):
    """True if the token is the user's and has not expired."""
    saved, expires = TOKENS.get(user, (None, 0))
    return token == saved and expires < time.time()
''',
    "tests/test_login.py": '''from src.auth import login


def test_login_with_valid_token():
    assert login("ada", "s3cret")
''',
}
for name, body in FILES.items():
    (PROJECT / name).parent.mkdir(parents=True, exist_ok=True)
    (PROJECT / name).write_text(body, encoding="utf-8")
(TMP / "vsc" / "User").mkdir(parents=True)
(TMP / "vsc" / "User" / "settings.json").write_text(json.dumps({
    "security.workspace.trust.enabled": False, "workbench.startupEditor": "none", "window.zoomLevel": 0.6,
    "workbench.secondarySideBar.defaultVisibility": "hidden", "chat.disableAIFeatures": True,
    "editor.fontSize": 17, "telemetry.telemetryLevel": "off", "update.mode": "none", "workbench.tips.enabled": False,
    "editor.minimap.enabled": False,
    "extensions.ignoreRecommendations": True, "editor.accessibilitySupport": "off", "files.autoSave": "afterDelay", "window.commandCenter": False}), encoding="utf-8")


def code(*files):
    subprocess.run(["cmd", "/c", "code", "--user-data-dir", str(TMP / "vsc"), "--extensions-dir", str(TMP / "vsc-ext"),
                    "--locale", "en", "--force-renderer-accessibility", *[str(f) for f in files]], timeout=90, check=True)


class Chrome:
    BOX = 'document.querySelectorAll("textarea,[contenteditable=true],[role=textbox]")'

    def __init__(self):
        self.proc = subprocess.Popen(["C:/Program Files/Google/Chrome/Application/chrome.exe", "--remote-debugging-port=9334",
                                      "--remote-allow-origins=*", f"--user-data-dir={TMP / 'chrome'}", "--no-first-run",
                                      "--no-default-browser-check", "--disable-sync", "--lang=en-US", "--disable-backgrounding-occluded-windows",
                                      "--disable-renderer-backgrounding", "--disable-background-timer-throttling", "--window-size=1100,760", "about:blank"])
        for _ in range(60):
            time.sleep(0.5)
            try:
                tabs = json.load(urllib.request.urlopen("http://127.0.0.1:9334/json"))
                page = next(t for t in tabs if t["type"] == "page")
                break
            except (OSError, StopIteration):
                pass
        self.ws = websocket.create_connection(page["webSocketDebuggerUrl"], timeout=30)
        self.n = 0

    def send(self, method, **params):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        while True:
            d = json.loads(self.ws.recv())
            if d.get("id") == self.n:
                return d.get("result", {})

    def run(self, expression):
        return self.send("Runtime.evaluate", expression=expression, returnByValue=True).get("result", {}).get("value")

    def open(self, url):
        self.send("Page.navigate", url=url)

    def reject_cookies(self):
        self.run(r'[...document.querySelectorAll("button")].find(b=>/^(reject all|rifiuta tutto|decline|reject non-essential)$/i.test(b.innerText.trim()))?.click()')

    def type(self, text):
        if not self.run(f"(()=>{{const b=[...{self.BOX}].find(e=>e.getClientRects().length);if(!b)return false;b.focus();return true}})()"):
            raise SystemExit("no text box on the page")
        self.send("Input.insertText", text=text)

    def enter(self):
        time.sleep(0.5)
        if self.run("""(()=>{const b=document.querySelector('button[data-testid=send-button],button[aria-label^="Send"]');if(!b||b.disabled)return false;b.click();return true})()"""):
            return
        for kind in ("keyDown", "keyUp"):
            self.send("Input.dispatchKeyEvent", type=kind, key="Enter", code="Enter", windowsVirtualKeyCode=13,
                      **({"text": "\r"} if kind == "keyDown" else {}))


def spoken(text, limit=170):
    """The first sentences of a real answer: enough to hear that it is read."""
    text = " ".join(re.sub(r"[*#`_>|•\U0001F000-\U0001FAFF\u2600-\u27BF]", "", text).split())
    out = ""
    for sentence in re.split(r"(?<=[.!?:])\s+", text):
        if out and len(out) + len(sentence) > limit:
            break
        out = f"{out} {sentence}".strip()
    return out if len(out) <= limit + 60 else out[:limit].rsplit(" ", 1)[0]      # never half a word


# ---- recording ----
class Recorder:
    def __init__(self, root, tts):
        self.root, self.tts = root, tts
        self.hwnd = None               # demo window shown in the big area
        self.caption = self.line = ""
        self.live = {"state": "listening"}
        self.audio = []                # (start seconds, samples)
        self.frames, self.start = 0, None
        u32.GetAncestor.restype = ctypes.c_void_p
        self.panel = u32.GetAncestor(ctypes.c_void_p(root.winfo_id()), 2)
        self.ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                                    "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "24", "-pix_fmt", "yuv420p",
                                    str(TMP / "silent.mp4")], stdin=subprocess.PIPE)

    def state(self):
        d = {"ts": time.time(), "window_until": 0, "level": 0.0, "in_speech": False, **self.live}
        tmp = vc.LIVE.with_suffix(".tmp")
        tmp.write_text(json.dumps(d), encoding="utf-8")
        try:
            os.replace(tmp, vc.LIVE)
        except OSError:
            pass

    def compose(self):
        img = Image.new("RGB", (W, H), "#05060a")
        d = ImageDraw.Draw(img)

        def font(n, bold=False):
            return ImageFont.truetype(f"C:/Windows/Fonts/{'segoeuib' if bold else 'segoeui'}.ttf", n)

        if self.hwnd:
            shot = grab(self.hwnd)
            k = min(940 / shot.width, 618 / shot.height)
            shot = shot.resize((round(shot.width * k), round(shot.height * k)), Image.LANCZOS)
            img.paste(shot, (16 + (940 - shot.width) // 2, 12 + (618 - shot.height) // 2))
        panel = grab(self.panel)
        panel = panel.resize((300, round(panel.height * 300 / panel.width)), Image.LANCZOS)
        img.paste(panel, (968, 12 + (618 - panel.height) // 2))
        for y, text, f, colour in ((640, self.line, font(19), "#dfe4f5"), (672, self.caption, font(23, True), "#c58bff")):
            cut = text
            while cut and d.textlength(cut, font=f) > W - 80:
                text = text[:-4]
                cut = text.rstrip() + "…"
            d.text(((W - d.textlength(cut, font=f)) / 2, y), cut, font=f, fill=colour)
        note = "Real recording of demo windows (empty profiles) · synthetic voices"
        d.text((W - 16 - d.textlength(note, font=font(11)), 704), note, font=font(11), fill="#4d5569")
        return img

    def now(self):
        return time.time() - self.start

    def tick(self):
        """One picture of what is on screen now, repeated to keep pace with the clock."""
        self.start = self.start or time.time()
        self.state()
        self.root.update()
        picture = self.compose().tobytes()
        while self.frames <= self.now() * FPS:
            self.ff.stdin.write(picture)
            self.frames += 1
        time.sleep(0.01)

    def wait(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            self.tick()

    def work(self, fn, *args):
        """Runs a real action while the recording goes on."""
        box = {}

        def job():
            try:
                box["out"] = fn(*args)
            except BaseException as e:  # noqa: BLE001
                box["error"] = e
        t = threading.Thread(target=job)
        t.start()
        self.live = {"state": "transcribing", "valid": True}
        while t.is_alive():
            self.tick()
        self.live = {"state": "listening"}
        if "error" in box:
            raise SystemExit(f"action failed: {box['error']!r}")
        return box.get("out")

    def log(self, kind, text):
        with open(vc.CONV, "a", encoding="utf-8") as f:
            f.write(json.dumps({"kind": kind, "text": text, "ts": time.time()}) + "\n")

    def say(self, text, who="user", **waiting):
        audio, sr = self.tts.create(text, voice=USER if who == "user" else VOICE, speed=1.0, lang="en-us")
        audio = np.asarray(audio, np.float32)
        assert sr == SR
        self.line = ("You: " if who == "user" else "Operator: ") + text
        env = [round(float(min(1, np.sqrt(np.mean(audio[i:i + SR // 20] ** 2)) * 6)), 3) for i in range(0, len(audio), SR // 20)]
        if who != "user":
            self.log("claude", text)
        self.tick()
        begin, t0 = self.now(), time.time()
        self.audio.append((begin, audio))
        while self.now() - begin < len(audio) / SR:
            if who == "user":
                i = min(len(env) - 1, int((self.now() - begin) * 20))
                self.live = {"state": "listening", "in_speech": True, "valid": True, "checked": True, "level": env[i], **waiting}
            else:
                self.live = {"state": "speaking", "out_env": env, "out_t0": t0, "out_dt": 0.05, "barge_in": True, "output": "Headphones"}
            self.tick()
        self.live = {"state": "listening", **waiting}
        if who == "user" and not waiting:
            self.log("user", text)
        self.wait(0.5)

    def save(self):
        self.ff.stdin.close()
        assert self.ff.wait() == 0
        track = np.zeros(int(self.frames / FPS * SR) + SR, np.float32)
        for begin, audio in self.audio:
            i = int(begin * SR)
            track[i:i + len(audio)] += audio[:len(track) - i]
        with wave.open(str(TMP / "sound.wav"), "wb") as w:
            w.setparams((1, 2, SR, 0, "NONE", ""))
            w.writeframes((np.clip(track, -1, 1) * 32767).astype(np.int16).tobytes())
        mp4, gif = DOCS / "demo.mp4", DOCS / "demo.gif"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(TMP / "silent.mp4"), "-i", str(TMP / "sound.wav"),
                        "-c:v", "copy", "-c:a", "aac", "-shortest", "-movflags", "+faststart", str(mp4)], check=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp4), "-vf",
                        "fps=4,scale=800:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=128[p];[b][p]paletteuse=dither=bayer",
                        str(gif)], check=True)
        print(f"{self.frames / FPS:.0f} s -> {mp4.stat().st_size // 1024} KB, gif {gif.stat().st_size // 1024} KB")


def real_answer(r, chrome, js):
    """Keeps recording until the page's answer is there and has stopped growing."""
    last = ""
    for _ in range(45):
        r.wait(2)
        now = chrome.run(js) or ""
        if len(now) > 60 and now == last:
            return now
        last = now
    shot = pathlib.Path(tempfile.gettempdir(), "voiceop-demo-page.png")
    shot.write_bytes(base64.b64decode(chrome.send("Page.captureScreenshot")["data"]))
    raise SystemExit(f"no answer on the page: see {shot}")


def claude_fix(request):
    """Claude Code really works on the throwaway project; no user settings, plugins or hooks."""
    done = subprocess.run(["cmd", "/c", "claude", "-p", request + " Fix it. Answer in English, one or two short plain sentences.",
                           "--setting-sources", "project", "--strict-mcp-config", "--allowedTools", "Read", "Edit"],
                          cwd=PROJECT, capture_output=True, text=True, encoding="utf-8", timeout=180)
    if done.returncode or "expires > time.time()" not in (PROJECT / "src" / "auth.py").read_text(encoding="utf-8"):
        raise RuntimeError(f"claude: {done.stdout[-300:]} {done.stderr[-300:]}")
    return done.stdout.strip()


def main():
    tts = Kokoro(str(REAL / "models" / "kokoro-v1.0.onnx"), str(REAL / "models" / "voices-v1.0.bin"))
    router.start()
    for _ in range(120):               # the local model loads and warms up
        if router.request([{"role": "user", "content": "hi"}], 3, timeout=30):
            break
        time.sleep(1)
    else:
        raise SystemExit("local model not answering")

    code(PROJECT, PROJECT / "notes.txt")
    time.sleep(10)
    vs = windows("demo-project - Visual Studio Code")
    assert vs, "VS Code window not found"
    vs = vs[0]
    u32.MoveWindow(wintypes.HWND(vs), 40, 30, 1100, 760, True)
    chrome = Chrome()
    time.sleep(3)
    web = next(h for h in windows("Google Chrome") if title(h).startswith("about:blank"))
    u32.MoveWindow(wintypes.HWND(web), 60, 40, 1100, 760, True)

    root = tk.Tk()
    gui.App(root)
    root.geometry("+1400+40")
    for _ in range(20):
        root.update()
        time.sleep(0.05)
    r = Recorder(root, tts)
    try:
        # ---- the computer, by voice ----
        r.hwnd, TARGET["program"] = vs, "Visual Studio Code"
        r.caption = "Talk to your PC: speech, voices and a small model run locally"
        r.wait(2.5)
        r.caption = "Say who it is for, then what to do"
        r.say("Operator, for the computer, switch to demo-project.")
        r.work(router.handle, "for the computer, switch to demo-project")
        r.wait(1)
        r.caption = "Dictate into any program"
        r.say("Operator, type: see you tomorrow at nine.")
        front(vs)
        r.work(router.handle, "type see you tomorrow at nine.")
        r.wait(2)
        r.caption = "Click buttons by name. Delete, pay and permissions stay on the keyboard"
        r.say("Operator, click Search.")
        front(vs)
        out = r.work(router.handle, "click Search")
        assert not out, out
        r.wait(2.5)
        r.caption = "Small talk is answered by the local model: no tokens spent"
        r.say("Operator, do you prefer rain or sunshine?")
        answer = r.work(router.answer_self, "do you prefer rain or sunshine?")
        r.say(answer, "operator")
        r.caption = "The local model can look at pictures. The image never leaves your computer"
        r.say("Operator, look at the screen.")
        picture = TMP / "window.png"
        grab(vs).save(picture)                        # only the demo window, not the desktop
        router.last_photo = lambda: str(picture)
        answer = r.work(router.look, "photo", "What program is this and what is open in it?")
        r.say(spoken(answer, 220), "operator")

        # ---- Claude Code ----
        r.caption = "Work goes to Claude Code, which really fixes the project"
        code(PROJECT / "tests" / "test_login.py", PROJECT / "src" / "auth.py")
        front(vs)
        router.click("Explorer")
        r.wait(2)
        request = "the login test is failing, can you find out why?"
        r.say("Operator, " + request)
        answer = r.work(claude_fix, request)
        r.work(code, PROJECT / "src" / "auth.py")    # show the line Claude Code changed
        r.wait(2)
        r.say(spoken(answer, 320), "operator")
        r.wait(1.5)

        # ---- web AI ----
        r.caption = "Web chats: ask Gemini, hear the real answer"
        r.say("For Gemini, give me a short mushroom risotto recipe, text only.")
        chrome.open("https://gemini.google.com")
        r.wait(2.5)
        r.hwnd, TARGET["program"], TARGET["site"] = web, None, "Gemini"
        r.wait(4)
        chrome.reject_cookies()
        r.wait(2)
        chrome.type("Give me a short mushroom risotto recipe, text only.")
        r.wait(1)
        chrome.enter()
        answer = real_answer(r, chrome, '[...document.querySelectorAll("message-content")].map(e=>e.innerText).join(" ")')
        r.say(spoken(answer), "operator")

        TARGET["site"] = "ChatGPT"
        r.caption = "Thinking ON: take your time, nothing is sent until you press Send"
        chrome.open("https://chatgpt.com")
        r.wait(6)
        chrome.reject_cookies()
        r.wait(1.5)
        first, second = "give me a quick dinner idea.", "Something with tomatoes. Text only, no images."
        vc.HOLD.write_text("1")
        r.say("Operator, " + first, held=1, heard=first)
        r.wait(1.5)
        r.say(second, held=2, heard=f"{first} {second}")
        r.wait(1.5)
        vc.HOLD.unlink(missing_ok=True)
        r.live = {"state": "listening"}
        r.log("user", f"{first} {second}")
        chrome.type(f"{first} {second}")
        r.wait(1)
        chrome.enter()
        answer = real_answer(r, chrome, '((document.querySelector("main")||document.body).innerText.split("no images.").slice(1).join(" ")).split("Ask ChatGPT")[0]')
        r.say(spoken(answer), "operator")

        r.line = "One-file setup · your own wake name · 10 languages"
        r.caption = "github.com/DdosUnoIL/Cloude-voiceOp"
        r.wait(4)
        r.save()
    finally:
        vc.HOLD.unlink(missing_ok=True)
        root.destroy()
        chrome.send("Browser.close")
        chrome.proc.terminate()
        u32.PostMessageW(wintypes.HWND(vs), 0x0010, 0, 0)        # close the demo windows
    time.sleep(3)
    shutil.rmtree(TMP, ignore_errors=True)                      # only the folder created by this run


if __name__ == "__main__":
    main()
