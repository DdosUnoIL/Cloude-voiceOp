"""Comandi al computer: regole, freni sul modello, nessuna azione fuori elenco. Non apre né tocca nulla.
Uso: python tests/test_router.py"""
import os
import pathlib
import sys
import tempfile

os.environ["VOICE_OPERATOR_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import router  # noqa: E402
import voice_common as vc  # noqa: E402

done = []
router.launch = done.append
router.focus = lambda hwnd: done.append(("focus", hwnd))
router.scroll = lambda n: done.append(("scroll", n))
router.find_window = lambda name: 7 if name.lower() in ("firefox", "blocco note") else None
router.start_menu = lambda: [("firefox developer edition", "ff.lnk"), ("visual studio code", "code.lnk")]
router.start = lambda: None
real_route, router.route = router.route, lambda text: None

window = ["Senza nome - Blocco note", "Notepad"]
router.front = lambda: tuple(window)
router.typer.write = lambda s, delay=0: done.append(("type", s)) or True
router.typer.press = lambda *v: done.append(("key", v))
router.click = lambda name: done.append(("click", name)) or {"salva": "OK", "boh": "NOTFOUND"}.get(name.lower(), "REFUSED")
assert router.handle("apri firefox") is None and not done           # spento finché non lo accendi
assert router.handle("apri Gemini") and done == ["https://gemini.google.com"]
done.clear()
(vc.HOME / "config.json").write_text('{"router": true}', encoding="utf-8")
for said, what in (("Apri la calcolatrice.", "calc.exe"), ("apri bloc note.", "notepad.exe"), ("apri Firefox", "ff.lnk"), ("mi puoi aprire il programma Visual Studio Code?", "code.lnk"),
                   ("puoi avviare Visual Studio Code", "code.lnk"), ("vai su Gemini", "https://gemini.google.com"),
                   ("apri il sito analisixsecurity punto com", "https://analisixsecurity.com"), ("open youtube", "https://youtube.com")):
    done.clear()
    reply = router.handle(said)
    assert reply and done == [what], (said, reply, done)
done.clear()
assert router.handle("torna su Firefox") and done == [("focus", 7)]
done.clear()
assert router.handle("scorri in basso") == "" and router.handle("scorri su") == "" and done == [("scroll", -5), ("scroll", 5)]
done.clear()
for said in ("apri il file bridge.py", "formatta C:", "cancella tutti i file", "come apro la calcolatrice?",
             "apri una pull request con queste modifiche"):
    assert router.handle(said) is None, said                        # prosegue verso Claude / il browser
assert not done

# il modello può sbagliare: i freni valgono qualunque cosa risponda
for said, answer in (("non aprire la calcolatrice", ("open_app", "calcolatrice")), ("fammi un riassunto", ("open_app", "calcolatrice")),
                     ("formatta il disco", ("format_disk", "c")), ("come si apre paint", ("open_app", "paint"))):
    assert not router.trusted(said, *answer), said
assert router.trusted("mi serve la calcolatrice", "open_app", "calcolatrice")
assert router.trusted("apri il block notice in una pagina vuota", "new_page", "blocco note")     # nome trascritto male
assert not router.trusted("apri il blocco degli appunti di ieri", "new_page", "calcolatrice")
router.ask_model = lambda text: ("open_app", "calcolatrice")
assert router.handle("mi serve la calcolatrice") and done == ["calc.exe"]
assert not any(router.DANGER.search(n) for n, _ in router.start_menu()) and router.DANGER.search("Uninstall Foo")
# dettatura, tasti, click
for said, what in (("Detta ciao, come va?", ("type", "Ciao, come va? ")), ("scrivi domani arrivo.", ("type", "Domani arrivo. ")),
                   ("premi invio.", ("key", (0x0D,))), ("a capo", ("key", (0x10, 0x0D))), ("premi il pulsante Salva", ("click", "Salva"))):
    done.clear()
    assert router.handle(said) == "" and done == [what], (said, done)
t = vc.tr()
assert router.addressed("per Cloud, correggi i test") == ("claude", "correggi i test")
assert router.addressed("invia a Gemini uno screenshot e chiedigli che cos'è")[0] == "gemini"
assert router.addressed("per web che tempo fa") == ("web", "che tempo fa") and router.addressed("per favore apri paint") is None
assert router.handle("per Claude, apri la calcolatrice") is None and router.for_claude("per cloud apri la calcolatrice")
done.clear()
assert router.handle("per il computer apri la calcolatrice") and done == ["calc.exe"]
shots, real_execute = [], router.execute
router.execute = lambda *a: shots.append(a) or "ok"
router.handle("invia a Gemini uno screenshot dello schermo e chiedigli che cos'è")
assert shots == [("shot_ask", "gemini\nche cos'è")], shots
router.execute = real_execute
done.clear()
assert router.rules("voglio che fai uno screenshot dello schermo e lo passi a Gemini e gli chiedi che cosa sta avvenendo.") == ("shot_ask", "gemini\nche cosa sta avvenendo.")
assert router.rules("fai uno screenshot e passalo a ChatGPT") == ("shot_ask", "chatgpt\n")
assert router.rules("non passare lo screenshot a Gemini") is None and router.rules("come si fa uno screenshot") is None
assert router.ASKS[0].match("apri i gemini e chiedigli la ricetta").group(2) == "la ricetta"
saved, router.typer.PROJECTS = router.typer.PROJECTS, vc.HOME
assert router.for_claude("questo messaggio invialo a CloudCode") and router.for_claude("mettilo su GitHub")
assert not router.for_claude("dammi la ricetta per il risotto ai funghi")
router.typer.PROJECTS = saved
router.find_file = lambda name: pathlib.Path("C:/x/Fattura marzo.pdf") if "fattura" in name else None
done.clear()
assert router.handle("apri il file fattura") and done == [str(pathlib.Path("C:/x/Fattura marzo.pdf"))]
assert router.handle("apri il file bridge.py") is None
assert ".exe" not in router.SAFE_FILES and ".bat" not in router.SAFE_FILES
router.web.wants, router.web.needs_link = lambda: False, lambda: False
router.destination = lambda text: "web"
router.typer.PROJECTS = vc.HOME                                    # Claude Code c'è
assert real_route("che ore sono a Tokyo") is None             # riferimento Claude: resta a lui
base_cfg = router.vc.cfg
router.vc.cfg = lambda: {**base_cfg(), "reference": "gemini"}
assert real_route("che ore sono a Tokyo") == "web"
router.vc.cfg = base_cfg
assert router.SENSITIVE.search("cancella la cartella") and router.SENSITIVE.search("fai il push") and not router.SENSITIVE.search("che tempo fa")
assert router.HARD.search("spiegami la differenza") and router.HARD.search("programma uno script") and not router.HARD.search("ti piace il mare")
assert router.CLAUDE_NAMED.search("questo fallo fare a Cloud") and not router.CLAUDE_NAMED.search("apri paint")
vc.conv_append("claude", "Procedo?")
assert vc.asked_recently()
vc.conv_append("claude", "Fatto.")
assert not vc.asked_recently()
assert not real_route("correggi il file") and not real_route("parola " * 31)
router.destination = lambda text: "chat"
assert real_route("ti piace la pioggia") == "chat"
router.destination = lambda text: None                             # modello assente: tutto a Claude Code
assert not real_route("che ore sono a Tokyo")
real_answer_self = router.answer_self
router.route, router.answer_self = lambda text: "chat", lambda text: "Il sole."
done.clear()
assert router.handle("ti piace più la pioggia o il sole") == "Il sole." and not done
router.route = lambda text: None
router.look = lambda what, question: f"vedo {what}"
assert router.handle("guarda lo schermo e dimmi cosa c'è") == "vedo screen" and router.handle("descrivi l'ultima foto") == "vedo photo"
assert router.rules("guarda il file bridge.py") is None
router.web.connected, router.web.send = lambda b=None: b == "msedge", lambda *a: done.append(a)
done.clear()
assert router.send_web("che ore sono") == t["r_ask"] and done == [("che ore sono", "msedge")]
for said in ("apri Gemini, vai nella scheda e chiedi quanto costa", "chiedi a Gemini quanto costa"):
    assert router.rules(said) == ("ask", "gemini\nquanto costa"), (said, router.rules(said))
assert router.rules("chiedi a Claude di correggere il file") is None
asked = []
router.ask_page = lambda *a: asked.append(a)
done.clear()
assert router.handle("apri Gemini e chiedi che temperatura fa oggi a Roma.") and done == ["https://gemini.google.com"]
router.time.sleep(0.2)
assert asked == [("gemini", "che temperatura fa oggi a Roma.")], asked
done.clear()
assert router.handle("nuova pagina") == "" and done == [("key", (0x11, 0x4E))]
done.clear()
assert router.handle("apre una pagina vuota nel bloc note") == "" and done == [("focus", 7), ("key", (0x11, 0x4E))], done
done.clear()
assert router.handle("clicca su boh") == t["r_notfound"].format("boh")
done.clear()
for said in ("clicca Elimina", "clicca su consenti", "premi paga ora"):
    assert router.handle(said) == t["r_refused"] and not done, said   # nemmeno cercato
window[:] = ["bridge.py - x - Visual Studio Code", "Chrome_WidgetWin_1"]
assert router.handle("scrivi una funzione che ordina") is None and router.handle("premi invio") == t["r_refused"] and not done
assert router.dictation_target() is None                          # davanti c'è VS Code
window[:] = ["Senza nome - Blocco note", "Notepad"]
assert router.dictation_target() == "Blocco note"
window[:] = ["PowerShell", "CASCADIA_HOSTING_WINDOW_CLASS"]
assert router.handle("detta format c:") == t["r_refused"] and router.handle("premi invio") == t["r_refused"] and not done
assert "type" not in router.ACTIONS and not router.trusted("mi serve salva", "click", "salva")   # il modello non può
seen, base = [], router.vc.cfg()                                # in inglese il modello riceve istruzioni inglesi
router.request = lambda messages, *a, **k: seen.append(messages) or "ok"
router.vc.cfg = lambda: {**base, "language": "en", "wake_name": "Operator"}
real_answer_self("do you like rain?")
assert seen[-1][0]["content"].startswith("You are Operator") and "Reply in" in seen[-1][0]["content"]
strict = {**base, "explicit": True}                        # solo il destinatario detto
router.vc.cfg = lambda: strict
done.clear()
assert router.handle("che tempo fa a Roma") == router.vc.tr()["r_who"] and not done
assert router.handle("per Claude correggi il test") is None and router.handle("per muse fai un riassunto") is None
assert router.for_claude("per muse fai un riassunto")
router.vc.cfg = lambda: {**base, "claude_decides": True}
done.clear()
assert router.handle("apri gemini") is None and router.for_claude("che tempo fa") and not done
# senza chat in ascolto: VS Code, poi il terminale, poi il web; la frase non finisce mai sulla riga di comando
opened, web_sent = [], []
router.find_window = lambda name: 1
router.focus = lambda hwnd: None
router.typer.type_into_focus = lambda text: (True, "chat")
router.shutil.which = lambda name: "claude.cmd"
router.subprocess.Popen = lambda args, **k: opened.append(args) or minimized.append(k["startupinfo"].wShowWindow)
minimized = []
router.send_web = lambda text: web_sent.append(text) or "web"
assert router.no_chat("ciao") == "" and not opened
router.find_window = lambda name: None
router._cli = 0.0
assert router.no_chat("del c: & calc") == router.vc.tr()["r_cli"] and len(opened) == 1 and "calc" not in " ".join(opened[0])
assert router.no_chat("ancora") and len(opened) == 1                 # un terminale solo
assert minimized == [7]                                                        # minimizzata, senza rubare il fuoco
router.shutil.which = lambda name: None
assert router.no_chat("ciao") == "web" and web_sent == ["ciao"]
assert router.addressed("per l'operatore apri notepad") == ("operatore", "apri notepad")
import time
print("OK")

# il motore non è obbligato allo schema: valori non ammessi = nessuna risposta
import router as fresh, importlib
fresh = importlib.reload(fresh)
for said, want in (('{"to": "blu"}', None), ('ecco: {"to": "web"}', {"to": "web"}), ("web", None), (None, None)):
    fresh.request = lambda *a, **k: said
    assert fresh.chat("", [], "x", {"to": {"enum": ["web", "chat"]}}) == want, said
