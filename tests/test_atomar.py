"""Dateien neben der Datenbank, die ein anderer Prozess liest (lauf.json, token.json, fassung.json), werden atomar geschrieben
(02.12.2026): bricht das Schreiben mittendrin ab, liest ein gleichzeitiger Leser weiter den letzten gültigen Stand und nie eine leere oder
halbe Datei. Der Abbruch ist nachgestellt: write_text schreibt die erste Hälfte und scheitert dann. python3 -m tests.test_atomar"""
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

os.environ["GITPULS_DB"] = os.path.join(tempfile.mkdtemp(), "atomar.db")
os.environ.setdefault("GITPULS_ADRESSEN", "dev@fernwerk-studio.example")
from app import db, github, sammler, web  # noqa: E402

ORDNER = db.DB.parent
GESCHRIEBEN = []


@contextmanager
def abbruch():
    """Jedes write_text schreibt die halbe Datei und scheitert, wie ein Prozess, der mitten im Schreiben endet."""
    echt = Path.write_text

    def halb(self, text, *a, **k):
        GESCHRIEBEN.append(self)
        with open(self, "w") as f:
            f.write(text[:len(text) // 2])
        raise OSError("nachgestellt: Schreiben abgebrochen")
    Path.write_text = halb
    try:
        yield
    finally:
        Path.write_text = echt


def unversehrt(datei, stand, wer):
    """Der Leser sieht den letzten gültigen Stand; die Hilfsdatei lag im Ordner des Ziels und ist wieder weg."""
    assert json.loads(datei.read_text()) == stand, (wer, datei.read_text())
    assert GESCHRIEBEN and all(p.parent == datei.parent and p != datei for p in GESCHRIEBEN), (wer, "Hilfsdatei im Ordner des Ziels, nie das Ziel selbst", GESCHRIEBEN)
    assert sorted(p.name for p in ORDNER.iterdir() if p.name.endswith(".tmp")) == [], (wer, "keine Hilfsdatei bleibt liegen", list(ORDNER.iterdir()))
    GESCHRIEBEN.clear()


# lauf.json, geschrieben von sammler.merken bei jedem Phasenwechsel, gelesen vom Webprozess für GET /lauf/status
sammler._lauf.clear()
sammler.merken(start="2026-12-02T10:00:00Z", phase="holt Commits")
stand = json.loads(sammler.LAUF.read_text())
assert stand == {"start": "2026-12-02T10:00:00Z", "phase": "holt Commits"} and sammler.LAUF.parent == ORDNER
with abbruch():
    try:
        sammler.merken(phase="prüft CI und Sicherheit", lang="x" * 4000)
        raise AssertionError("der nachgestellte Abbruch muss durchschlagen")
    except OSError:
        pass
unversehrt(sammler.LAUF, stand, "merken")
s = web.lauf_status()
assert s["start"] == stand["start"] and "unlesbar" not in (s["fehler"] or ""), s
sammler.merken(phase="fertig")   # ohne Abbruch steht der neue Stand da
assert json.loads(sammler.LAUF.read_text())["phase"] == "fertig"
print("ok: lauf.json aus merken atomar, ein Abbruch mitten im Schreiben lässt den letzten gültigen Stand stehen")
