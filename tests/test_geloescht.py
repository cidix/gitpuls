"""Gelöschte Repos fallen sofort von der Seite (03.12.2026, Anlass: ein gelöschtes Test-Repo zeigte 24 Stunden lang seine
Sicherheitswarnung). Fehlt ein Repo in der vollständig geholten Liste, fragt der Sammler repositories/{id}: 404 heisst gelöscht, das Repo
fällt sofort weg, seine Commits bleiben; eine Umbenennung (dieselbe ID unter neuem Namen) zieht um wie bisher; jede andere Antwort und
jeder Fehler des Repos lässt die Karenz von 24 Stunden greifen; ein Netzfehler stoppt den Lauf wie jede andere Abfrage (BL5, harte Grenze); ein
abgebrochener Listenabruf ändert nichts. python3 -m tests.test_geloescht"""
import os
import tempfile

os.environ["GITPULS_DB"] = os.path.join(tempfile.mkdtemp(), "probe.db")   # vor dem Import, db.DB liest die Variable beim Laden
os.environ.setdefault("GITPULS_ADRESSEN", "dev@fernwerk-studio.example")
os.environ.setdefault("GITPULS_SPRACHE", "de")
os.environ["TZ"] = "Europe/Zurich"
from datetime import datetime, timedelta, timezone  # noqa: E402

from app import db, github, web  # noqa: E402
from tests.sammlerprobe import lauf  # noqa: E402

t0 = datetime.now(timezone.utc)
z = lambda h: (t0 - timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")
IDS = {"x/bleibt": 1, "x/geloescht": 2, "x/fuenf": 3, "x/zeit": 4, "x/netz": 5, "x/anderswo": 6, "x/alt": 7}
ALLE = list(IDS)


def sichtbar():
    s = web.seite()
    return {r for r in IDS if f'data-repo="{r}"' in s} | ({"x/neu"} if 'data-repo="x/neu"' in s else set())


def commits(repo):
    with db.verbinden() as c:
        return c.execute("SELECT COUNT(*) FROM commits WHERE repo = ?", (repo,)).fetchone()[0]


assert lauf(z(3), ALLE, ids=IDS)
c = db.verbinden(schreibend=True)
for r in ALLE:
    c.execute("INSERT INTO commits (sha, repo, zeitstempel_utc, autor_adresse) VALUES (?, ?, ?, 'dev@fernwerk-studio.example')", (f"c-{r}", r, z(2)))
c.commit(); c.close()
assert sichtbar() == set(IDS)

# Abbruch mitten in der Paginierung: der Listenabruf scheitert nach Seite 1, auch das 404 des fehlenden Repos ändert nichts
with db.verbinden() as c:
    vorher = sorted(map(tuple, c.execute("SELECT * FROM repos")))
assert not lauf(z(2.5), ["x/bleibt", "x/fuenf", "x/zeit", "x/netz", "x/anderswo", "x/neu"], ids={**IDS, "x/neu": 7}, seiten=2, fehler_nach_seite=1,
                nach_id={2: 404})
with db.verbinden() as c:
    assert sorted(map(tuple, c.execute("SELECT * FROM repos"))) == vorher, "abgebrochener Listenabruf verändert nichts"
assert sichtbar() == set(IDS)

# Ein Netzfehler auf repositories/{id} stoppt den Lauf (BL5, seit github.holen jede Netzausnahme einstuft): nichts fällt weg, die Karenz bleibt
zeitueberschreitung = github.GitHubFehler("GitHub nicht erreichbar: timed out")   # so stuft github.holen TimeoutError beim Verbinden wie beim Lesen ein
assert not lauf(z(2.2), ["x/bleibt", "x/neu"], ids={**IDS, "x/neu": 7}, weiterleitung={"x/alt": ("x/neu", 7)}, nach_id={4: zeitueberschreitung})
assert {"x/zeit", "x/netz"} <= sichtbar()

# Vollständige Liste ohne fünf Repos; x/alt heisst jetzt x/neu (dieselbe ID, GitHub leitet den alten Namen per 301 weiter)
assert lauf(z(2), ["x/bleibt", "x/neu"], ids={**IDS, "x/neu": 7}, weiterleitung={"x/alt": ("x/neu", 7)},
            nach_id={2: 404, 3: 503, 4: 500, 5: 502, 6: {"id": 6, "full_name": "y/anderswo"}, 7: 404})
assert sichtbar() == {"x/bleibt", "x/fuenf", "x/zeit", "x/netz", "x/anderswo", "x/neu"}, sichtbar()
assert commits("x/geloescht") == 1, "die Commits des gelöschten Repos bleiben in der Datenbank"
assert commits("x/neu") == 1 and commits("x/alt") == 0, "Umbenennung zieht die Historie um, kein 404 auf die ID"
with db.verbinden() as c:
    assert c.execute("SELECT COUNT(*) FROM laeufe WHERE gestartet_utc = ?", (z(2),)).fetchone()[0] == 1

# 5xx und eine andere Antwort: die Karenz greift unverändert (zuletzt gelistet bei z(3)), nach mehr als 24 Stunden weg
assert lauf(z(-20), ["x/bleibt", "x/neu"], ids={**IDS, "x/neu": 7}, nach_id={3: 503, 4: 500, 5: 502})
assert sichtbar() == {"x/bleibt", "x/fuenf", "x/zeit", "x/netz", "x/anderswo", "x/neu"}, "bis 24 Stunden sichtbar"
assert lauf(z(-21.5), ["x/bleibt", "x/neu"], ids={**IDS, "x/neu": 7})
assert sichtbar() == {"x/bleibt", "x/neu"}, sichtbar()
print("ok: 404 sofort weg mit Commits in der Datenbank, Umbenennung zieht um, 5xx und andere Antwort mit Karenz, Netzfehler stoppt den Lauf, Abbruch ändert nichts")
