"""tools/sperren.sh an einem erfundenen Bestand: je Form eine Gegenprobe, die rot wird, und eine erlaubte Nachbarform, die grün bleibt; dazu der
echte Bestand. python3 -m tests.test_sperren"""
import shutil
import subprocess
import tempfile
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
FUNKTION = 'def container_lage(c):\n    if c["status"] == "running":\n        return 1\n\n\n'


def lauf(dateien):
    with tempfile.TemporaryDirectory() as d:
        ordner = Path(d)
        (ordner / "tools").mkdir()
        (ordner / "app").mkdir()
        shutil.copy(WURZEL / "tools" / "sperren.sh", ordner / "tools")
        for name, text in dateien.items():
            (ordner / "app" / name).write_text(text)
        r = subprocess.run(["bash", str(ordner / "tools" / "sperren.sh")], capture_output=True, text=True, cwd="/")
        return r.returncode, r.stdout + r.stderr


ROT = {
    "gleich": {"web.py": FUNKTION + 'def x(c):\n    return c["status"] == "running"\n'},
    "ungleich": {"web.py": FUNKTION + "ok = c['status'] != 'running'\n"},
    "umgekehrt": {"web.py": FUNKTION + 'ok = "running" == s\n'},
    "Menge": {"web.py": FUNKTION + 'ab = [c for c in d if c["status"] not in ("ungemessen", "running")]\n'},
    "gleicher Name in anderer Datei": {"kennzahlen.py": FUNKTION},
    "write_text": {"web.py": FUNKTION + "ziel.write_text(text)\n"},
}
for name, dateien in ROT.items():
    code, aus = lauf(dateien)
    assert code == 1 and "app/" in aus, (name, code, aus)
GRUEN = {
    "Vergleich in der Funktion": {"web.py": FUNKTION},
    "running als Text": {"web.py": FUNKTION, "en.py": 'T = {"w": "running", "s": f\'{"running" if ab else "are running"}\'}\n'},
    "write_text in db.py": {"db.py": "hilf.write_text(text)\n"},
    "schreiben über db": {"web.py": FUNKTION + "db.schreiben(ziel, text)\n"},
}
for name, dateien in GRUEN.items():
    code, aus = lauf(dateien)
    assert code == 0, (name, code, aus)
code, aus = lauf({})
assert code not in (0, 1) and "keine Datei" in aus, ("null gelesene Dateien", code, aus)
r = subprocess.run(["bash", str(WURZEL / "tools" / "sperren.sh")], capture_output=True, text=True)
assert r.returncode == 0, r.stdout + r.stderr
print("ok: Sperren rot bei", ", ".join(ROT), "und bei leerem Bestand, grün bei", ", ".join(GRUEN))
