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
os.environ["TZ"] = "Europe/Zurich"   # die Zone setzt der Test selbst (Audit S28): grün unter jeder TZ der Shell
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

# token.json und fassung.json (Sammler), gelesen vom Webprozess für die Warnung vor dem Ablauf und den Hinweis in der Fusszeile
def nachbau(pfad, params=None, leer_bei_409=False):
    if pfad == "rate_limit":
        return {"resources": {"core": {}}}, {"github-authentication-token-expiration": "2026-12-20 00:00:00 UTC"}
    return [{"name": "v2.9.0"}, {"name": "v2.10.1"}], {}
github.holen = sammler.github.holen = nachbau
for name, messen, datei, feld, wert in (("token_messen", sammler.token_messen, sammler.TOKEN, "ablauf", "2026-12-20 00:00:00 UTC"),
                                        ("fassung_messen", sammler.fassung_messen, sammler.FASSUNG, "neueste", "2.10.1")):
    messen()
    stand = json.loads(datei.read_text())
    assert stand[feld] == wert and datei.parent == ORDNER, (name, stand)
    with abbruch():
        messen()   # die Messung am Rand fängt den Fehler selbst und reisst den Lauf nicht mit
    unversehrt(datei, stand, name)
assert web.token_lesen()[1] is None and web.token_ablauf() is not None, web.token_lesen()

# lauf.json aus dem Webprozess: der Abschluss eines Knopf-Laufs, dessen Unterprozess kein Ende schrieb
sammler.merken(start="2026-12-02T11:00:00Z", phase="holt Commits")
stand = json.loads(web.LAUF.read_text())
echt_run, web.subprocess.run = web.subprocess.run, lambda *a, **k: (_ for _ in ()).throw(RuntimeError("nachgestellt"))
try:
    web.lauf_seit[0] = web.iso_utc()
    with abbruch():
        try:
            web.lauf()
            raise AssertionError("der nachgestellte Abbruch muss durchschlagen")
        except OSError:
            pass
    unversehrt(web.LAUF, stand, "web.lauf")
    assert web.lauf_seit[0] is None, "der Laufzustand wird in jedem Fall zurückgesetzt"
    web.lauf_seit[0] = web.iso_utc()
    web.lauf()   # ohne Abbruch schreibt der Webprozess das Ende mit dem Grund
    ende = json.loads(web.LAUF.read_text())
    assert ende["exit"] == -1 and "nicht startbar" in ende["fehler"] and ende["fertig"], ende
finally:
    web.subprocess.run = echt_run
print("ok: token.json, fassung.json und lauf.json aus dem Webprozess atomar über dieselbe Hilfsfunktion")
