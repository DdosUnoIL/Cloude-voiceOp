"""Segui un canale: python tests/test_follow.py"""
import os
import pathlib
import sys
import tempfile

os.environ["VOICE_OPERATOR_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import follow  # noqa: E402

page = ('<div data-post="abc/7"><div class="tgme_widget_message_text js-message_text" dir="auto">שלום<br/>a &amp; b</div></div>'
        '<div data-post="abc/8"><a>foto</a></div>'
        '<div data-post="abc/9"><div class="x js-message_text">due</div></div>')
posts = follow.parse(page)
assert posts == [(7, "שלום a & b"), (9, "due")]
assert follow.news(posts, None) == [(9, "due")] and follow.news(posts, 7) == [(9, "due")] and follow.news(posts, 9) == []
follow.fetch = lambda name: posts if name in ("ynetalerts", "bububu") else []
wrote = []
follow.write = lambda name, message: wrote.append((name, message))
assert follow.command("ciao") is None and follow.command("segui le istruzioni del file") is None
assert "ynetalerts" in follow.command("Segui il canale inet su Telegram.") and follow.following() == ["ynetalerts"]
assert follow.command("segui canale sbagliato") and follow.vc.cfg()["follow_list"] == ["ynetalerts"]
assert follow.command("scrivi nel canale ynet: arrivo domani") == "" and follow.command("scrivi nel canale buongiorno a tutti") == ""
follow.time.sleep(0.2)
assert sorted(wrote) == [("ynetalerts", "arrivo domani"), ("ynetalerts", "buongiorno a tutti")]
follow.command("segui canale bububu")
assert follow.following() == ["ynetalerts", "bububu"]
assert follow.command("smetti di seguire il NetAlerts.") and follow.following() == ["bububu"]
follow.command("smetti di seguire zzzzzz")
assert follow.following() == ["bububu"]
assert follow.command("smetti di seguire") and follow.following() == []
follow.vc.set_option("follow", "ynetalerts")            # configurazione di prima: una stringa sola
assert follow.following() == ["ynetalerts"]
assert follow.last_video('<video class="x" src="https://cdn4.telesco.pe/file/a.mp4?token=1&amp;b=2">') == "https://cdn4.telesco.pe/file/a.mp4?token=1&b=2"
assert follow.last_video('<video src="https://cattivo.example/a.mp4">') is None
seen, links, clip = [], [], [""]
follow.video, follow.video_link, follow.clipboard = seen.append, links.append, lambda: clip[0]
follow.vc.set_option("follow", ["ynetalerts"])
assert follow.command("traduci il video") == ""
assert follow.command("traduci il video su YouTube") == follow.vc.tr()["r_copy_link"]
clip[0] = "guarda https://youtu.be/abc123"
follow.time.sleep(1.5)
assert seen == [["ynetalerts"]] and links == ["https://youtu.be/abc123"]
assert follow.command("https://youtu.be/zzz") is None          # non aspetto niente: il link va alla chat
clip[0] = ""
follow.command("traduci video su youtube")
assert follow.command("https://youtu.be/zzz") == ""
follow.time.sleep(0.2)
assert links[-1] == "https://youtu.be/zzz"
assert list(follow.chunks(["a" * 5, "b" * 5, "c"], 8)) == ["aaaaa bbbbb", "c"]
heard = []
follow.live_video = lambda: heard.append(1)
followed, follow.following = follow.following, lambda: []
assert follow.command("ascolta il video.") == follow.vc.tr()["r_listen"]
assert follow.command("prova ad ascoltare il video e tradurlo in tempo reale.") == follow.vc.tr()["r_listen"]
follow.time.sleep(0.2)
assert heard == [1, 1]
follow.following = followed
assert follow.louder(b"\x64\x00" * 4) == (3000).to_bytes(2, "little") * 4      # alzato al massimo di 30 volte
from types import SimpleNamespace as Seg
parts = [Seg(start=1.0, text="a" * 70 + "."), Seg(start=5.0, text="b"), Seg(start=6.0, text="c")]
assert list(follow.timed(parts)) == [(1.0, "a" * 70 + "."), (5.0, "b c")]
synced = []
follow.synced_link, follow.clipboard = synced.append, lambda: "https://youtu.be/q"
follow.shutil.which = lambda name: "ffplay"
assert follow.command("traduzzi in tempo reale") == ""
follow.time.sleep(0.2)
assert synced == ["https://youtu.be/q"]
import tempfile, pathlib
movie = pathlib.Path(tempfile.mkdtemp(), "prova video.mp4")
movie.write_bytes(b"x")
follow.clipboard = lambda: f'"{movie}"'
assert follow.command("traduci in tempo reale") == ""
assert follow.command(f'"{movie}"') == ""
follow.time.sleep(0.2)
assert synced[-2:] == [str(movie), str(movie)] and follow.download(str(movie), ".", "") == movie
inside = follow.during_video(lambda: len(follow.playing))
assert inside() == 1 and follow.playing == []
board, keys, spoken = ["prima"], [], []
follow.leave_own_window = lambda: None
follow.clipboard = lambda limit=2000: board[0]
follow.set_clipboard = lambda t: board.__setitem__(0, t)
def press(*vks):
    keys.append(vks)
    if vks == (0x11, 0x2D):
        board[0] = "ciao"
follow.typer.press = press
follow.vc.enqueue_speech = lambda t, **k: spoken.append(t)
follow.vc.conv_append = lambda *a: None
follow.router.language_of = lambda text: "it"
follow.router.translate = lambda text, other="": ("he", "שלום")
follow.translate_selection()
assert (0x11, 0x56) in keys and board[0] == "prima" and spoken[-1] == follow.vc.tr()["r_translated"]
follow.router.language_of = lambda text: "en"
follow.router.translate = lambda text, other="": "salve"
keys.clear()
follow.translate_selection()
assert (0x11, 0x56) not in keys and spoken[-1] == "salve"
assert follow.command("invia.") == follow.vc.tr()["r_sent"] and keys[-1] == (0x0D,)
assert follow.SELECTION.match("traducilo e leggimelo.") and follow.SELECTION.match("traduci il testo.") and not follow.SELECTION.match("traduci il video")
follow.mark("a", 7)
follow.mark("b", 9)
assert follow.seen() == {"a": 7, "b": 9} and follow.news(posts, follow.seen()["a"]) == [(9, "due")]
assert follow.router.foreign_script("היה ברור 1.9 ok") and not follow.router.foreign_script("Domani arrivo. אני")
assert follow.COPIED.match("Ok ho fatto la copia di una scritta in ebraico da Whatsapp, traducila e leggimela. È negli appunti.")
assert follow.COPIED.match("Ok, negli appunti c'è una frase in ebrego, vorrei che tu la... Per me... Chiaramente senza passare da cloud.")
assert not follow.COPIED.match("traduci il video, ho copiato il link") and not follow.COPIED.match("ho copiato il file")
R = follow.router
for said in ("non passarlo a Claude, traduci", "NON PASSARLO A CLOUDE comunque", "ascolta il video senza passare da cloud", "senza Claude dimmi che ore sono"):
    assert R.NO_CLAUDE.search(said), said
assert not R.NO_CLAUDE.search("passalo a Claude") and not R.NO_CLAUDE.search("non capisco questo errore di Claude")
import importlib, router as fresh
fresh = importlib.reload(fresh)
fresh.shutil.which = lambda n: "claude"
called = []
fresh.subprocess.run = lambda *a, **k: called.append(1)
fresh.translate_here = lambda text, code=None: None
fresh.LOCAL_ONLY.set(True)
assert fresh.translate("shalom") is None and fresh.translate("ciao", other="he") is None and fresh.translate("ciao", sample="x") is None and not called
seen = []
follow.go(lambda: seen.append(fresh.LOCAL_ONLY.get() if follow.router is fresh else True))
follow.time.sleep(0.2)
assert seen == [True]
fresh.ready = lambda **k: False                  # modello assente: se si nomina Claude, non esce
assert fresh.understand("lascia stare cloud e dimmi l'ora")[0] and not fresh.understand("dimmi l'ora")[0]
assert fresh.understand("NON PASSARLO A CLOUDE, traduci")[:2] == (True, "traduci")
fresh.ready = lambda **k: True
fresh.chat = lambda *a, **k: {"claude": "none", "do": "translate_selection", "request": "x"}
assert fresh.solo_tolto("apri la calcolatrice", "ehm apri apri la calcolatrice grazie a tutti")
assert not fresh.solo_tolto("chiudi la finestra", "non chiudere la finestra") and not fresh.solo_tolto("chiudi la finestra", "non chiudi la finestra")
assert not fresh.solo_tolto("apri blocco note", "apri il block notice")          # parole nuove: si tiene l'originale
assert not fresh.solo_tolto("dimmi la ricetta della pizza", "chiedi a Gemini: dimmi la ricetta della pizza")
assert fresh.understand("metti in italiano quello evidenziato")[2] == "traduci"
assert fresh.understand("non passarlo a claude, grazie")[0]      # il modello non può annullare la frase esplicita
print("OK")
