"""Demo-Modus (v2.9.0): GITPULS_DEMO=1 zeigt die Szene «busy» des mitgelieferten Demodatensatzes (demo/demodaten.py), gerechnet gegen dessen
festen Zeitpunkt und dessen Zone, ohne Token, ohne Mount und ohne eine weitere Variable. app/web.py ruft einrichten() vor dem Import von
app.db: der Datensatz entsteht in einem frischen temporären Ordner, der Pfad aus GITPULS_DB wird weder gelesen noch geschrieben, und
ein gesetzter Token wird aus der Umgebung des Prozesses genommen."""
import atexit
import importlib.util
import os
import shutil
import tempfile
from pathlib import Path

DATENSATZ = Path(__file__).resolve().parent.parent / "demo" / "demodaten.py"


def einrichten():
    """True im Demo-Modus, nachdem Datensatz und Umgebung stehen; sonst False, ohne etwas anzufassen."""
    if os.environ.get("GITPULS_DEMO") != "1":
        return False
    spec = importlib.util.spec_from_file_location("demodaten", DATENSATZ)
    d = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(d)
    ziel = tempfile.mkdtemp(prefix="gitpuls-demo-")
    atexit.register(shutil.rmtree, ziel, True)
    d.schreiben(ziel, "busy")   # setzt GITPULS_DB und db.DB auf den temporären Ordner
    os.environ.update(GITPULS_JETZT=d.JETZT.isoformat(), TZ=d.ZONE.key, GITPULS_ADRESSEN=d.ADRESSE, GITPULS_TAKT_MIN="0")
    for k in ("GITHUB_TOKEN", "GITPULS_GITHUB_ENV"):
        os.environ.pop(k, None)
    return True
