"""Una canzone si avvia, non ci si ferma ad aprire YouTube; una richiesta doppia non si fa a metà."""
import os
import pathlib
import sys
import tempfile

os.environ["VOICE_OPERATOR_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import router  # noqa: E402

assert router.PLAY.search("apri YouTube e avvia la canzone Nero Gotico.").group(1) == "Nero Gotico"
assert router.PLAY.search("metti la canzone Azzurro").group(1) == "Azzurro"
assert not router.PLAY.search("avvia il blocco note")
assert router.MORE.search("apri il browser e cerca il meteo") and not router.MORE.search("apri il blocco note")
print("OK")
