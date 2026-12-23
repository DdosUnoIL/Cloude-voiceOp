import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from monitor_gui import fit_line, one_line

measure = lambda text, size: len(text) * size
assert fit_line("abc", 100, measure) == ("abc", 10)
assert fit_line("a" * 12, 100, measure) == ("a" * 12, 8)          # prima rimpicciolisce
short, size = fit_line("Titolo lunghissimo della chat  ·  cartella", 100, measure)
assert size == 7 and measure(short, size) <= 100 and "…" in short and short.startswith("Tit") and short.endswith("lla")
assert fit_line("abc", 1, measure)[0] == "…"
assert one_line("uno\ndue", 100, len) == "uno due"
assert one_line("abcdefghij", 5, len) == "abcd…"
print("OK")
