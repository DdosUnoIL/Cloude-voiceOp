"""Il server per l'estensione: rifiuta le pagine web, consegna la frase una volta sola, legge la risposta.
Uso: python tests/test_web.py"""
import json
import os
import pathlib
import sys
import tempfile
import urllib.error
import urllib.request

os.environ["VOICE_OPERATOR_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import voice_common as vc  # noqa: E402
import web  # noqa: E402

said = []
vc.enqueue_speech = lambda text, **k: said.append(text)
server = web.serve(0)
base = f"http://127.0.0.1:{server.server_address[1]}"


def call(path, headers, data=None):
    try:
        with urllib.request.urlopen(urllib.request.Request(base + path, data=data, headers=headers), timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, None


FF, EDGE, CHROME = ("Gecko/20100101 Firefox/150.0", "Chrome/150.0 Safari/537.36 Edg/150.0", "Chrome/150.0 Safari/537.36")
mine = {"X-Voice-Operator": "1", "User-Agent": FF}


def look(title):
    vc.foreground_title = lambda: title


look("ChatGPT — Mozilla Firefox")
web.send("ciao mondo")
assert call("/next", {})[0] == 403                                   # una pagina web non ha l'intestazione
assert call("/next", {**mine, "Host": "cattivo.example"})[0] == 403   # DNS rebinding
assert call("/say", {}, b'{"text":"x"}')[0] == 403 and said == []
assert not web.connected()
assert call("/next", {**mine, "User-Agent": CHROME}) == (200, {"text": ""})    # Chrome non ruba la frase di Firefox
assert call("/next", mine) == (200, {"text": "ciao mondo"})
assert call("/next", mine) == (200, {"text": ""})
assert web.connected("firefox") and web.connected("chrome") and not web.connected("msedge") and web.site() == ""
call("/next", {**mine, "X-Voice-Site": "gemini.google.com"})
assert web.wants() and web.site() == "Gemini"
call("/next", {**mine, "X-Voice-Site": "www.example.org"})
assert web.site() == "example.org"
look("x - voice - Visual Studio Code")
assert not web.wants()                                               # guardi VS Code: resta a Claude Code
look("Gemini - Personale - Microsoft\u200b Edge")
assert web.front() == "msedge" and not web.wants()
call("/next", {**mine, "User-Agent": EDGE})
assert web.wants()
assert call("/say", mine, json.dumps({"text": "la risposta"}).encode()) == (200, {})
assert call("/say", mine, b"rotto")[0] == 400
assert said == ["la risposta"]

for f in vc.RUN.glob("web.alive.*"):                                 # estensioni spente
    f.unlink()
for title, expected in (("Google Gemini — Mozilla Firefox", True), ("Ricetta - Claude - Google Chrome", True),
                        ("Google Gemini - Microsoft\u200b Edge", True),
                        ("Cloude-voiceOp · GitHub — Mozilla Firefox", False), ("ChatGPT - Visual Studio Code", False)):
    look(title)
    assert web.needs_link() == expected, title
ran = []
web.subprocess.Popen = lambda cmd, **k: ran.append(cmd)
look("ChatGPT - Google Chrome")
web.send("vecchia")
assert web.link() and not web.link() and len(ran) == 1 and web._queues["chrome"].empty()     # un solo tentativo per volta
assert pathlib.Path(ran[0][-2]).exists()                                                     # lo script c'è davvero
server.shutdown()
print("OK")
