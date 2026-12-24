"""Controllo delle lingue, senza audio, rete o pacchetti. Uso: python tests/test_lang.py"""
import os
import pathlib
import sys
import tempfile

os.environ["VOICE_OPERATOR_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
sys.stdout.reconfigure(encoding="utf-8")

import voice_common as vc  # noqa: E402
import hook_pretool  # noqa: E402
import lang  # noqa: E402

vc.download_voices = lambda code: None          # niente rete nel test
assert vc.cfg()["wake_words"] == ["operatore"]                     # predefinito italiano
for name, said in (("Operatore", "Operatore, apri il file"), ("Jarvis", "jarvis apri il file")):
    vc.set_wake_name(name)
    assert lang.strip_wake(said, "it", vc.cfg()["wake_words"]) == ("apri il file", True), name
    assert not lang.strip_wake("Claude apri il file", "it", vc.cfg()["wake_words"])[1]
for code, t in lang.LANGS.items():                               # il nome predefinito di ogni lingua si riconosce
    (vc.HOME / "config.json").write_text(f'{{"language": "{code}"}}', encoding="utf-8")
    name, words = vc.cfg()["wake_name"], vc.cfg()["wake_words"]
    said = lang.renamed(t["selftest"][0], name)
    rest, woke = lang.strip_wake(said, code, words)
    assert woke and rest and name not in rest, (code, said, rest)
(vc.HOME / "config.json").unlink()
vc.set_wake_name("Claude")
assert lang.strip_wake("Clod apri il file", "it", vc.cfg()["wake_words"])[1]      # varianti di Whisper
(vc.HOME / "config.json").unlink()
en = lang.LANGS["en"]
assert set(lang.LANGS) == set("it en es fr de pt ru zh ar he".split())
for code, t in lang.LANGS.items():
    assert set(t) == set(en), (code, set(t) ^ set(en))
    assert set(t["cfg"]) == set(en["cfg"]), code
    for k, v in en.items():
        if isinstance(v, str) and k != "monitor_msg":
            assert t[k].count("{}") == v.count("{}"), (code, k)
    assert t["cfg"]["voice_model"] in [p.split("/")[-1] + ".onnx" for p in t["voices"]], code
    for phrase in t["selftest"][:1]:            # la prima frase di prova inizia con la parola di attivazione
        rest, woke = lang.strip_wake(phrase, code, t["cfg"]["wake_words"])
        assert woke and rest and len(rest) < len(phrase), (code, phrase, rest)
    for p in t["cfg"]["phantoms"]:
        assert lang.norm(p, code), (code, p)
    t["monitor_msg"].format(cmd="x", name=t["name"])

assert lang.strip_wake("Claude帮我看看这个文件", "zh", ["claude"]) == ("帮我看看这个文件", True)
assert lang.strip_wake("Claudette, ciao", "it", ["claude"])[1] is False
assert lang.norm("مَرْحَبًا", "ar") == ["مرحبا"]

assert vc.cfg()["language"] == "it" and "grazie" in vc.cfg()["phantoms"]
(vc.HOME / "config.json").write_text('{"mic": "usb", "wake_words": ["claude", "operatore"]}', encoding="utf-8")
vc.set_language("en")
c = vc.cfg()
assert c["language"] == "en" and c["mic"] == "usb" and "operatore" not in c["wake_words"] and c["voice_model"].startswith("en_")
assert hook_pretool.phrase("Read", {"file_path": "a_b.py"}) == "Reading file a b dot py."
# le preferenze di ogni lingua restano; una voce spenta ("" o []) vale per tutte
(vc.HOME / "config.json").write_text('{"welcome_message": "Ciao a te", "ack_phrases": []}', encoding="utf-8")
vc.set_language("en")
assert vc.cfg()["welcome_message"] != "Ciao a te" and vc.cfg()["ack_phrases"] == []
vc.set_language("it")
assert vc.cfg()["welcome_message"] == "Ciao a te" and vc.cfg()["ack_phrases"] == [], vc.cfg()
vc.set_language("he")
assert hook_pretool.phrase("Grep", {}) == lang.LANGS["he"]["n_grep"]
try:
    vc.set_language("xx")
    raise AssertionError("lingua sconosciuta accettata")
except SystemExit:
    pass
assert vc.speed_from_slider(0) == 1.0 and vc.speed_from_slider(-100) > 1.5 and vc.speed_from_slider(100) < 0.7
for pos in (-100, -40, 0, 40, 100):
    assert abs(vc.slider_from_speed(vc.speed_from_slider(pos)) - pos) <= 1, pos
vc.set_speed(-50)
assert vc.cfg()["voice_speed"] > 1.2 and vc.cfg()["language"] == "he"
vc.ensure_dirs()
vc.enqueue_speech("risposta", dedupe_s=0)
for n in range(5):
    vc.enqueue_speech(f"prova {n}", dedupe_s=0, preview=True)
queued = sorted(p.read_text(encoding="utf-8") for p in vc.SPEAK_DIR.glob("*.txt"))
assert queued == ["prova 4", "risposta"], queued
assert lang.segments("Ciao. Ho cambiato il file bridge.py alla riga 1.5, poi ho riavviato. Fine.") == [
    "Ciao. Ho cambiato il file bridge.py alla riga 1.5,", "poi ho riavviato. Fine."]
assert lang.segments("好的。" * 3, least=4) == ["好的。 好的。", "好的。"] and lang.segments("ok") == ["ok"]
print("OK")

# la mia voce rientrata dalle casse, con il nome inventato da Whisper, non mi ferma
w = ["operatore"]
assert lang.own_echo("Operatore sito di Muse.", "apro il sito di muse e controllo la pagina", w)
assert lang.own_echo("Operatore, plugin.", "errori plugin", w)
assert not lang.own_echo("Operatore.", "apro il sito", w) and not lang.own_echo("Operatore, ferma tutto", "apro il sito", w)
