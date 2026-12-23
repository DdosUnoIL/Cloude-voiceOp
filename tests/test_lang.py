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
print("OK")
