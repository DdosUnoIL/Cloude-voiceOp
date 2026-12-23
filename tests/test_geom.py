import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from monitor_gui import default_geometry

for sw, sh in ((2560, 1440), (1920, 1080), (1366, 768), (1280, 720), (1024, 600)):
    size, x, y = default_geometry(sw, sh).split("+")
    w, h = map(int, size.split("x"))
    assert int(x) >= 0 and int(x) + w <= sw and int(y) + h <= sh - 40, (sw, sh, w, h, x, y)
assert default_geometry(1920, 1080) == "397x312+1493+40"
assert default_geometry(1920, 1080, (1001, 807)) == "1001x807+889+40"
print("OK")
