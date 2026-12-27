"""«Traduci»: straniero nella tua lingua; italiano nella lingua detta o in quella del menu; senza nessuna delle due, si chiede."""
import os
import pathlib
import sys
import tempfile

os.environ["VOICE_OPERATOR_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import follow  # noqa: E402

said, clip, menu = [], [""], {"language": "it", "translate_to": ""}
follow.vc.cfg = lambda: menu
follow.vc.tr = lambda: {k: k for k in ("r_select", "r_which_lang", "r_in_clipboard", "r_translated")}
follow.vc.enqueue_speech = lambda text, **k: said.append(text)
follow.vc.conv_append = lambda *a: None
follow.clipboard = lambda *a: clip[0]
follow.set_clipboard = lambda t: clip.__setitem__(0, t)
follow.router.language_of = lambda t: "en" if t.startswith("Hello") else "it"
follow.router.translate = lambda t, sample="", other="": (other, f"{other}:{t}") if other else "it:" + t
follow.go = lambda run, *args: run(*args)

assert follow.named_language("traduci in ebraico la frase negli appunti") == "he" and not follow.named_language("apri il blocco note")
clip[0] = "Hello there"
follow.command("traduci il testo negli appunti")
assert said[-1] == "it:Hello there", said
clip[0] = "Ciao a tutti"
follow.command("traduci il testo negli appunti")
assert said[-1] == "r_which_lang" and follow.answers("in ebraico") and not follow.answers("che ore sono"), said
follow.command("in ebraico")
assert said[-1] == "r_in_clipboard" and clip[0] == "he:Ciao a tutti" and not follow.pending, (said, clip)
menu["translate_to"], clip[0] = "en", "Ciao a tutti"
follow.command("traduci il testo negli appunti")
assert clip[0] == "en:Ciao a tutti", clip
follow.command("traduci in ebraico: domani arrivo tardi")
assert clip[0] == "he:domani arrivo tardi", clip
print("OK")
