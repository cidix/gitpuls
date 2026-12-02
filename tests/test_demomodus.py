"""Demo-Modus (v2.9.0): mit GITPULS_DEMO=1 und keiner weiteren Variable zeigt der Dienst die Szene «busy» des mitgelieferten Demodatensatzes,
gerechnet gegen dessen festen Zeitpunkt und dessen Zone; /gesund antwortet 200. Der Pfad aus GITPULS_DB wird weder gelesen noch
geschrieben, GitHub wird nie gefragt, es gibt keinen Takt und keinen Knopf, POST /lauf lehnt ab, und die Fusszeile nennt die Demodaten.
Der Dienst läuft als Unterprozess wie im Bild (python -m app.web). python3 -m tests.test_demomodus"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
os.environ["TZ"] = "Europe/Zurich"   # dieses Modul lädt app.* nur in Unterprozessen, und die bekommen BASIS ohne TZ: die Zone setzt der Demo-Modus selbst
sys.path.insert(0, str(REPO / "demo"))
import demodaten  # noqa: E402

BASIS = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "TMPDIR", "LANG")}   # keine GITPULS_-Variable, kein TZ, kein Token

# (1) Im Prozess: der Datensatz, die feste Uhr und die Zone gelten, der Pfad aus GITPULS_DB bleibt unberührt, kein Aufruf nach aussen.
fremd = Path(tempfile.mkdtemp())
(fremd / "gitpuls.db").write_text("nicht anfassen")
probe = """
import json, os, urllib.request
def kein_netz(*a, **k):
    raise AssertionError("Anfrage nach aussen im Demo-Modus")
urllib.request.urlopen = kein_netz
from app import db, web
fehler = []
h = web.seite(fehler=fehler)
print(json.dumps({"html": h, "db": str(db.DB), "jetzt": db.jetzt().isoformat(), "zone": web.zonenname(), "lauf": web.lauf_starten(),
                  "takt": web.TAKT_MIN, "token": [k for k in os.environ if k in ("GITHUB_TOKEN", "GITPULS_GITHUB_ENV")], "fehler": fehler,
                  "dateien": sorted(os.listdir(db.DB.parent))}))
"""
for umgebung in ({}, {"GITPULS_DB": str(fremd / "gitpuls.db"), "GITHUB_TOKEN": "ghp_nachgestellt", "GITPULS_TAKT_MIN": "1", "TZ": "Pacific/Auckland",
                      "GITPULS_ADRESSEN": "jemand@example.org", "GITPULS_JETZT": "2020-01-01T00:00:00+00:00"}):
    r = subprocess.run([sys.executable, "-c", probe], cwd=REPO, env=BASIS | {"GITPULS_DEMO": "1"} | umgebung, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-800:]
    d = json.loads(r.stdout.strip().splitlines()[-1])
    h = d["html"]
    assert d["fehler"] == [] and "blockfehler" not in h, d["fehler"]
    assert d["jetzt"] == demodaten.JETZT.astimezone(demodaten.ZONE).astimezone().isoformat() or d["jetzt"] == "2026-10-15T20:40:00+00:00", d["jetzt"]
    assert d["zone"] == demodaten.ZONE.key == "Europe/Zurich", d["zone"]
    assert Path(d["db"]).parent != fremd and Path(d["db"]).parent.name.startswith("gitpuls-demo-"), d["db"]
    assert not Path(d["db"]).parent.exists(), "der temporäre Ordner fällt mit dem Prozess weg"
    assert d["lauf"][0] == 403 and d["takt"] == 0 and d["token"] == [], (d["lauf"], d["takt"], d["token"])
    assert not {"lauf.json", "token.json", "fassung.json"} & set(d["dateien"]), d["dateien"]
    # Szene busy, gegen Donnerstag 22:40 gerechnet: 20 Commits heute, die erfundenen Repos, je ein Befund jeder Art.
    for wort in ('big mid">20</span><span class="lbl">Commits today', "atlas-web", "client-portal", "fernwerk-studio-01", "5 min ago",
                 "<span>Demo data, all names invented</span>", "1 service behind main"):
        assert wort in h, wort
    assert all(f">{name}<" in h for name, *_ in demodaten.REPOS), "alle 14 Repos des Datensatzes"
    assert 'id="lauf"' not in h and "btn lauf" not in h and '"takt_s"' not in h, "kein Knopf Aktualisieren, kein Neuladen"
    assert "No collection run yet" not in h and "jemand@example.org" not in h
assert (fremd / "gitpuls.db").read_text() == "nicht anfassen" and os.listdir(fremd) == ["gitpuls.db"], "GITPULS_DB weder gelesen noch geschrieben"
r = subprocess.run([sys.executable, "-c", "from app import web; print(web.seite(sprache='de'))"], cwd=REPO, env=BASIS | {"GITPULS_DEMO": "1"},
                   capture_output=True, text=True, check=True)
assert "<span>Demodaten, alle Namen erfunden</span>" in r.stdout and "Demo data" not in r.stdout

# Ohne GITPULS_DEMO=1 ändert sich nichts: kein Hinweis, der Knopf steht, GITPULS_DB gilt.
ohne = Path(tempfile.mkdtemp())
r = subprocess.run([sys.executable, "-c", "from app import db, web; db.verbinden(schreibend=True).close(); print(web.DEMO, db.DB); print(web.seite())"], cwd=REPO,
                   env=BASIS | {"GITPULS_DB": str(ohne / "gitpuls.db"), "GITPULS_ADRESSEN": demodaten.ADRESSE, "GITPULS_DEMO": "0"}, capture_output=True, text=True, check=True)
assert r.stdout.startswith(f"False {ohne / 'gitpuls.db'}") and 'id="lauf"' in r.stdout and "Demo data" not in r.stdout and '"takt_s": 300' in r.stdout

# (2) Der Dienst selbst, wie ihn das Bild startet; Port und Bindadresse nur, damit der Test neben anderen Diensten läuft.
with socket.socket() as s_:
    s_.bind(("127.0.0.1", 0))
    port = s_.getsockname()[1]
dienst = subprocess.Popen([sys.executable, "-m", "app.web"], cwd=REPO, env=BASIS | {"GITPULS_DEMO": "1", "GITPULS_PORT": str(port), "GITPULS_BIND": "127.0.0.1"},
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
try:
    def hole(pfad, **k):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}{pfad}", **k), timeout=10) as a:
                return a.status, a.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()
    for _ in range(100):
        try:
            status, text = hole("/gesund")
            break
        except OSError:
            assert dienst.poll() is None, dienst.stdout.read()[-800:]
            time.sleep(.1)
    else:
        raise AssertionError("der Dienst antwortet nicht")
    assert (status, text) == (200, "ok"), (status, text)
    status, seite = hole("/")
    assert status == 200 and "atlas-web" in seite and "Demo data, all names invented" in seite and 'id="lauf"' not in seite
    status, text = hole("/lauf", method="POST", data=b"", headers={"Sec-Fetch-Site": "same-origin"})
    assert status == 403 and "Demo" in json.loads(text)["fehler"], (status, text)
    assert hole("/lauf/status")[0] == 200 and json.loads(hole("/lauf/status")[1])["zustand"] == "bereit"
finally:
    dienst.terminate()
    dienst.wait(10)

# (3) Der Datensatz kommt über eine namentliche COPY-Zeile ins Bild, gelesen mit demselben Parser wie deploy/ausrollprobe.sh.
quellen = subprocess.run(["awk", "-f", str(REPO / "tools" / "copy-quellen.awk"), str(REPO / "Dockerfile")], capture_output=True, text=True, check=True).stdout.split()
assert quellen == ["requirements.txt", "app/", "demo/demodaten.py"], quellen
print("ok: Demo-Modus zeigt den Demodatensatz gegen seine feste Uhr, ohne GITPULS_DB, ohne GitHub, ohne Knopf; /gesund 200, POST /lauf 403")
