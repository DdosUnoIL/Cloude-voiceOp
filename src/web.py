"""Ponte verso l'estensione del browser: la frase detta va alla chat web, la risposta torna qui e viene letta.

Solo 127.0.0.1. Ogni richiesta deve avere l'intestazione X-Voice-Operator e l'Host locale: una pagina web non può
aggiungerla senza il permesso CORS, che non viene mai dato, quindi non legge le tue frasi e non fa parlare il programma.
"""
import json
import queue
import re
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import voice_common as vc

PORT = 8765
# per browser: titolo della finestra, e come si presenta l'estensione (User-Agent; Edge contiene anche «Chrome»)
BROWSERS = {"firefox": ("firefox", "Firefox/"), "msedge": ("microsoft\u200b? ?edge", "Edg/"), "chrome": ("google chrome", "Chrome/")}
# ponytail: riconosce la pagina dal titolo; ChatGPT a conversazione avviata non lo ha più, ma lì la scheda è già collegata
AI_TITLE = re.compile(r"Google Gemini|ChatGPT|[-–|] Claude\b")
SITES = {"gemini": "Gemini", "claude": "Claude", "chatgpt": "ChatGPT", "copilot": "Copilot", "perplexity": "Perplexity"}
_queues = {b: queue.Queue() for b in BROWSERS}
_linking = 0.0


def front():
    """Il browser che stai guardando, o None."""
    title = vc.foreground_title()
    return next((b for b, (name, _) in BROWSERS.items() if re.search(name, title, re.I)), None)


def _alive(browser):               # aggiornato a ogni richiesta dell'estensione (solo se una scheda è accesa)
    return vc.RUN / f"web.alive.{browser}"


def connected(browser=None):
    for b in [browser] if browser else BROWSERS:
        try:
            if time.time() - float(_alive(b).read_text().split()[0]) < 4.0:
                return True
        except (OSError, ValueError, IndexError):
            pass
    return False


def site(browser=None):
    """Nome del sito della scheda accesa nel browser (quello davanti, se non lo dici): «Gemini», «ChatGPT»… o il suo indirizzo."""
    try:
        host = _alive(browser or front()).read_text().split()[1]
    except (OSError, IndexError):
        return ""
    return next((name for key, name in SITES.items() if key in host), host.removeprefix("www."))


def wants():
    """La frase va al web: stai guardando un browser che ha una scheda accesa."""
    browser = front()
    return bool(browser) and connected(browser)


def needs_link():
    """Guardi la pagina di un'IA in un browser dove l'estensione non c'è o è spenta."""
    browser = front()
    return bool(browser) and not connected(browser) and bool(AI_TITLE.search(vc.foreground_title()))


def link():
    """La installa e la accende da solo (scripts/connect.ps1, nessuna IA). True se ha avviato ora il collegamento."""
    global _linking
    if time.time() - _linking < 40:
        return False
    _linking = time.time()
    for q in _queues.values():         # frasi di un tentativo fallito: non devono partire a sorpresa
        while not q.empty():
            q.get_nowait()
    subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                      str(vc.CODE.parent / "scripts" / "connect.ps1"), "-Here"], creationflags=0x08000000)
    return True


def send(text, browser=None):
    _queues[browser or front() or "firefox"].put(text)


def serve(port=PORT):
    """Avvia il server in sottofondo; ritorna il server."""
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _reply(self, code, body=None):
            data = json.dumps(body or {}, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _allowed(self):
            ok = (self.headers.get("X-Voice-Operator") == "1"
                  and self.headers.get("Host") == f"127.0.0.1:{self.server.server_address[1]}")
            if not ok:
                self._reply(403)
            return ok

        def do_GET(self):                       # /next: c'è una frase per la pagina?
            if not self._allowed():
                return
            agent = self.headers.get("User-Agent", "")
            browser = next((b for b, (_, mark) in BROWSERS.items() if mark in agent), "firefox")
            vc.RUN.mkdir(parents=True, exist_ok=True)
            _alive(browser).write_text(f"{time.time()} {self.headers.get('X-Voice-Site', '')[:100]}")
            try:
                text = _queues[browser].get_nowait()
            except queue.Empty:
                text = ""
            self._reply(200, {"text": text})

        def do_POST(self):                      # /say: la risposta letta dalla pagina
            try:                                # il corpo si legge anche se rifiuto: senza, Windows tronca la connessione
                body = self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 100_000))
            except ValueError:
                body = b""
            if not self._allowed():
                return
            try:
                text = str(json.loads(body.decode("utf-8"))["text"])[:6000]
            except (ValueError, KeyError, TypeError):
                return self._reply(400)
            vc.enqueue_speech(text, dedupe_s=0)
            self._reply(200)

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
