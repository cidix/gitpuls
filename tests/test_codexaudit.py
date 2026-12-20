"""Die 13 Befunde des Codex-Audits vom 11.10.2026 über ce8c752, je Befund eine Prüfung, die auf ce8c752 rot ist und nach dem Fix grün.
Jede Prüfung läuft in einem eigenen Prozess (eigene Umgebung, eigene Datenbank, eigene Zone):
    python -m tests.test_codexaudit            alle, mit Zusammenfassung, Exit 1 bei einer roten
    python -m tests.test_codexaudit c5         eine einzelne"""
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from tests.test_audit import WURZEL, beispiel, commit, git_lauf, iso, programme, repo_zeile, serverstand, umgebung

PRUEFUNGEN = {}


def pruefung(name, befund):
    def setzen(fn):
        PRUEFUNGEN[name] = (befund, fn)
        return fn
    return setzen


# Klasse A: ungültige Eingaben gelten nie als leer oder frisch

@pruefung("c1", "1: ungültige API-Antworten (null, {}, \"\", false, 0) sind gescheiterte Abfragen und löschen keine Warnung")
def c1():
    db, _ = umgebung()
    from app import github, sammler
    c = db.verbinden(schreibend=True)
    c.execute("INSERT INTO warnungen (repo, nummer, paket, stufe, url) VALUES ('o/a', 7, 'lodash', 'critical', 'u')")
    c.execute("INSERT INTO pruefungen (repo, ci, sicherheit, gesehen, warnungen, warn_stufe, ci_gemessen, sicher_gemessen) "
              "VALUES ('o/a', 'fehlgeschlagen', 'ok', 'x', 1, 'critical', 'alt', 'alt')")
    c.commit()
    for wert in (None, {}, "", False, 0):
        sammler.github.holen = lambda pfad, params=None, leer_bei_409=False, w=wert: (w, {})
        n = sammler.pruefen(c, {"full_name": "o/a", "default_branch": "main"}, "neu")
        p = c.execute("SELECT ci, warnungen, ci_fehler, sicher_fehler, sicher_gemessen FROM pruefungen").fetchone()
        assert c.execute("SELECT COUNT(*) FROM warnungen").fetchone()[0] == 1, (wert, "die bekannte Warnung bleibt")
        assert n == 2 and p["ci"] == "fehlgeschlagen" and p["warnungen"] == 1 and p["ci_fehler"] and p["sicher_fehler"] \
            and p["sicher_gemessen"] == "alt", (wert, n, dict(p))
    # dieselbe Grenze für jede Liste und jedes Objekt der API: eine Seite, die keine Liste ist, ist eine gescheiterte Abfrage des Repos
    github.holen = lambda pfad, params=None, leer_bei_409=False: ({"message": "x"}, {})
    try:
        list(github.alle_seiten("repos/o/a/commits", {"per_page": 100}))
        raise AssertionError("eine Seite ohne Liste darf nicht als leer gelten")
    except github.GitHubFehler as e:
        assert not e.global_, "betrifft nur das Repo der Anfrage"
    github.holen = lambda pfad, params=None, leer_bei_409=False: (None, {})
    for aufruf in (lambda: sammler.dateien_eines("o/a", "abc"),):
        try:
            aufruf()
            raise AssertionError("ein Commit-Detail ohne Objekt darf nicht als «keine Dateien» gelten")
        except github.GitHubFehler as e:
            assert not e.global_


@pruefung("c6", "6: eine kaputte server.json ist «nicht lesbar» mit Grund, nicht «Noch kein Serverstand», und steht im Handlungsbedarf")
def c6():
    _, web = umgebung()
    for kaputt in ("{nicht json", "[]"):
        web.SERVER.write_text(kaputt)
        h = web.seite()
        assert "Noch kein Serverstand" not in h, kaputt
        zone = h[h.index('class="zone server"'):][:600]
        assert "nicht lesbar" in zone, (kaputt, zone)
        hb = h[h.index('id="handlung"'):]
        assert 'id="handlung-serverstand"' in hb and "nicht lesbar" in hb[:hb.index("</section>")], (kaputt, hb[:600])
    web.SERVER.unlink()
    assert "Noch kein Serverstand" in web.seite(), "eine fehlende Datei bleibt «noch nicht eingerichtet»"


@pruefung("c7", "7: ein ungültiger Deploy-Zeitpunkt (fehlt, «invalid», ohne Zone) ist nicht gemessen, nie frisch")
def c7():
    db, web = umgebung()
    jetzt = datetime.now(timezone.utc)
    s = beispiel()
    s["erhoben_utc"] = iso(jetzt)
    repo = s["dienste"][2]["repo"]
    c = db.verbinden(schreibend=True)
    repo_zeile(c, repo)
    c.commit(); c.close()
    for gemessen in (None, "invalid", jetzt.replace(tzinfo=None).isoformat(timespec="seconds")):
        dp = {"tag": "abc1234", "origin_main": "abc1234", "hinter": 0, "bildrelevant": 0, "commits": [], "repo": repo}
        if gemessen:
            dp["gemessen"] = gemessen
        s["dienste"][2]["deploy"] = dp
        with web.gilt("de"):
            h = web.server_dienste_block(s, jetzt)
        teil = h[h.index("gitpuls-gitpuls-1"):]
        teil = teil[:teil.index("</details>")]
        assert "nicht gemessen" in teil and "gleich" not in teil, (gemessen, teil[-300:])
        web.SERVER.write_text(json.dumps(s))
        web.DEPLOY.write_text(json.dumps({s["dienste"][2]["name"]: dp}))
        with db.verbinden() as c, web.gilt("de"):
            k = next(k for k in web.projekte(c, jetzt.astimezone(web.TZ).date(), jetzt.astimezone(web.TZ)) if k["repo"] == repo)
        assert k["messung"] and k["messung"][0][0] == "server", (gemessen, k["messung"])


@pruefung("c8", "8: eine ungültige Diensttabelle ist «nicht gemessen» mit Grund, ein kaputter Eintrag betrifft nur sich selbst")
def c8():
    ss = serverstand()
    os.environ["PATH"] = programme(tempfile.mkdtemp()) + os.pathsep + os.environ["PATH"]
    tab = os.path.join(tempfile.mkdtemp(), "dienste.json")
    ss.DIENSTE = tab
    os.environ["GITPULS_DIENSTE"] = tab
    for wurzel in ('{"dienste": null}', '{"dienste": {}}', "[]", '{"x": 1}'):
        Path(tab).write_text(wurzel)
        d = ss.messen()
        assert "dienste" in d["ungemessen"], (wurzel, d["ungemessen"])
    gut = {"name": "Gut", "repo": "o/gut", "container": ["gut-1"], "timer": []}
    Path(tab).write_text(json.dumps({"dienste": [{}, gut, {"name": "Kaputt", "container": None}, {"name": 5}]}))
    d = ss.messen()   # vorher KeyError oder TypeError: keine server.json
    namen = [x["name"] for x in d["dienste"]]
    assert "Gut" in namen and len(d["dienste"]) == 4, namen
    kaputt = [x for x in d["dienste"] if x["name"] != "Gut"]
    assert all(x.get("fehler") for x in kaputt) and not next(x for x in d["dienste"] if x["name"] == "Gut").get("fehler"), d["dienste"]
    # die Seite zeigt den kaputten Eintrag als nicht gemessen, die übrigen normal
    _, web = umgebung()
    s = beispiel()
    s["erhoben_utc"] = web.iso_utc()
    s["dienste"] = s["dienste"][:1] + kaputt + [{"name": "Roh", "container": "kein Array", "timer": None}]
    with web.gilt("de"):
        h = web.server_dienste_block(s, datetime.now(timezone.utc))
    assert 'class="blockfehler' not in h and h.count('<details class="dienst">') == 5 and h.count("nicht gemessen") >= 4, h[-800:]
    # deploy-stand: ein kaputter Eintrag reisst die übrigen nicht mit
    werk = tempfile.mkdtemp()
    r = subprocess.run(["bash", str(WURZEL / "tools" / "deploy-stand.sh")], capture_output=True, text=True,
                       env={**os.environ, "GITPULS_DEPLOY_ZIEL": os.path.join(werk, "deploy.json")})
    assert r.returncode == 0, (r.returncode, r.stderr[-500:])
    dj = json.loads(Path(werk, "deploy.json").read_text())
    assert dj.get("Kaputt", {}).get("fehler") and "Gut" in dj, dj
    # der Name ist Schlüssel des Deploy-Stands: zwei gleichnamige Dienste wären wieder Befund 9
    Path(tab).write_text(json.dumps({"dienste": [gut, {**gut, "repo": "o/zwei"}]}))
    r = subprocess.run(["bash", str(WURZEL / "tools" / "deploy-stand.sh")], capture_output=True, text=True,
                       env={**os.environ, "GITPULS_DEPLOY_ZIEL": os.path.join(werk, "deploy.json")})
    assert "mehrfach" in json.loads(Path(werk, "deploy.json").read_text())["Gut"].get("fehler", ""), r.stderr[-300:]
    assert all("mehrfach" in x.get("fehler", "") for x in ss.messen()["dienste"]), "server-stand meldet den doppelten Namen ebenso"


@pruefung("c12", "12: ungültige Taktwerte (nan, inf, -1, abc) sind ein sichtbarer Konfigurationsfehler beim Start")
def c12():
    for wert in ("nan", "inf", "-1", "abc"):
        r = subprocess.run([sys.executable, "-c", "from tests.test_audit import umgebung; umgebung()"], cwd=WURZEL, capture_output=True, text=True,
                           env={**os.environ, "GITPULS_TAKT_MIN": wert})
        assert r.returncode != 0 and "GITPULS_TAKT_MIN" in r.stderr, (wert, r.returncode, r.stderr[-300:])
    for name, wert in (("GITPULS_LAUFFRIST_S", "nan"), ("GITPULS_LAUFFRIST_S", "0"), ("GITPULS_PORT", "x")):
        r = subprocess.run([sys.executable, "-c", "from tests.test_audit import umgebung; _, web = umgebung(); web.port()"], cwd=WURZEL,
                           capture_output=True, text=True, env={**os.environ, name: wert})
        assert r.returncode != 0 and name in r.stderr, (name, wert, r.returncode, r.stderr[-300:])
    r = subprocess.run([sys.executable, "-c", "from tests.test_audit import umgebung; _, web = umgebung(); assert web.TAKT_MIN == 2.5"], cwd=WURZEL,
                       capture_output=True, text=True, env={**os.environ, "GITPULS_TAKT_MIN": "2.5"})
    assert r.returncode == 0, r.stderr[-300:]


# Klasse B: nicht eindeutige Schlüssel

def nicht_da(pfad):
    from app import github
    e = github.GitHubFehler(f"GitHub 422 auf {pfad}: No commit found for SHA")
    e.status, e.meldung, e.global_ = 422, "No commit found for SHA", False
    return e


def welt_fakes(welt, protokoll, uhr=None):
    """Nachgebautes GitHub mit eigenen IDs und Seiten ab params["page"]. welt: Name -> {"id", "branch", "commits": [(sha, datum)], "zweige"}."""
    def alle_seiten(pfad, params=None, leer_bei_409=False):
        params = params or {}
        if pfad == "user/repos":
            return iter([{"full_name": n, "id": w["id"], "archived": False, "pushed_at": "2026-10-10T00:00:00Z", "default_branch": w["branch"],
                          "language": "Python", "html_url": f"https://github.com/{n}"} for n, w in welt.items()])
        n = "/".join(pfad.split("/")[1:3])
        if pfad.endswith("/branches"):
            return iter([{"name": z, "commit": {"sha": "k" + n + z}} for z in welt[n].get("zweige", [])])
        def seiten():
            cs = [(s_, d) for s_, d in welt[n]["commits"] if not params.get("since") or d >= params["since"]]
            if params.get("sha"):   # wie GitHub: die Geschichte ab diesem Commit, ein unbekannter sha ist 422
                shas = [s_ for s_, _ in cs]
                if params["sha"] not in shas:
                    raise nicht_da(f"repos/{n}/commits")
                cs = cs[shas.index(params["sha"]):]
            for nr in range(params.get("page", 1) - 1, max((len(cs) + 99) // 100, 1)):
                protokoll.append((n, nr + 1))
                if uhr and n in uhr:
                    uhr[n](nr + 1)
                yield from [{"sha": s, "commit": {"author": {"date": d, "email": "dev@example.org"}, "message": "x"}, "author": None, "parents": [{}]}
                            for s, d in cs[nr * 100:nr * 100 + 100]]
        return seiten()

    def holen(pfad, params=None, leer_bei_409=False):
        protokoll.append(("holen", pfad))
        if "/actions/" in pfad:
            return {"total_count": 0, "workflow_runs": []}, {}
        if "/dependabot/" in pfad:
            return [], {}
        if "/compare/" in pfad:
            return {"ahead_by": 1, "behind_by": 0}, {}
        if "/commits/" in pfad:
            n, sha = "/".join(pfad.split("/")[1:3]), pfad.rsplit("/", 1)[1]
            if not sha.startswith("k") and sha not in {s_ for s_, _ in welt.get(n, {}).get("commits", [])}:
                raise nicht_da(pfad)   # nach Force-Push oder in einem neu angelegten Repo nicht mehr abrufbar
            return {"sha": sha, "commit": {"author": {"date": "2026-10-01T00:00:00Z"}}, "files": [], "parents": [{}]}, {}
        if pfad == "rate_limit":
            return {}, {}
        raise AssertionError(pfad)
    return alle_seiten, holen


def sammeln(sammler, welt, protokoll, **k):
    from app import github
    alt = github.alle_seiten, github.holen
    github.alle_seiten, github.holen = welt_fakes(welt, protokoll, k.pop("uhr", None))
    try:
        return sammler.main(**k)
    finally:
        github.alle_seiten, github.holen = alt


@pruefung("c2", "2: getauschte Repo-Namen werden über die GitHub-ID aufgelöst, auch mit gleichnamigen Zweigen")
def c2():
    db, _ = umgebung()
    from app import sammler
    jetzt = datetime.now(timezone.utc)
    welt = {"o/a": {"id": 1, "branch": "main", "commits": [("a1", iso(jetzt - timedelta(days=2)))], "zweige": ["wip"]},
            "o/b": {"id": 2, "branch": "main", "commits": [("b1", iso(jetzt - timedelta(days=2)))], "zweige": ["wip"]}}
    sammeln(sammler, welt, [])
    # dazwischen über einen temporären Namen getauscht: ID 1 heisst jetzt o/b, ID 2 o/a
    welt = {"o/b": {**welt["o/a"]}, "o/a": {**welt["o/b"]}}
    sammeln(sammler, welt, [])   # vorher IntegrityError auf zweige.repo, zweige.name
    with db.verbinden() as c:
        je = dict(c.execute("SELECT sha, repo FROM commits"))
        ids = dict(c.execute("SELECT repo, id FROM repos"))
    assert je == {"a1": "o/b", "b1": "o/a"} and ids == {"o/b": 1, "o/a": 2}, (je, ids)
    # und zurück, ohne gleichnamige Zweige: vorher landeten beide Historien bei o/a
    welt = {"o/a": {**welt["o/b"], "zweige": []}, "o/b": {**welt["o/a"], "zweige": []}}
    sammeln(sammler, welt, [])
    with db.verbinden() as c:
        assert dict(c.execute("SELECT sha, repo FROM commits")) == {"a1": "o/a", "b1": "o/b"}


@pruefung("c9", "9: zwei Dienste desselben Repos haben je ihren eigenen Deploy-Stand")
def c9():
    werk = Path(tempfile.mkdtemp())
    ursprung, klon = werk / "ursprung", werk / "klon"
    git = lambda *a, cwd=ursprung: git_lauf(*a, cwd=cwd, text=True).stdout.strip()
    ursprung.mkdir()
    git("init", "-q", "-b", "main")
    git("config", "user.email", "t@example.org"); git("config", "user.name", "t")
    (ursprung / "Dockerfile").write_text("FROM x\nCOPY app.py ./\n")
    shas = []
    for i in range(4):
        (ursprung / "app.py").write_text(f"print({i})\n")
        git("add", "-A"); git("commit", "-qm", f"c{i}")
        shas.append(git("rev-parse", "--short", "HEAD"))
    git("clone", "-q", str(ursprung), str(klon), cwd=werk)
    bilder = {"prod-1": f"x:{shas[0]}", "staging-1": f"x:{shas[3]}"}
    docker = "case \"$1\" in inspect) case \"$2\" in " + " ".join(f"{k}) echo {v};;" for k, v in bilder.items()) + " esac;; esac\n"
    os.environ["PATH"] = programme(str(werk / "bin"), docker=docker) + os.pathsep + os.environ["PATH"]
    tab = werk / "dienste.json"
    tab.write_text(json.dumps({"dienste": [{"name": "Produktion", "repo": "o/x", "checkout": str(klon), "container": ["prod-1"], "timer": []},
                                           {"name": "Staging", "repo": "o/x", "checkout": str(klon), "container": ["staging-1"], "timer": []}]}))
    ziel = werk / "deploy.json"
    r = subprocess.run(["bash", str(WURZEL / "tools" / "deploy-stand.sh")], capture_output=True, text=True,
                       env={**os.environ, "GITPULS_DIENSTE": str(tab), "GITPULS_DEPLOY_ZIEL": str(ziel)})
    assert r.returncode == 0, r.stderr[-400:]
    dj = json.loads(ziel.read_text())
    assert dj["Produktion"]["hinter"] == 3 and dj["Staging"]["hinter"] == 0 and dj["Produktion"]["repo"] == "o/x", dj
    ss = serverstand()
    ss.ZIEL = str(werk / "server.json")
    ss.DEPLOY_ZIEL = str(ziel)   # dort, wo deploy-stand schreibt (Bestandsaudit Befund 76)
    ss.DIENSTE = str(tab)
    os.environ["GITPULS_DIENSTE"] = str(tab)
    d = ss.messen()
    assert [x["deploy"]["hinter"] for x in d["dienste"]] == [3, 0], d["dienste"]
    # die Projektzeile des Repos zeigt den Rückstand der Produktion, nicht den aktuellen Stand von Staging
    db, web = umgebung()
    jetzt = datetime.now(timezone.utc)
    web.SERVER.write_text(json.dumps({**beispiel(), "erhoben_utc": iso(jetzt), "dienste": d["dienste"]}))
    web.DEPLOY.write_text(json.dumps({k: {**v, "gemessen": iso(jetzt)} for k, v in dj.items()}))
    c = db.verbinden(schreibend=True)
    repo_zeile(c, "o/x")
    c.commit(); c.close()
    with db.verbinden() as c, web.gilt("de"):
        k = next(k for k in web.projekte(c, jetzt.astimezone(web.TZ).date(), jetzt.astimezone(web.TZ)) if k["repo"] == "o/x")
    assert k["server_befund"] and k["server"]["hinter"] == 3, k["server"]


@pruefung("m6", "02.12.2026: zwei Dienste eines Repos zählen je einzeln hinter main, ein fehlender Deploy-Eintrag ist je Dienst eine Messlücke")
def m6():
    db, web = umgebung()
    jetzt = datetime.now(timezone.utc)
    jz = jetzt.astimezone(web.TZ)
    c = db.verbinden(schreibend=True)
    repo_zeile(c, "o/x")
    # die Prüfzeile, die jeder Sammellauf schreibt; ohne sie ist das Repo seit Bestandsaudit Befund 39 nicht gemessen
    c.execute("INSERT INTO pruefungen (repo, ci, sicherheit, gesehen, ci_gemessen, sicher_gemessen) VALUES ('o/x', 'keine', 'ok', 'x', 'x', 'x')")
    c.commit(); c.close()
    vorlage = beispiel()["dienste"][0]
    web.SERVER.write_text(json.dumps({**beispiel(), "erhoben_utc": iso(jetzt),
                                      "dienste": [{**vorlage, "name": n, "repo": "o/x", "deploy": None} for n in ("Produktion", "Staging")]}))
    stand = lambda hinter: {"repo": "o/x", "tag": "aaa1111", "origin_main": "bbb2222" if hinter else "aaa1111", "branch": "main", "hinter": hinter,
                            "bildrelevant": hinter, "gleich": not hinter, "gemessen": iso(jetzt),
                            "commits": [{"sha": f"c{i}", "betreff": f"Betreff {i}"} for i in range(hinter)]}

    def lage(deploy):
        web.DEPLOY.write_text(json.dumps(deploy))
        with db.verbinden() as c, web.gilt("de"):
            k = next(k for k in web.projekte(c, jz.date(), jz) if k["repo"] == "o/x")
            h = web.seite(jetzt=jz)
        block = h[h.index('<section class="card handlung"'):]
        block = block[:block.index("</section>")]
        return {"kopf": int(re.search(r'<div class="n befunde"><b>(\d+)</b>', h).group(1)), "titel": re.search(r"<title>(.*?)</title>", h).group(1),
                "server": re.findall(r'<li id="(hb-server-[^"]+)"[^>]*title="([^"]*)"', block), "art": re.findall(r'id="handlung-server">([^<]*)<', block),
                "messung": [f for w, f, _ in k["messung"] if w == "server"], "satz": web.befund({"aktuell": 0}, [dict(k, woche=0)], 0)[0], "block": block}
    titel_n = lambda x: int(m.group(1)) if (m := re.fullmatch(r"\((\d+)\) gitpuls", x["titel"])) else 0

    sauber = lage({"Produktion": stand(0), "Staging": stand(0)})
    assert sauber["server"] == [] and sauber["messung"] == [] and sauber["art"] == ["0 Dienste hinter main"], (sauber["server"], sauber["messung"], sauber["art"])
    # beide hinter main: zwei Einträge mit eigenem Ziel, Zusammenfassung, Lagesatz und Titel zählen zwei
    beide = lage({"Produktion": stand(3), "Staging": stand(1)})
    assert len(beide["server"]) == 2 and len({i for i, _ in beide["server"]}) == 2, beide["server"]
    assert [t_ for _, t_ in beide["server"]] == ["x: Produktion: Server 3 hinter main", "x: Staging: Server 1 hinter main"], beide["server"]
    assert beide["art"] == ["2 Dienste hinter main"] and beide["kopf"] == sauber["kopf"] + 2 and titel_n(beide) == titel_n(sauber) + 2, (beide["art"], beide["kopf"], beide["titel"], sauber["titel"])
    assert "Zwei Dienste laufen hinter main." in beide["satz"], beide["satz"]
    assert ">Produktion: </span>" in beide["block"] and ">Staging: </span>" in beide["block"] and "c2" in beide["block"], beide["block"][:900]
    # nur einer hinter main: ein Eintrag, der den Dienst nennt
    einer = lage({"Produktion": stand(0), "Staging": stand(2)})
    assert [t_ for _, t_ in einer["server"]] == ["x: Staging: Server 2 hinter main"] and einer["kopf"] == sauber["kopf"] + 1, einer["server"]
    # einer ohne Eintrag: Messlücke für diesen Dienst, der andere zählt weiter
    for fehlt in ({"Produktion": stand(3)}, {"Produktion": stand(3), "Staging": "kaputt"}, {"Produktion": stand(3), "Staging": {"tag": "x"}}):
        ohne = lage(fehlt)
        assert ohne["messung"] == ["Staging: nicht gemessen"], (fehlt.get("Staging"), ohne["messung"])
        assert len(ohne["server"]) == 1 and ohne["kopf"] == sauber["kopf"] + 2 and titel_n(ohne) == titel_n(sauber) + 2, (ohne["server"], ohne["kopf"])
        assert "Staging: nicht gemessen" in ohne["block"]
    # fehlerhafter Eintrag: der Grund des Diensts steht da
    kaputt = lage({"Produktion": stand(0), "Staging": {"repo": "o/x", "fehler": "git fetch gescheitert"}})
    assert kaputt["messung"] == ["Staging: git fetch gescheitert"] and kaputt["server"] == [], kaputt["messung"]
    # beide ohne Eintrag: je Dienst eine Zeile, eine Messlücke für das Repo
    keiner = lage({})
    assert keiner["messung"] == ["Produktion: nicht gemessen", "Staging: nicht gemessen"] and keiner["kopf"] == sauber["kopf"] + 1, (keiner["messung"], keiner["kopf"])
    # ein einzelner Dienst bleibt ohne Namen davor
    web.SERVER.write_text(json.dumps({**beispiel(), "erhoben_utc": iso(jetzt), "dienste": [{**vorlage, "name": "Produktion", "repo": "o/x", "deploy": None}]}))
    solo = lage({"Produktion": stand(3)})
    assert [t_ for _, t_ in solo["server"]] == ["x: Server 3 hinter main"] and solo["messung"] == [], solo["server"]
    assert lage({})["messung"] == ["nicht gemessen"]


# 02.12.2026, Pflichtfälle 19, 20 und 21 (fremde Daten): ein Eintrag einer Antwort, der null, leer oder ohne seine tragenden Felder ist, gilt
# nicht als gelungene Messung. Je Stelle im Sammler, die einen Eintrag von GitHub als Messung übernimmt, eine Prüfung.
def _github(antwort):
    """Nachgebautes GitHub: `antwort(pfad)` liefert den Körper oder (Körper, Kopf)."""
    from app import github, sammler
    def holen(pfad, params=None, leer_bei_409=False):
        a = antwort(pfad)
        return a if isinstance(a, tuple) else (a, {})
    github.holen = sammler.github.holen = holen
    return github, sammler


@pruefung("m8a", "02.12.2026: Actions-Lauf null, leer oder ohne Ergebnis ist nicht gemessen, der bekannte Wert bleibt und der Fehler steht in ci_fehler")
def m8a():
    db, _ = umgebung()
    gueltig = {"name": "CI", "status": "completed", "conclusion": "success", "updated_at": "2026-12-02T09:00:00Z"}
    for vorher in ("fehlgeschlagen", None):   # mit und ohne gespeicherten Fehlschlag
        for eintrag, gemessen in ((None, None), ({}, None), ({"name": "CI"}, None), ({"name": "CI", "status": "completed", "conclusion": None}, None),
                                  ({"name": "CI", "conclusion": ""}, None), ("kaputt", None), (gueltig, "ok"), ({**gueltig, "conclusion": "failure"}, "fehlgeschlagen")):
            c = db.verbinden(schreibend=True)
            c.execute("DELETE FROM pruefungen")
            if vorher:
                c.execute("INSERT INTO pruefungen (repo, ci, ci_workflow, ci_utc, sicherheit, gesehen, ci_gemessen) VALUES ('o/a', ?, 'Tests', '2026-12-01T08:00:00Z', 'ok', 'x', 'alt')", (vorher,))
            _, sammler = _github(lambda pfad, e=eintrag: {"workflow_runs": [e]} if pfad.endswith("/actions/runs") else [])
            n = sammler.pruefen(c, {"full_name": "o/a", "default_branch": "main"}, "neu")
            p = dict(c.execute("SELECT ci, ci_workflow, ci_utc, ci_fehler, ci_gemessen FROM pruefungen WHERE repo = 'o/a'").fetchone())
            c.commit(); c.close()
            if gemessen:
                assert n == 0 and p == {"ci": gemessen, "ci_workflow": "CI", "ci_utc": "2026-12-02T09:00:00Z", "ci_fehler": None, "ci_gemessen": "neu"}, (vorher, eintrag, p)
            else:
                erwartet = {"ci": vorher, "ci_workflow": "Tests", "ci_utc": "2026-12-01T08:00:00Z", "ci_gemessen": "alt"} if vorher else \
                    {"ci": "unbekannt", "ci_workflow": None, "ci_utc": None, "ci_gemessen": None}
                assert n == 1 and p["ci_fehler"] and {k: v for k, v in p.items() if k != "ci_fehler"} == erwartet, (vorher, eintrag, n, p)
    # eine leere Liste bleibt die Messung «keine Läufe»
    c = db.verbinden(schreibend=True)
    _, sammler = _github(lambda pfad: {"workflow_runs": []} if pfad.endswith("/actions/runs") else [])
    assert sammler.pruefen(c, {"full_name": "o/a", "default_branch": "main"}, "neu2") == 0
    assert tuple(c.execute("SELECT ci, ci_fehler, ci_gemessen FROM pruefungen WHERE repo = 'o/a'").fetchone()) == ("keine", None, "neu2")


@pruefung("m8b", "02.12.2026: eine Dependabot-Warnung ohne Nummer oder Advisory ist nicht gemessen, die bekannten Warnungen bleiben")
def m8b():
    db, _ = umgebung()
    gueltig = {"number": 9, "html_url": "u9", "dependency": {"package": {"name": "left-pad", "ecosystem": "npm"}}, "security_advisory": {"severity": "high"}}
    for vorher in (True, False):
        for eintrag, ok in (({}, False), ({"number": 7}, False), ({"security_advisory": {"severity": "high"}}, False), ({"number": "7", "security_advisory": {}}, False),
                            ({"number": True, "security_advisory": {"severity": "high"}}, False), (gueltig, True)):
            c = db.verbinden(schreibend=True)
            c.execute("DELETE FROM pruefungen"); c.execute("DELETE FROM warnungen")
            if vorher:
                c.execute("INSERT INTO warnungen (repo, nummer, paket, stufe, url) VALUES ('o/a', 7, 'lodash', 'critical', 'u')")
                c.execute("INSERT INTO pruefungen (repo, ci, sicherheit, gesehen, warnungen, warn_stufe, sicher_gemessen) VALUES ('o/a', 'ok', 'ok', 'x', 1, 'critical', 'alt')")
            _, sammler = _github(lambda pfad, e=eintrag: {"workflow_runs": []} if pfad.endswith("/actions/runs") else [e])
            n = sammler.pruefen(c, {"full_name": "o/a", "default_branch": "main"}, "neu")
            p = dict(c.execute("SELECT sicherheit, warnungen, warn_stufe, sicher_fehler, sicher_gemessen FROM pruefungen WHERE repo = 'o/a'").fetchone())
            pakete = [r[0] for r in c.execute("SELECT paket FROM warnungen")]
            c.commit(); c.close()
            if ok:
                assert n == 0 and p == {"sicherheit": "ok", "warnungen": 1, "warn_stufe": "high", "sicher_fehler": None, "sicher_gemessen": "neu"} and pakete == ["left-pad"], (vorher, p, pakete)
            else:
                assert n == 1 and p["sicher_fehler"] and pakete == (["lodash"] if vorher else []), (vorher, eintrag, n, p, pakete)
                assert (p["warnungen"], p["warn_stufe"], p["sicher_gemessen"]) == ((1, "critical", "alt") if vorher else (None, None, None)), (vorher, eintrag, p)


@pruefung("m8c", "02.12.2026: eine Datei im Commit-Detail ohne Namen oder Zeilenzahl ist eine gescheiterte Abfrage, nie 0 Zeilen")
def m8c():
    umgebung()
    for datei in (None, {}, {"filename": "a.py"}, {"filename": "a.py", "additions": "3", "deletions": 0}, {"additions": 3, "deletions": 1}, "a.py",
                  {"filename": "a.py", "additions": True, "deletions": 0}):
        github, sammler = _github(lambda pfad, d=datei: {"parents": [{}], "files": [{"filename": "ok.py", "additions": 1, "deletions": 0}, d]})
        try:
            ergebnis = sammler.dateien_eines("o/a", "abc")
            raise AssertionError(("eine Datei ohne Namen oder Zeilenzahl darf nicht als Messung gelten", datei, ergebnis))
        except github.GitHubFehler as e:
            assert not e.global_ and e.status == 200, datei
    github, sammler = _github(lambda pfad: {"parents": [{}], "files": [{"filename": "a.py", "additions": 17, "deletions": 0}, {"filename": "bild.png", "additions": 0, "deletions": 0}]})
    assert sammler.dateien_eines("o/a", "abc") == ([("a.py", 17, 0), ("bild.png", 0, 0)], 1)
    assert _github(lambda pfad: {"parents": [], "files": []})[1].dateien_eines("o/a", "abc") == ([], 0), "ein Commit ohne Dateien bleibt eine Messung"


@pruefung("m8d", "02.12.2026: eine Antwort auf rate_limit ohne Ablaufkopf und ohne ihre Form ist nicht «Token ohne Ablauf», die alte Messung bleibt")
def m8d():
    umgebung()
    kopf = {"github-authentication-token-expiration": "2026-12-20 00:00:00 UTC"}
    github, sammler = _github(lambda pfad: ({"resources": {"core": {}}}, kopf))
    sammler.token_messen()
    assert json.loads(sammler.TOKEN.read_text())["ablauf"] == "2026-12-20 00:00:00 UTC"
    alt = sammler.TOKEN.read_text()
    for koerper, k in ((None, {}), ({}, {}), ([], {}), ("", {}), ({"message": "x"}, {}), ({"resources": []}, {}), ({"resources": {}}, {"github-authentication-token-expiration": 7})):
        _github(lambda pfad, a=koerper, b=k: (a, b))
        sammler.token_messen()
        assert sammler.TOKEN.read_text() == alt, ("die bekannte Messung bleibt", koerper, k, sammler.TOKEN.read_text())
    # die Form von rate_limit ohne Kopf heisst weiter: ein Token ohne Ablaufdatum
    _github(lambda pfad: ({"resources": {"core": {}}, "rate": {}}, {}))
    sammler.token_messen()
    assert json.loads(sammler.TOKEN.read_text())["ablauf"] is None


@pruefung("m8e", "02.12.2026: der Kopf des Erstimports gilt nur mit seinem sha als abrufbar, ein leeres Objekt ist eine gescheiterte Abfrage")
def m8e():
    umgebung()
    for antwort in ({}, {"sha": None}, {"sha": "anders"}, {"message": "x"}):
        github, sammler = _github(lambda pfad, a=antwort: a)
        try:
            raise AssertionError(("kein Beleg für den Kopf", antwort, sammler.kopf_da("o/a", "abc1234")))
        except github.GitHubFehler as e:
            assert not e.global_ and e.status == 200, antwort
    assert _github(lambda pfad: {"sha": "abc1234", "commit": {}})[1].kopf_da("o/a", "abc1234") is True


@pruefung("c11", "11: verschiedene Zweignamen (fix/a, fix-a, fix.a) und Repos ergeben verschiedene Sprungziele")
def c11():
    _, web = umgebung()
    ids = {web.hb_id("zweige", "o/a", z) for z in ("fix/a", "fix-a", "fix.a", "fix_a")}
    assert len(ids) == 4, ids
    assert web.hb_id("zweige", "o/a-b", "c") != web.hb_id("zweige", "o/a", "b-c")
    assert web.anker("o/a-b") != web.anker("o-a/b")
    assert all(re.fullmatch(r"[A-Za-z0-9_~-]+", i) for i in ids), ids


# Klasse C: falsche Zustandsaussagen

FILTER_LEER = "*filter\n:INPUT ACCEPT [0:0]\n:FORWARD DROP [0:0]\n:OUTPUT ACCEPT [0:0]\nCOMMIT\n"


@pruefung("c5", "5: iptables nach Tabelle: filter zählt allein, Betreiberregeln auch auf docker0 fallen auf, nat und raw je Familie ohne Docker-Zeilen verglichen")
def c5():
    ss = serverstand()
    text = "*nat\n:PREROUTING ACCEPT [0:0]\n:INPUT ACCEPT [0:0]\n-A INPUT -p tcp --dport 22 -j ACCEPT\nCOMMIT\n" + FILTER_LEER
    assert ss.regeln(text)["INPUT"] == [], "die leere Filter-INPUT-Kette ist leer"
    werk = Path(tempfile.mkdtemp())
    def lauf(laufend, gespeichert):
        (werk / "rules.v4").write_text(gespeichert)
        (werk / "laufend").write_text(laufend)
        bin_ = programme(str(werk / "bin"), **{"iptables-save": f"cat {werk / 'laufend'}\n", "systemctl": "echo enabled\n"})
        os.environ["PATH"] = bin_ + os.pathsep + os.environ["PATH"]
        ss.FAMILIEN = (("IPv4", "iptables-save", str(werk / "rules.v4")),)
        return ss.firewall(None)
    def filt(*regeln):
        return ("*filter\n:INPUT DROP [0:0]\n:FORWARD DROP [0:0]\n:OUTPUT ACCEPT [0:0]\n:DOCKER - [0:0]\n:DOCKER-USER - [0:0]\n"
                + "".join(z + "\n" for z in regeln) + "COMMIT\n")
    # Eine geänderte Betreiberregel auf docker0 fällt auf, in DOCKER-USER und in FORWARD (Bestätigungslauf 11.10.2026)
    for kette in ("DOCKER-USER", "FORWARD"):
        fw = lauf(filt(f"-A {kette} -i docker0 -p tcp --dport 8080 -j DROP"), filt(f"-A {kette} -i docker0 -p tcp --dport 9090 -j DROP"))
        assert fw["wie_gespeichert"] is False, (kette, "eine geänderte Betreiberregel auf docker0 weicht ab", fw)
        fw = lauf(filt(), filt(f"-A {kette} -i docker0 -p tcp --dport 9090 -j DROP"))
        assert fw["wie_gespeichert"] is False, (kette, "eine fehlende Betreiberregel auf docker0 weicht ab", fw)
    # Ein Wechsel der Container-IP ist keine Abweichung: Docker schreibt seine Ketten in filter, nat und raw neu (MASQUERADE mit Container-IP
    # wie Docker 24, DROP vor veröffentlichten Ports wie Docker 29)
    def docker(ip):
        return (f"*nat\n:POSTROUTING ACCEPT [0:0]\n-A POSTROUTING -s {ip}/32 -d {ip}/32 -p tcp -m tcp --dport 80 -j MASQUERADE\nCOMMIT\n"
                f"*raw\n:PREROUTING ACCEPT [0:0]\n-A PREROUTING -d {ip}/32 ! -i br-68424ba94bb2 -j DROP\nCOMMIT\n"
                + filt(f"-A DOCKER -d {ip}/32 ! -i br-68424ba94bb2 -o br-68424ba94bb2 -p tcp -m tcp --dport 80 -j ACCEPT", "-A FORWARD -j DOCKER-USER"))
    fw = lauf(docker("172.18.0.3"), docker("172.18.0.2"))
    # Seit 15.11.2026 je Familie verglichen: das DROP je Containeradresse in raw schreibt Docker 29 selbst und fällt weg; die MASQUERADE mit
    # Container-IP in der Form von Docker 24 ist auf dem VPS nicht gemessen, bleibt im Vergleich und weicht bei einem IP-Wechsel ab.
    assert fw["wie_gespeichert"] is True and fw["tabellen"] == {"nat": {"IPv4": False}, "raw": {"IPv4": True}}, fw
    _, web = umgebung()
    for sprache, gleich, weicht in (("de", "gleich", "weicht ab, IPv4"), ("en", "same", "differs, IPv4")):
        s_ = {**beispiel(), "firewall": fw}
        with web.gilt(sprache):
            h = web.fuss_firewall(s_)
        assert f'>raw</span><span>{gleich}</span>' in h and f'>nat</span><span><span class="glut">{weicht}</span>' in h, (sprache, h[-400:])


@pruefung("c13", "13: «gleich main» nur bei identischem Commit, ein Stand ohne Rückstand auf anderem Commit ist abweichend")
def c13():
    _, web = umgebung()
    jetzt = datetime.now(timezone.utc)
    s = beispiel()
    s["erhoben_utc"] = iso(jetzt)
    for dp, gleich in (({"tag": "abc1234", "origin_main": "def5678", "hinter": 0, "bildrelevant": 0, "gleich": False}, False),
                       ({"tag": "abc1234", "origin_main": "def5678", "hinter": 0, "bildrelevant": 0}, False),
                       ({"tag": "abc1234", "origin_main": "abc1234", "hinter": 0, "bildrelevant": 0, "gleich": True}, True),
                       ({"tag": "abc1234def", "origin_main": "abc1234", "hinter": 0, "bildrelevant": 0}, True)):
        s["dienste"][2]["deploy"] = {**dp, "commits": [], "gemessen": iso(jetzt), "branch": "main"}
        # die Serverzone liest deploy.json (Befund 45), nur den Eintrag desselben Repos (BL6)
        web.DEPLOY.write_text(json.dumps({s["dienste"][2]["name"]: {**s["dienste"][2]["deploy"], "repo": s["dienste"][2]["repo"]}}))
        with web.gilt("de"):
            h = web.server_dienste_block(s, jetzt)
        teil = h[h.index("gitpuls-gitpuls-1"):]
        teil = teil[:teil.index("</details>")]
        assert ("gleich main" in teil) == gleich and ("abweichend" in teil) != gleich, (dp, teil[-300:])
    # deploy-stand schreibt «gleich» aus dem Vergleich der Commits
    text = (WURZEL / "tools" / "deploy-stand.sh").read_text()
    assert '"gleich"' in text, "deploy.json trägt, ob der laufende Commit der Kopf des Default-Branch ist"


@pruefung("c10", "10: 7 und 30 Tage vergleichen die Vorperiode bis zum selben Zeitpunkt (vorwoche_fenster)")
def c10():
    db, web = umgebung()
    jetzt = datetime(2026, 10, 11, 12, 0, tzinfo=web.TZ)
    heute = jetzt.date()
    c = db.verbinden(schreibend=True)
    repo_zeile(c, "o/a")
    commit(c, "v7", "o/a", datetime(2026, 10, 4, 23, 0, tzinfo=web.TZ))    # Vorperiode der 7 Tage, nach dem Zeitpunkt
    commit(c, "v7f", "o/a", datetime(2026, 10, 4, 9, 0, tzinfo=web.TZ))    # Vorperiode der 7 Tage, vor dem Zeitpunkt
    commit(c, "v30", "o/a", datetime(2026, 9, 11, 23, 0, tzinfo=web.TZ))   # Vorperiode der 30 Tage, nach dem Zeitpunkt
    commit(c, "v30f", "o/a", datetime(2026, 9, 11, 9, 0, tzinfo=web.TZ))   # Vorperiode der 30 Tage, vor dem Zeitpunkt
    commit(c, "h", "o/a", datetime(2026, 10, 11, 9, 0, tzinfo=web.TZ))
    c.commit()
    with web.gilt("de"):
        k = web.kacheldaten(c, heute, jetzt)
    assert k[1]["vor"] == 1, ("7 Tage: nur der Commit vor 12 Uhr am 4.10. zählt", k[1]["vor"])
    assert k[2]["vor"] == 1, ("30 Tage: der 11.09. 23 Uhr liegt nach dem Zeitpunkt, der 4.10. 9 Uhr zählt", k[2]["vor"])
    montag = heute - timedelta(days=heute.weekday())
    assert web.vorfenster(montag, heute, jetzt, 7) == web.vorwoche_fenster(heute, jetzt), "dieselbe Fensterlogik"


# Befund 3 und 4

@pruefung("c3", "3: der Erstimport setzt bei seiner Seite fort, jeder Lauf erreicht die übrigen Repos, CI und Sicherheit")
def c3():
    db, _ = umgebung()
    import time as zeit_
    from app import sammler
    uhr = [0.0]
    zeit_.monotonic = lambda: uhr[0]
    def seite(_):
        uhr[0] += 400   # jede Seite von o/gross kostet 400 s, die Frist ist 1000 s
    jetzt = datetime.now(timezone.utc)
    welt = {"o/gross": {"id": 1, "branch": "main", "commits": [(f"g{i:03d}", iso(jetzt - timedelta(hours=i))) for i in range(450)]},
            "o/klein": {"id": 2, "branch": "main", "commits": [("k1", iso(jetzt))]}}
    for lauf in range(4):
        uhr[0], protokoll = 0.0, []
        try:
            sammeln(sammler, welt, protokoll, ende=1000.0, uhr={"o/gross": seite})
        except db.FristAbgelaufen as e:
            raise AssertionError(f"Lauf {lauf + 1}: der Erstimport darf den Lauf nicht beenden, {e}")
        with db.verbinden() as c:
            assert c.execute("SELECT COUNT(*) FROM pruefungen WHERE repo = 'o/klein'").fetchone()[0], f"Lauf {lauf + 1}: CI und Sicherheit erreicht"
            assert c.execute("SELECT COUNT(*) FROM commits WHERE repo = 'o/klein'").fetchone()[0] == 1
        if lauf == 1:
            assert ("o/gross", 1) not in protokoll, ("der zweite Lauf setzt fort statt bei Seite 1", protokoll)
    with db.verbinden() as c:
        assert c.execute("SELECT COUNT(*) FROM commits WHERE repo = 'o/gross'").fetchone()[0] == 450
        assert c.execute("SELECT abgerufen_utc FROM repos WHERE repo = 'o/gross'").fetchone()[0], "nach dem letzten Teil gilt der Import als fertig"


def importlauf(sammler, welt, uhr_n, protokoll):
    """Ein Lauf mit Frist 1000 s, jede Seite des Repos uhr_n kostet 400 s: nach der zweiten Seite endet der Teil des Erstimports."""
    import time as zeit_
    uhr = [0.0]
    zeit_.monotonic = lambda: uhr[0]
    def seite(_):
        uhr[0] += 400
    sammeln(sammler, welt, protokoll, ende=1000.0, uhr={uhr_n: seite})


@pruefung("c14", "Bestätigungslauf 1a: ein Force-Push während des Erstimports lässt keine Commits aus, der Import beginnt neu bei Seite 1")
def c14():
    db, _ = umgebung()
    from app import sammler
    alt = datetime.now(timezone.utc) - timedelta(days=60)   # ausserhalb jeder Überlappung des späteren Abrufs
    welt = {"o/a": {"id": 1, "branch": "main", "commits": [(f"f{i:03d}", iso(alt - timedelta(hours=i))) for i in range(250)]}}
    importlauf(sammler, welt, "o/a", [])
    with db.verbinden() as c:
        assert c.execute("SELECT COUNT(*) FROM commits").fetchone()[0] == 200 and c.execute("SELECT import_seite FROM repos").fetchone()[0] == 3
    welt["o/a"]["commits"] = welt["o/a"]["commits"][100:]   # Force-Push: die ersten 100 sind weg, der Kopf ist jetzt f100
    protokoll = []
    importlauf(sammler, welt, "o/a", protokoll)
    with db.verbinden() as c:
        fehlt = {f"f{i:03d}" for i in range(100, 250)} - {r[0] for r in c.execute("SELECT sha FROM commits")}
        assert not fehlt, (len(fehlt), "erreichbare Commits übersprungen", sorted(fehlt)[:3])
        assert c.execute("SELECT abgerufen_utc FROM repos").fetchone()[0]
    assert ("o/a", 1) in protokoll, protokoll


@pruefung("c15", "Bestätigungslauf 1b: ein gelöschtes und unter demselben Namen neu angelegtes Repo wird ganz importiert")
def c15():
    db, _ = umgebung()
    from app import sammler
    alt = datetime.now(timezone.utc) - timedelta(days=60)
    welt = {"o/a": {"id": 1, "branch": "main", "commits": [(f"a{i:03d}", iso(alt - timedelta(hours=i))) for i in range(250)]}}
    importlauf(sammler, welt, "o/a", [])
    welt = {"o/a": {"id": 9, "branch": "main", "commits": [(f"n{i:03d}", iso(alt - timedelta(hours=i))) for i in range(250)]}}
    protokoll = []
    importlauf(sammler, welt, "o/a", protokoll)
    assert ("o/a", 1) in protokoll, ("ein anderes Repo beginnt bei Seite 1", protokoll)
    importlauf(sammler, welt, "o/a", [])
    with db.verbinden() as c:
        fehlt = {f"n{i:03d}" for i in range(250)} - {r[0] for r in c.execute("SELECT sha FROM commits")}
        assert not fehlt, (len(fehlt), "Commits des neuen Repos übersprungen", sorted(fehlt)[:3])
        assert c.execute("SELECT abgerufen_utc FROM repos").fetchone()[0]


@pruefung("c4", "4: ausrollprobe.sh führt keine COPY-Quellnamen als Shellcode aus")
def c4():
    werk = Path(tempfile.mkdtemp())
    repo, app = werk / "repo", werk / "app"
    for d in (repo, app):
        (d / "deploy").mkdir(parents=True)
        (d / "tools").mkdir()
    (repo / "Dockerfile").write_text('FROM x\nCOPY ["$(>AUSGEFUEHRT)app.py", "./"]\n')   # ohne Leerzeichen: legt im Arbeitsordner eine Datei an
    for d in (repo, app):
        (d / "app.py").write_text("print(1)\n")
    subprocess.run(["cp", str(WURZEL / "deploy" / "ausrollprobe.sh"), str(repo / "deploy")], check=True)
    subprocess.run(["cp", str(WURZEL / "tools" / "copy-quellen.awk"), str(repo / "tools")], check=True)
    git = lambda *a: git_lauf(*a, cwd=repo)
    git("init", "-q"); git("config", "user.email", "t@example.org"); git("config", "user.name", "t"); git("add", "-A"); git("commit", "-qm", "x")
    # docker exec führt das Skript lokal aus, /app ist der Ordner app
    docker = ('case "$1" in inspect) echo gitpuls:x;; exec) shift 2; [ "$1" = bash ] && [ "$2" = -c ] || exit 9; '
              f's=$(printf %s "$3" | sed "s#/app#{app}#g"); shift 3; a=$1; [ "$a" = /app ] && a={app}; [ $# -gt 0 ] && shift; exec bash -c "$s" "$a" "$@";; esac\n')
    r = subprocess.run(["bash", str(repo / "deploy" / "ausrollprobe.sh"), str(repo), "b"], capture_output=True, text=True,
                       env={**os.environ, "PATH": programme(str(werk / "bin"), docker=docker) + os.pathsep + os.environ["PATH"]})
    assert not (repo / "AUSGEFUEHRT").exists() and not (app / "AUSGEFUEHRT").exists(), ("ein Dateiname wurde als Befehl ausgeführt", r.stdout, r.stderr[-300:])



# Bestandsaudit 20.12.2026 über d66bcd0: je Befund eine Prüfung «baNN», rot auf d66bcd0, grün nach dem Fix seiner Klasse.
# Klasse A: Sammler und GitHub-Antworten. Ein Fehler eines Repos oder Commits trifft nur dieses Repo, nie den Lauf.

def ba_welt(welt, liste=None, kopf=None, protokoll=None):
    """welt_fakes mit Eingriffen: `liste(pfad, eintraege)` ändert die Einträge einer Liste, `kopf(pfad, antwort)` eine Antwort von holen."""
    protokoll = [] if protokoll is None else protokoll
    alle, hol = welt_fakes(welt, protokoll)
    def alle_seiten(pfad, params=None, leer_bei_409=False):
        aus = list(alle(pfad, params, leer_bei_409))
        return iter(liste(pfad, aus) if liste else aus)
    def holen(pfad, params=None, leer_bei_409=False):
        antwort = hol(pfad, params, leer_bei_409)
        return kopf(pfad, antwort) if kopf else antwort
    return alle_seiten, holen


def ba_lauf(welt, **eingriffe):
    """Ein Sammellauf gegen ba_welt; liefert die Ausnahme des Laufs oder None."""
    from app import github, sammler
    alt = github.alle_seiten, github.holen
    github.alle_seiten, github.holen = ba_welt(welt, **eingriffe)
    try:
        sammler.main()
    except BaseException as e:   # noqa: BLE001, GitHubFehler ist SystemExit
        return e
    finally:
        github.alle_seiten, github.holen = alt
    return None


def ba_antwort(body, code=200, kopf=None):
    """Eine Antwort von urlopen: mit code 200 ein Kontext mit read(), sonst HTTPError."""
    import io
    import urllib.error
    from email.message import Message
    h = Message()
    for k, v in (kopf or {}).items():
        h[k] = v
    if code != 200:
        return urllib.error.HTTPError("https://api.github.com/x", code, "Fehler", h, io.BytesIO(body.encode()))
    class R(io.BytesIO):
        headers = h
        def __enter__(self): return self
        def __exit__(self, *a): return False
    return R(body.encode())


def ba_urlopen(antwort, gesehen=None):
    def urlopen(req, timeout=None):
        if gesehen is not None:
            gesehen.append(req)
        if isinstance(antwort, BaseException):
            raise antwort
        return antwort
    return urlopen


@pruefung("ba01", "Bestandsaudit 1: fehlt parents, gilt die Elternzahl als unbekannt, die gespeicherte bleibt")
def ba01():
    db, _ = umgebung()
    jetzt = datetime.now(timezone.utc)
    welt = {"o/a": {"id": 1, "branch": "main", "commits": [("m1", iso(jetzt - timedelta(days=2))), ("n1", iso(jetzt - timedelta(days=1)))]}}
    ohne_parents = lambda pfad, aus: [{k: v for k, v in x.items() if k != "parents"} for x in aus] if pfad.endswith("/commits") else aus
    with db.verbinden(schreibend=True) as c:
        c.execute("INSERT INTO commits (sha, repo, zeitstempel_utc, autor_adresse, eltern) VALUES ('m1', 'o/a', ?, 'dev@example.org', 2)", (iso(jetzt - timedelta(days=2)),))
    assert ba_lauf(welt, liste=ohne_parents) is None
    with db.verbinden() as c:
        eltern = dict(c.execute("SELECT sha, eltern FROM commits"))
    assert eltern == {"m1": 2, "n1": 1}, ("die gespeicherte bleibt, die unbekannte kommt aus dem Commit-Detail", eltern)


@pruefung("ba02", "Bestandsaudit 2: ein Repo ohne pushed_at und language beendet den Lauf nicht, die übrigen Repos laden weiter")
def ba02():
    db, _ = umgebung()
    jetzt = datetime.now(timezone.utc)
    welt = {"o/a": {"id": 1, "branch": "main", "commits": [("a1", iso(jetzt - timedelta(days=1)))]},
            "o/b": {"id": 2, "branch": "main", "commits": [("b1", iso(jetzt - timedelta(days=1)))]}}
    ohne = lambda pfad, aus: [{k: v for k, v in r.items() if not (r["full_name"] == "o/a" and k in ("pushed_at", "language"))} for r in aus] if pfad == "user/repos" else aus
    e = ba_lauf(welt, liste=ohne)
    assert e is None, repr(e)
    with db.verbinden() as c:
        assert {r[0] for r in c.execute("SELECT sha FROM commits")} == {"a1", "b1"}
        assert c.execute("SELECT COUNT(*) FROM laeufe").fetchone()[0] == 1


@pruefung("ba03", "Bestandsaudit 3: ein Zweigkopf mit author in falscher Form trifft nur sein Repo als Teilerfolg, der Lauf geht weiter")
def ba03():
    db, _ = umgebung()
    jetzt = datetime.now(timezone.utc)
    welt = {"o/a": {"id": 1, "branch": "main", "commits": [("a1", iso(jetzt - timedelta(days=1)))], "zweige": ["wip"]},
            "o/b": {"id": 2, "branch": "main", "commits": [("b1", iso(jetzt - timedelta(days=1)))], "zweige": ["neu"]}}
    def kaputt(pfad, antwort):
        if pfad == "repos/o/a/commits/ka":
            return {"sha": "ka", "commit": {"author": "kaputt"}}, {}
        return antwort
    koepfe = lambda pfad, aus: [{**z, "commit": {"sha": "k" + pfad.split("/")[2]}} for z in aus] if pfad.endswith("/branches") else aus
    e = ba_lauf(welt, kopf=kaputt, liste=koepfe)
    assert e is None, repr(e)
    with db.verbinden() as c:
        fehler = dict(c.execute("SELECT repo, fehler FROM repos"))
        zweige = [r[0] for r in c.execute("SELECT repo FROM zweige")]
        teil = c.execute("SELECT teilweise FROM laeufe").fetchone()[0]
    assert fehler["o/a"] and not fehler["o/b"] and zweige == ["o/b"] and teil == 1, (fehler, zweige, teil)


@pruefung("ba34", "Bestandsaudit 34: ungültiges JSON in einer Antwort ist ein Fehler des Repos, nie ein Abbruch des Laufs")
def ba34():
    umgebung(GITHUB_TOKEN="t-erfunden")
    from app import github
    import urllib.request
    alt = urllib.request.urlopen
    urllib.request.urlopen = ba_urlopen(ba_antwort("{kaputt"))
    try:
        github.holen("repos/o/a/commits")
        raise AssertionError("ungültiges JSON ging durch")
    except github.GitHubFehler as e:
        assert e.global_ is False and e.status == 200, (e, e.global_, e.status)
    finally:
        urllib.request.urlopen = alt


@pruefung("ba04", "Bestandsaudit 4: Zeitstempel nach UTC mit Z; leer oder ungültig heisst Commit übersprungen, Repo teilweise mit Lücke (NB3)")
def ba04():
    db, _ = umgebung()
    jetzt = datetime.now(timezone.utc)
    t = (jetzt - timedelta(days=1)).replace(microsecond=0)
    welt = {"o/a": {"id": 1, "branch": "main", "commits": [("a1", t.astimezone(timezone(timedelta(hours=2))).isoformat()), ("a2", "")]},
            "o/b": {"id": 2, "branch": "main", "commits": [("b1", iso(t))]}}
    assert ba_lauf(welt) is None
    with db.verbinden() as c:
        zeit = dict(c.execute("SELECT sha, zeitstempel_utc FROM commits"))
        stand = {r[0]: r[1:] for r in c.execute("SELECT repo, abgerufen_utc, luecke FROM repos")}
        teil = c.execute("SELECT teilweise FROM laeufe").fetchone()[0]
    assert zeit == {"a1": iso(t), "b1": iso(t)}, zeit
    # seit NB3 hält der übersprungene Commit den Abrufstand nicht fest: er steht als Lücke in der Repozeile, das Repo ist teilweise gelesen
    assert stand["o/a"][0] and json.loads(stand["o/a"][1]) == ["a2"] and stand["o/b"][0] and not stand["o/b"][1] and teil == 1, (stand, teil)


@pruefung("ba05", "Bestandsaudit 5: Actions-Ergebnis ausdrücklich zugeordnet, alles andere und eine leere Liste bei total_count über 0 nicht gemessen")
def ba05():
    db, _ = umgebung()
    from app import sammler
    jetzt = datetime.now(timezone.utc)
    welt = {n: {"id": i, "branch": "main", "commits": [(n[-1] + "1", iso(jetzt - timedelta(days=1)))]} for i, n in enumerate(("o/a", "o/b", "o/c", "o/d"), 1)}
    antworten = {"o/a": {"total_count": 1, "workflow_runs": [{"name": "CI", "conclusion": "cancelled", "updated_at": iso(jetzt)}]},
                 "o/b": {"total_count": 1, "workflow_runs": [{"name": "CI", "conclusion": "neutral", "updated_at": iso(jetzt)}]},
                 "o/c": {"total_count": 4, "workflow_runs": []},
                 "o/d": {"total_count": 1, "workflow_runs": [{"name": "CI", "conclusion": "startup_failure", "updated_at": iso(jetzt)}]}}
    lauf = lambda pfad, a: (antworten["/".join(pfad.split("/")[1:3])], {}) if "/actions/" in pfad else a
    assert ba_lauf(welt, kopf=lauf) is None
    with db.verbinden() as c:
        p = {r[0]: r[1:] for r in c.execute("SELECT repo, ci, ci_fehler FROM pruefungen")}
    assert p["o/a"][0] == "unbekannt" and "cancelled" in p["o/a"][1], p
    assert p["o/b"] == ("ok", None) and p["o/d"] == ("fehlgeschlagen", None), p
    assert p["o/c"][0] == "unbekannt" and "4" in p["o/c"][1], p


@pruefung("ba10", "Bestandsaudit 10: ein fehlgeschlagener Lauf ohne updated_at bleibt Befund")
def ba10():
    db, web = umgebung()
    with db.verbinden(schreibend=True) as c:
        repo_zeile(c, "o/a")
        c.execute("INSERT INTO pruefungen (repo, ci, ci_workflow, ci_utc, sicherheit, gesehen) VALUES ('o/a', 'fehlgeschlagen', 'CI', NULL, 'ok', ?)", (iso(datetime.now(timezone.utc)),))
    with db.verbinden() as c:
        k = web.projekte(c, datetime.now(web.TZ).date(), datetime.now(web.TZ))[0]
    assert k["ci"] and k["ci"]["workflow"] == "CI", k["ci"]


@pruefung("ba06", "Bestandsaudit 6: Summe und Messzeit der Warnungen nur mit vollständigen Details, sonst alter Stand und wahrer Fehlertext")
def ba06():
    db, _ = umgebung()
    jetzt = datetime.now(timezone.utc)
    welt = {"o/a": {"id": 1, "branch": "main", "commits": [("a1", iso(jetzt - timedelta(days=1)))]}}
    gut = {"number": 1, "security_advisory": {"severity": "low", "summary": "s"}, "dependency": {"package": {"name": "p", "ecosystem": "npm"}, "scope": "runtime"}}
    warnungen = [[gut]]
    lauf = lambda pfad, a: (warnungen[0], {}) if "/dependabot/" in pfad else a
    assert ba_lauf(welt, kopf=lauf) is None
    with db.verbinden() as c:
        vorher = c.execute("SELECT warnungen, sicher_gemessen FROM pruefungen").fetchone()[:]
    warnungen[0] = [gut, {"number": 2, "security_advisory": {"severity": "high"}, "dependency": "kaputt"}]
    from app import sammler
    sammler.jetzt = lambda: "2099-01-01T00:00:00Z"   # ein zweiter Lauf mit anderem Stempel
    assert ba_lauf(welt, kopf=lauf) is None
    with db.verbinden() as c:
        nachher = c.execute("SELECT warnungen, sicher_gemessen, sicher_fehler FROM pruefungen").fetchone()[:]
        n = c.execute("SELECT COUNT(*) FROM warnungen").fetchone()[0]
    assert nachher[:2] == vorher and n == 1 and nachher[2] and "AttributeError" in nachher[2], (vorher, nachher, n)


@pruefung("ba63", "Bestandsaudit 63: Warnung ohne scope und ohne Fix-Angabe zeigt Laufzeit unbekannt und kein «noch ohne Fix»")
def ba63():
    db, web = umgebung()
    jetzt = datetime.now(timezone.utc)
    with db.verbinden(schreibend=True) as c:
        repo_zeile(c, "o/a")
        c.execute("INSERT INTO pruefungen (repo, ci, sicherheit, warnungen, warn_stufe, gesehen) VALUES ('o/a', 'keine', 'ok', 1, 'high', ?)", (iso(jetzt),))
        c.execute("INSERT INTO warnungen (repo, nummer, paket, stufe, behoben, url, scope) VALUES ('o/a', 1, 'paket-x', 'high', NULL, 'https://github.com/o/a/security/dependabot/1', NULL)")
    h = web.seite(handlung=frozenset({"warn:o/a"}))
    teil = h[h.index('id="handlung"'):]
    assert "Laufzeit unbekannt" in teil and "noch ohne Fix" not in h and "zur Laufzeit" not in h, teil[:1500]


@pruefung("ba35", "Bestandsaudit 35: 409 ist nur leeres Repo, wenn die Antwort das leere Repo nennt")
def ba35():
    umgebung(GITHUB_TOKEN="t-erfunden")
    from app import github
    import urllib.request
    alt = urllib.request.urlopen
    try:
        urllib.request.urlopen = ba_urlopen(ba_antwort('{"message": "Git Repository is empty."}', 409))
        assert github.holen("repos/o/a/commits", leer_bei_409=True)[0] == []
        urllib.request.urlopen = ba_urlopen(ba_antwort('{"message": "Conflict"}', 409))
        try:
            github.holen("repos/o/a/commits", leer_bei_409=True)
            raise AssertionError("409 ohne leeres Repo galt als leer")
        except github.GitHubFehler as e:
            assert e.status == 409 and not e.global_, e
    finally:
        urllib.request.urlopen = alt


@pruefung("ba36", "Bestandsaudit 36: ein leerer oder ungültiger Ablaufkopf ersetzt kein bekanntes Datum; eine nicht neu geschriebene token.json oder fassung.json heisst nicht gemessen")
def ba36():
    db, _ = umgebung(GITPULS_VERSION="2.10.0")
    from app import github, sammler, web
    sammler.TOKEN.write_text(json.dumps({"ablauf": "2027-10-12 22:00:00 UTC", "gemessen": "2026-12-01T00:00:00Z"}))
    alt = github.holen
    for wert in ("", "kaputt"):
        github.holen = lambda pfad, params=None, leer_bei_409=False: ({"resources": {}}, {"github-authentication-token-expiration": wert})
        try:
            sammler.token_messen()
        finally:
            github.holen = alt
        assert json.loads(sammler.TOKEN.read_text())["ablauf"] == "2027-10-12 22:00:00 UTC", (wert, sammler.TOKEN.read_text())
    # die Dateien stammen aus einem Lauf vor dem letzten: dieser Lauf schrieb sie nicht
    sammler.FASSUNG.write_text(json.dumps({"neueste": "2.10.0", "gemessen": "2026-12-01T00:00:00Z"}))
    with db.verbinden(schreibend=True) as c:
        c.execute("INSERT INTO laeufe (gestartet_utc, beendet_utc, neu, teilweise) VALUES ('2026-12-19T10:00:00Z', '2026-12-19T10:01:00Z', 0, 0)")
    h = web.seite()
    assert "Ablauf des Tokens nicht lesbar" in h and "token.json" in h[h.index('id="handlung"'):], h[h.index('id="handlung"'):][:800]
    fuss = h[h.index('class="fusszeile"'):]
    assert "neueste Fassung nicht gemessen" in fuss, fuss


@pruefung("ba57", "Bestandsaudit 57: das Nachladen zählt geladen, nicht verfügbar und offen getrennt")
def ba57():
    db, _ = umgebung()
    from app import github, sammler
    jetzt = datetime.now(timezone.utc)
    with db.verbinden(schreibend=True) as c:
        for sha in ("g1", "n1"):
            c.execute("INSERT INTO commits (sha, repo, zeitstempel_utc, autor_adresse) VALUES (?, 'o/a', ?, 'dev@example.org')", (sha, iso(jetzt - timedelta(days=1))))
    def holen(pfad, params=None, leer_bei_409=False):
        if pfad.endswith("/n1"):
            raise nicht_da(pfad)
        return {"files": [{"filename": "a.py", "additions": 1, "deletions": 0}], "parents": [{}]}, {}
    alt, github.holen = github.holen, holen
    try:
        with db.verbinden(schreibend=True) as c:
            r = sammler.zeilen_nachladen(c, jetzt_=jetzt)
    finally:
        github.holen = alt
    assert r[:3] == (1, 1, 0), r


@pruefung("ba61", "Bestandsaudit 61: negative Zeilenzahl oder leerer Pfad heisst Detail nicht verfügbar")
def ba61():
    db, _ = umgebung()
    from app import github, sammler
    jetzt = datetime.now(timezone.utc)
    with db.verbinden(schreibend=True) as c:
        for sha in ("m1", "p1"):
            c.execute("INSERT INTO commits (sha, repo, zeitstempel_utc, autor_adresse) VALUES (?, 'o/a', ?, 'dev@example.org')", (sha, iso(jetzt - timedelta(days=1))))
    dateien = {"m1": [{"filename": "a.py", "additions": -5, "deletions": 0}], "p1": [{"filename": "", "additions": 3, "deletions": 0}]}
    alt, github.holen = github.holen, lambda pfad, params=None, leer_bei_409=False: ({"files": dateien[pfad.rsplit("/", 1)[1]], "parents": [{}]}, {})
    try:
        with db.verbinden(schreibend=True) as c:
            sammler.zeilen_nachladen(c, jetzt_=jetzt)
    finally:
        github.holen = alt
    with db.verbinden() as c:
        z = dict(c.execute("SELECT sha, dateien_geladen FROM commits"))
        n = c.execute("SELECT COUNT(*) FROM commit_dateien").fetchone()[0]
        fehler = c.execute("SELECT COUNT(*) FROM repos WHERE fehler IS NOT NULL").fetchone()[0]
    assert z == {"m1": 0, "p1": 0} and n == 0 and fehler == 0, (z, n, fehler)


@pruefung("ba75", "Bestandsaudit 75: ein Wahrheitswert ist keine Repo-ID")
def ba75():
    db, _ = umgebung()
    jetzt = datetime.now(timezone.utc)
    welt = {"o/a": {"id": True, "branch": "main", "commits": [("a1", iso(jetzt - timedelta(days=1)))]}}
    from app import github
    e = ba_lauf(welt)
    assert isinstance(e, github.GitHubFehler), repr(e)
    with db.verbinden() as c:
        assert c.execute("SELECT COUNT(*) FROM repos").fetchone()[0] == 0


@pruefung("ba33", "Bestandsaudit 33: Authorization geht nie an einen anderen Host weiter (add_unredirected_header)")
def ba33():
    umgebung(GITHUB_TOKEN="t-erfunden")
    from app import github
    import urllib.request
    alt, gesehen = urllib.request.urlopen, []
    urllib.request.urlopen = ba_urlopen(ba_antwort("[]"), gesehen)
    try:
        github.holen("repos/o/a/commits")
    finally:
        urllib.request.urlopen = alt
    req = gesehen[0]
    assert "Authorization" in req.unredirected_hdrs and "Authorization" not in req.headers, (req.headers, req.unredirected_hdrs)



# Klasse B: Listen, Seiten und Entdoppeln.

@pruefung("ba07", "Bestandsaudit 7: Warnungen und Zweige über Seitengrenzen nach Schlüssel entdoppelt und feldweise zusammengeführt")
def ba07():
    db, _ = umgebung()
    jetzt = datetime.now(timezone.utc)
    welt = {"o/a": {"id": 1, "branch": "main", "commits": [("a1", iso(jetzt - timedelta(days=1)))], "zweige": ["wip"]}}
    w1 = {"number": 1, "security_advisory": {"severity": "high", "summary": None}, "dependency": {"package": {"name": "p"}, "scope": "runtime"}}
    w1b = {"number": 1, "security_advisory": {"severity": "high", "summary": "zweite Seite"}, "dependency": {"package": {"name": "p"}, "scope": "runtime"}}
    def holen(pfad, a):
        if "/dependabot/" in pfad:
            return ([w1], {"Link": '<https://api.github.com/x?after=2>; rel="next"'}) if not holen.zweite else ([w1b], {})
        return a
    holen.zweite = False
    from app import github
    echt = github.holen
    def holen_(pfad, params=None, leer_bei_409=False):
        holen.zweite = bool((params or {}).get("after"))
        return holen(pfad, echt(pfad, params, leer_bei_409))
    doppelt = lambda pfad, aus: [{**z, "commit": {"sha": "kwip"}} for z in aus + aus] if pfad.endswith("/branches") else aus
    alt = github.alle_seiten, github.holen
    github.alle_seiten, github.holen = ba_welt(welt, liste=doppelt)
    echt = github.holen
    github.holen = holen_
    from app import sammler
    try:
        sammler.main()
    finally:
        github.alle_seiten, github.holen = alt
    with db.verbinden() as c:
        w = c.execute("SELECT nummer, summary FROM warnungen").fetchall()
        z = c.execute("SELECT name FROM zweige").fetchall()
        n = c.execute("SELECT warnungen FROM pruefungen").fetchone()[0]
    assert [tuple(x) for x in w] == [(1, "zweite Seite")] and n == 1 and [x[0] for x in z] == ["wip"], (w, n, z)


@pruefung("ba31", "Bestandsaudit 31: die Repo-Liste nach ID entdoppelt, die Umbenennung idempotent, sie löscht nie eine eben verschobene Zeile")
def ba31():
    db, _ = umgebung()
    from app import sammler
    with db.verbinden(schreibend=True) as c:
        repo_zeile(c, "o/alt")
        c.execute("UPDATE repos SET id = 1, abgerufen_utc = '2026-12-01T00:00:00Z' WHERE repo = 'o/alt'")
        c.execute("INSERT INTO pruefungen (repo, ci, sicherheit, gesehen) VALUES ('o/alt', 'ok', 'ok', '2026-12-01T00:00:00Z')")
        sammler.umziehen(c, [("o/alt", "o/neu"), ("o/alt", "o/neu")])
        repos = [tuple(r) for r in c.execute("SELECT repo, abgerufen_utc FROM repos")]
        pruef = [r[0] for r in c.execute("SELECT repo FROM pruefungen")]
    assert repos == [("o/neu", "2026-12-01T00:00:00Z")] and pruef == ["o/neu"], (repos, pruef)
    gelesen = [{"id": 1, "full_name": "o/neu"}, {"id": 2, "full_name": "o/b"}, {"id": 1, "full_name": "o/neu", "language": "Go"}]
    assert sammler.entdoppeln(gelesen, "id") == [{"id": 1, "full_name": "o/neu", "language": "Go"}, {"id": 2, "full_name": "o/b"}]


@pruefung("ba08", "Bestandsaudit 8: Folgeseiten eines Abrufs ab since stehen auf dem Anker der ersten Seite, nie auf einer verschobenen Liste")
def ba08():
    db, _ = umgebung()
    from app import github, sammler
    jetzt = datetime.now(timezone.utc)
    commits = [(f"c{i:03d}", iso(jetzt - timedelta(minutes=i + 1))) for i in range(150)]
    with db.verbinden(schreibend=True) as c:
        repo_zeile(c, "o/a")
        c.execute("UPDATE repos SET id = 1, abgerufen_utc = ?, abruf_branch = 'main' WHERE repo = 'o/a'", (iso(jetzt - timedelta(days=1)),))
    _, hol = welt_fakes({"o/a": {"id": 1, "branch": "main", "commits": commits}}, [])
    def holen(pfad, params=None, leer_bei_409=False):
        params = params or {}
        if pfad == "user/repos":
            return [{"full_name": "o/a", "id": 1, "archived": False, "pushed_at": iso(jetzt), "default_branch": "main", "language": "Python",
                     "html_url": "https://github.com/o/a"}], {}
        if pfad.endswith("/branches"):
            return [], {}
        if pfad == "repos/o/a/commits":
            seite = params.get("page", 1)
            # zwischen Seite 1 und 2 verschwinden die fünf neuesten Commits (Force-Push): eine Liste ohne Anker rückt nach vorn
            cs = commits[5:] if seite > 1 and not params.get("sha") else commits
            if params.get("sha"):
                shas = [x for x, _ in cs]
                if params["sha"] not in shas:
                    raise nicht_da(pfad)
                cs = cs[shas.index(params["sha"]):]
            cs = [x for x in cs if x[1] >= params.get("since", "")]
            teil = cs[(seite - 1) * 100:seite * 100]
            weiter = {"Link": '<https://api.github.com/x>; rel="next"'} if seite * 100 < len(cs) else {}
            return [{"sha": x, "commit": {"author": {"date": d, "email": "dev@example.org"}, "message": "x"}, "author": None, "parents": [{}]}
                    for x, d in teil], weiter
        return hol(pfad, params, leer_bei_409)
    alt = github.holen
    github.holen = holen
    try:
        sammler.main()
    finally:
        github.holen = alt
    with db.verbinden() as c:
        n = c.execute("SELECT COUNT(*) FROM commits").fetchone()[0]
    assert n == 150, ("auf der verschobenen Folgeseite fehlten Commits", n)


@pruefung("ba55", "Bestandsaudit 55: eine volle Seite ohne next ist nicht die letzte, geblättert wird bis zu einer kürzeren Seite")
def ba55():
    umgebung()
    from app import github
    seiten = {1: [{"n": i} for i in range(100)], 2: [{"n": i} for i in range(100, 103)]}
    alt, github.holen = github.holen, lambda pfad, params=None, leer_bei_409=False: (seiten.get(params["page"], []), {})
    try:
        n = len(list(github.alle_seiten("repos/o/a/commits", {"per_page": 100})))
    finally:
        github.holen = alt
    assert n == 103, n


@pruefung("ba09", "Bestandsaudit 9: ein unterbrochener Erstimport zählt das Repo als teilweise, die Seite nennt den offenen Import")
def ba09():
    db, web = umgebung()
    from app import sammler
    jetzt = datetime.now(timezone.utc)
    welt = {"o/a": {"id": 1, "branch": "main", "commits": [(f"c{i:03d}", iso(jetzt - timedelta(minutes=i + 1))) for i in range(150)]}}
    sammler.IMPORT_ANTEIL = 0   # der Teil des Erstimports endet nach seiner ersten Seite
    assert ba_lauf(welt) is None
    with db.verbinden() as c:
        teil = c.execute("SELECT teilweise FROM laeufe").fetchone()[0]
        fehler = c.execute("SELECT fehler FROM repos").fetchone()[0]
    assert teil == 1 and fehler and "Erstimport" in fehler, (teil, fehler)
    h = web.seite()
    assert "Teilerfolg" in h and "Erstimport" in h[h.index('id="handlung"'):], h[h.index('id="handlung"'):][:600]


@pruefung("ba14", "Bestandsaudit 14: Adressen und Repo-Namen gehen auf beiden Seiten durch dieselbe Normalisierung, auch deploy.json gegen GitHub")
def ba14():
    db, web = umgebung(GITPULS_ADRESSEN=" Dev@Example.ORG ")
    jetzt = datetime.now(web.TZ)
    with db.verbinden(schreibend=True) as c:
        repo_zeile(c, "o/a")
        commit(c, "a1", "o/a", jetzt - timedelta(minutes=5), adresse="dev@EXAMPLE.org ")
    with db.verbinden() as c:
        assert len(web.fenster_commits(c, web.tag0(jetzt.date()), jetzt)) == 1, "Adresse in anderer Schreibung zählt"
    web.DEPLOY.write_text(json.dumps({"dienst": {"repo": "O/A", "tag": "abc1234", "origin_main": "def5678", "branch": "main", "hinter": 2, "bildrelevant": 2,
                                                 "commits": [], "gemessen": web.iso_utc()}}))
    with db.verbinden() as c:
        k = web.projekte(c, jetzt.date(), jetzt)[0]
    assert k["server_befund"], ("deploy.json nennt das Repo in anderer Schreibung", k["server"])



# Klasse C: Laufmarke, Knopf und Zustandsfolge.

def ba_knopf(web, code=1, vorher=None, beginn=None):
    """web.lauf() mit nachgebautem Unterprozess; `vorher` läuft im Unterprozess (etwa ein Timer, der die Marke übernimmt), `beginn` meldet er wie
    der Sammler nach seiner Schreibsperre (BL8)."""
    import subprocess as sp
    alt = web.subprocess.run
    def run(*a, **k):
        if vorher:
            vorher()
        return sp.CompletedProcess(a[0], code, stdout=(f"Beginn {beginn}\n" if beginn else "") + "gitpuls: Frist abgelaufen\n")
    web.subprocess.run = run
    try:
        web.lauf()
    finally:
        web.subprocess.run = alt


@pruefung("ba28", "Bestandsaudit 28: der Abschluss eines Knopflaufs schreibt die Laufmarke nur, wenn sie noch seinen Start trägt")
def ba28():
    _, web = umgebung()
    web.lauf_seit[0] = web.iso_utc(datetime.now(timezone.utc) - timedelta(seconds=10))
    timer = {"start": web.iso_utc(), "phase": "holt Repos", "fertig": None}   # ein Timer, der eben begann
    ba_knopf(web, 1, lambda: web.LAUF.write_text(json.dumps(timer)))
    assert json.loads(web.LAUF.read_text()) == timer, web.LAUF.read_text()
    # die eigene Marke ohne Abschluss bekommt ihn weiterhin
    web.lauf_seit[0] = "2026-12-20T11:00:00Z"
    ba_knopf(web, 1, lambda: web.LAUF.write_text(json.dumps({"start": "2026-12-20T11:00:00Z", "phase": "holt Repos"})), beginn="2026-12-20T11:00:00Z")
    l = json.loads(web.LAUF.read_text())
    assert l["start"] == "2026-12-20T11:00:00Z" and l["fertig"] and l["exit"] == 1, l


@pruefung("ba29", "Bestandsaudit 29: lauf_seit wird in jedem Fehlerpfad zurückgesetzt, auch bei Fehlern von Threadstart und stat")
def ba29():
    _, web = umgebung()
    class Faden:
        def __init__(self, *a, **k): pass
        def start(self): raise RuntimeError("can't start new thread")
    alt = web.threading.Thread
    web.threading.Thread = Faden
    try:
        code, _ = web.lauf_starten()
    except RuntimeError:
        code = None
    finally:
        web.threading.Thread = alt
    assert web.lauf_seit[0] is None, ("Threadstart", code, web.lauf_seit[0])
    class Kaputt:
        name = "lauf.json"
        def exists(self): return True
        def stat(self): raise PermissionError("stat verweigert")
        def read_text(self): raise PermissionError("lesen verweigert")
        def with_name(self, n): return Path(tempfile.mkdtemp()) / n
    echt, web.LAUF = web.LAUF, Kaputt()
    web.lauf_seit[0] = "2026-12-20T10:00:00Z"
    try:
        ba_knopf(web, 0)
    except Exception:   # noqa: BLE001
        pass
    finally:
        web.LAUF = echt
    assert web.lauf_seit[0] is None, ("stat", web.lauf_seit[0])


@pruefung("ba69", "Bestandsaudit 69: die Antwort 202 nennt immer den Startzeitpunkt")
def ba69():
    _, web = umgebung()
    class Sofort:
        def __init__(self, target=None, daemon=None): self.target = target
        def start(self): self.target()
    alt = web.threading.Thread, web.lauf
    web.threading.Thread, web.lauf = Sofort, lambda: web.lauf_seit.__setitem__(0, None)
    try:
        code, antwort = web.lauf_starten()
    finally:
        web.threading.Thread, web.lauf = alt
    assert code == 202 and isinstance(antwort.get("gestartet"), str) and antwort["gestartet"], (code, antwort)


@pruefung("ba37", "Bestandsaudit 37: eine unlesbare oder unvollständige lauf.json heisst nicht gemessen, nie bereit; ein Start erst nach der Frist seit ihrer Änderung")
def ba37():
    _, web = umgebung()
    class Still:
        def __init__(self, *a, **k): pass
        def start(self): pass
    for inhalt in ("{kaputt", "{}", json.dumps({"phase": "holt Repos"})):
        web.LAUF.write_text(inhalt)
        s = web.lauf_status()
        assert s["zustand"] != "bereit" and s["fehler"] and s["sperre_s"] > 0, (inhalt, s)
        code, _ = web.lauf_starten()
        assert code == 429, (inhalt, code)
        alt_ = web.db.jetzt().timestamp() - web.db.LAUFFRIST_S - 5
        os.utime(web.LAUF, (alt_, alt_))
        alt, web.threading.Thread = web.threading.Thread, Still
        try:
            code, _ = web.lauf_starten()
        finally:
            web.threading.Thread = alt
            web.lauf_seit[0] = None
        assert code == 202, (inhalt, code)


BA_HARNISCH = r"""
var schritte=JSON.parse(process.argv[1]),offen=[],warten=[],klick=null,neu=0;
var klassen={},kn={disabled:false,classList:{add:function(k){klassen[k]=1;},remove:function(k){delete klassen[k];},contains:function(k){return !!klassen[k];}},
  addEventListener:function(e,f){klick=f;}};
var info={textContent:''},wurzel={lang:'en'},location={reload:function(){neu++;},hash:''};
var T={laeuft:'running since {uhr}',sperre:'Refresh in {n} s',fehler:'Error: ',startet:'starting',kein_lauf:'',gescheitert:'Last run failed: ',ungemessen:'Run status not measured: ',locale:'en-US',zone:'Europe/Zurich'};
var document={hidden:false,getElementById:function(id){return id==='lauf'?kn:info;},addEventListener:function(){}};
function fetch(u,o){return new Promise(function(r){offen.push({u:u,post:!!(o&&o.method),r:function(j,st){r({status:st||200,json:function(){return Promise.resolve(j);}});}});});}
function setTimeout(f){warten.push(f);}
function setInterval(){return 1;}
function clearInterval(){}
SKRIPT
(async function(){
  var still=function(){return new Promise(function(r){setImmediate(r);});};
  for(var s of schritte){
    if(s[0]==='klick')klick();
    else if(s[0]==='takt'){var f=warten.shift();if(f)f();}
    else{var i=offen.findIndex(function(x){return s[0]==='post'?x.post:!x.post&&x.u.indexOf('/lauf/status')===0;});
      if(s[2]==='letzte')i=offen.map(function(x){return !x.post;}).lastIndexOf(true);
      var x=offen.splice(i,1)[0];x.r(s[1],s[3]);}
    for(var k=0;k<5;k++)await still();
  }
  console.log(JSON.stringify({info:info.textContent,laeuft:kn.classList.contains('laeuft')}));
})();
"""


def ba_skript(web, von, bis_zeile):
    sk = web.skript()
    a = sk.index(von)
    return sk[a:sk.index("\n", sk.index(bis_zeile, a))]


@pruefung("ba38", "Bestandsaudit 38: eine ältere Antwort von /lauf/status zeichnet nie über eine neuere")
def ba38():
    import shutil
    _, web = umgebung()
    knopf = ba_skript(web, "var kn=document.getElementById('lauf')", "status().then(function(s){if(s.zustand==='laeuft'")
    laeuft = {"zustand": "laeuft", "phase": "Commits", "start": "2026-12-20T10:00:00Z", "fertig": None, "exit": None, "fehler": None, "sperre_s": 0}
    alt = {"zustand": "bereit", "phase": None, "start": "2026-12-20T09:00:00Z", "fertig": "2026-12-20T09:01:00Z", "exit": 1, "fehler": "alter Fehler", "sperre_s": 0}
    # Seite lädt (Status 1 offen), Klick, 202, das Pollen fragt (Status 2) und erhält «läuft»; danach kommt die ältere Antwort 1 an
    schritte = [["klick"], ["post", {"gestartet": "2026-12-20T10:00:00Z"}, None, 202], ["takt"], ["status", laeuft, "letzte"], ["status", alt]]
    r = subprocess.run([shutil.which("node"), "-e", BA_HARNISCH.replace("SKRIPT", knopf), json.dumps(schritte)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr[-600:]
    e = json.loads(r.stdout)
    assert e["laeuft"] and e["info"].startswith("running since") and "alter Fehler" not in e["info"], e


@pruefung("ba66", "Bestandsaudit 66: ein ungültiger Anker in der Adresse wird übergangen, das Seitenskript läuft weiter")
def ba66():
    import shutil
    _, web = umgebung()
    teil = ba_skript(web, "// Sprung auf einen Eintrag im Handlungsbedarf", "if(location.hash.indexOf('#p-')===0)")
    js = ("var location={hash:process.argv[1]};var document={getElementById:function(){return null;},querySelectorAll:function(){return [];}};"
          "function oeffne(id){}\n" + teil + "\nconsole.log('weiter');")
    for anker in ("#p-%E0%A4%A", "#hb-%zz"):
        r = subprocess.run([shutil.which("node"), "-e", js, anker], capture_output=True, text=True, timeout=30)
        assert r.returncode == 0 and r.stdout.strip() == "weiter", (anker, [z for z in r.stderr.splitlines() if "Error" in z][:1])


@pruefung("ba22", "Bestandsaudit 22: Zeitspannen aus lauf.json: die Restsperre aufgerundet, Zukunft und Ende vor Start heissen unbekannt")
def ba22():
    _, web = umgebung(GITPULS_JETZT="2026-12-20T10:00:30.500000+00:00")
    web.LAUF.write_text(json.dumps({"start": "2026-12-20T09:59:50Z", "fertig": "2026-12-20T10:00:00Z", "exit": 0}))
    assert web.lauf_status()["sperre_s"] == 30, web.lauf_status()
    for l in ({"start": "2026-12-20T09:59:50Z", "fertig": "2026-12-20T10:05:00Z", "exit": 0},
              {"start": "2026-12-20T10:00:10Z", "fertig": "2026-12-20T10:00:00Z", "exit": 0}):
        web.LAUF.write_text(json.dumps(l))
        s = web.lauf_status()
        assert s["zustand"] != "bereit" and s["fehler"], (l, s)


@pruefung("ba77", "Bestandsaudit 77: die Alterswarnung des Serverstands greift über SERVER_ALT_S, ein Stand aus der Zukunft heisst Alter unbekannt")
def ba77():
    _, web = umgebung()
    jetzt = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)
    h = web.server_stand_block({"erhoben_utc": iso(jetzt - timedelta(seconds=web.SERVER_ALT_S + 59))}, jetzt)
    assert "glut" in h, ("15 Min. 59 s ist älter als 15 Minuten", h)
    h = web.server_stand_block({"erhoben_utc": iso(jetzt + timedelta(minutes=3))}, jetzt)
    assert "-3" not in h and "−3" not in h and "unbekannt" in h, h


@pruefung("ba30", "Bestandsaudit 30: Spalte dateien_versuche und Datenkorrektur in einer Transaktion, idempotent; ein Abbruch dazwischen verliert nichts")
def ba30():
    import sqlite3
    pfad = os.path.join(tempfile.mkdtemp(), "alt.db")
    c = sqlite3.connect(pfad)
    c.execute("CREATE TABLE commits (sha TEXT PRIMARY KEY, repo TEXT NOT NULL, zeitstempel_utc TEXT NOT NULL, autor_adresse TEXT NOT NULL, "
              "autor_login TEXT, betreff TEXT, eltern INTEGER, dateien_geladen INTEGER) WITHOUT ROWID")
    c.execute("INSERT INTO commits VALUES ('a', 'o/a', '2026-09-01T00:00:00Z', 'dev@example.org', NULL, 'x', 1, 1)")
    c.execute("CREATE TRIGGER abbruch BEFORE UPDATE ON commits BEGIN SELECT RAISE(ABORT, 'Abbruch zwischen Spalte und Korrektur'); END")
    c.execute("PRAGMA user_version = 1")
    c.commit(); c.close()
    os.environ.update({"GITPULS_DB": pfad, "GITPULS_ADRESSEN": "dev@example.org", "TZ": "Europe/Zurich"})
    from app import db   # ohne umgebung(): sie verbindet schon selbst
    try:
        db.verbinden(schreibend=True).close()
        raise AssertionError("der Abbruch kam nicht")
    except sqlite3.DatabaseError as e:
        assert "Abbruch" in str(e), e
    import gc
    gc.collect()   # eine Verbindung, die verbinden() beim Abbruch offen liess, fällt hier
    c = sqlite3.connect(pfad)
    spalten = {r[1] for r in c.execute("PRAGMA table_info(commits)")}
    c.execute("DROP TRIGGER abbruch"); c.commit(); c.close()
    assert "dateien_versuche" not in spalten, ("die Spalte blieb ohne Korrektur", spalten)
    for _ in range(2):   # idempotent
        db.verbinden(schreibend=True).close()
    c = sqlite3.connect(pfad)
    assert c.execute("SELECT dateien_geladen FROM commits WHERE sha = 'a'").fetchone()[0] is None



# Klasse D: Fenster und Zählmengen.

def ba_server(web, **zustand):
    """server.json aus dem Beispiel, frisch, mit geändertem Zustand; liefert das Objekt."""
    s = beispiel()
    s["erhoben_utc"] = web.iso_utc()
    s["zustand"].update(zustand)
    web.SERVER.write_text(json.dumps(s))
    return s


@pruefung("ba13", "Bestandsaudit 13: die Obergrenze eines Fensters rechnet in UTC, auch in der zweiten 02-Uhr-Stunde")
def ba13():
    _, web = umgebung()
    from zoneinfo import ZoneInfo
    jetzt = datetime(2026, 10, 25, 2, 30, 15, 500000, tzinfo=ZoneInfo("Europe/Zurich"), fold=1)   # zweite 02-Uhr-Stunde, 01:30:15.5Z
    assert web.obergrenze(jetzt) == "2026-10-25T01:30:16Z", web.obergrenze(jetzt)


@pruefung("ba48", "Bestandsaudit 48: alle Blöcke einer Antwort lesen in einer Lesetransaktion")
def ba48():
    db, web = umgebung()
    gesehen = []
    echt = web.lage_block
    web.lage_block = lambda c, *a: gesehen.append(c.in_transaction) or echt(c, *a)
    web.seite()
    assert gesehen == [True], gesehen


@pruefung("ba70", "Bestandsaudit 70: der Hilfetext des Rückblicks zählt keine Zukunftscommits")
def ba70():
    db, web = umgebung()
    jetzt = datetime.now(web.TZ)
    with db.verbinden(schreibend=True) as c:
        repo_zeile(c, "o/a")
        commit(c, "a1", "o/a", jetzt - timedelta(days=1))
        c.execute("INSERT INTO commits (sha, repo, zeitstempel_utc, autor_adresse, eltern) VALUES ('z1', 'o/a', ?, 'dev@example.org', NULL)", (iso(jetzt + timedelta(days=2)),))
    with db.verbinden() as c:
        rb = web.rueckblick_block(c, jetzt.date(), jetzt, "30")
    assert "ohne Elternzahl" not in rb, rb[:300]


@pruefung("ba49", "Bestandsaudit 49: jede zählende Abfrage über commits in app/web.py endet bei jetzt")
def ba49():
    quelle = (WURZEL / "app" / "web.py").read_text()
    ohne = [m.group(0)[:120] for m in re.finditer(r'(?s)SELECT[^"]*?FROM commits WHERE.*?(?:\)|")\s*(?:,|\n)', quelle)
            if "IN_ADRESSEN" in m.group(0) and "zeitstempel_utc <" not in m.group(0)]
    assert not ohne, ohne


@pruefung("ba74", "Bestandsaudit 74: app/abfragen.sql zählt weder Merges noch Zukunftscommits, die Gegenprobe trägt eine Elternzahl")
def ba74():
    db, _ = umgebung()
    jetzt = datetime.now(timezone.utc)
    with db.verbinden(schreibend=True) as c:
        commit(c, "a1", "o/a", jetzt - timedelta(days=1))
        c.execute("INSERT INTO commits (sha, repo, zeitstempel_utc, autor_adresse, eltern) VALUES ('m1', 'o/a', ?, 'dev@example.org', 2)", (iso(jetzt - timedelta(days=1)),))
        c.execute("INSERT INTO commits (sha, repo, zeitstempel_utc, autor_adresse, eltern) VALUES ('z1', 'o/a', ?, 'dev@example.org', 1)", (iso(jetzt + timedelta(days=1)),))
    abfragen = [a.strip() for a in re.split(r";\s*\n", (WURZEL / "app" / "abfragen.sql").read_text()) if "SELECT" in a]
    with db.verbinden() as c:
        for a in abfragen:
            a = "\n".join(z for z in a.splitlines() if not z.strip().startswith("--"))
            werte = {"seit": iso(jetzt - timedelta(days=400)), "jetzt": iso(jetzt), "a1": "dev@example.org", "a2": "", "a3": ""}
            n = sum(r[1] for r in c.execute(a, werte))
            assert n == 1, (a[:160], n)
    assert "eltern" in (WURZEL / "tests" / "gegenprobe.py").read_text().split("def befuellen", 1)[1].split("def roh", 1)[0], "die Testdaten der Gegenprobe tragen eine Elternzahl"


@pruefung("ba12", "Bestandsaudit 12: der Lagesatz rechnet aus derselben Menge wie Ring und Kacheln, der Heute-Link nur mit Ziel")
def ba12():
    db, web = umgebung()
    # feste Uhr am Mittag: mit der echten Uhr fielen die Commits von «vor 30 Minuten» zwischen 00:00 und 00:30 auf gestern
    jetzt = datetime.now(web.TZ).replace(hour=12, minute=0, second=0, microsecond=0)
    os.environ["GITPULS_JETZT"] = jetzt.isoformat()
    alt = iso(datetime.now(timezone.utc) - timedelta(days=3))
    with db.verbinden(schreibend=True) as c:
        repo_zeile(c, "o/sichtbar")
        repo_zeile(c, "o/weg", gesehen=alt)   # aus der Karenz gefallen, seine Commits zählen in Kacheln und Ring weiter
        commit(c, "s1", "o/sichtbar", jetzt - timedelta(minutes=30))   # repo_zeile legt die Laufzeile an, die Karenz rechnet gegen sie
        for i in range(3):
            commit(c, f"w{i}", "o/weg", jetzt - timedelta(minutes=10 + i))
    h = web.seite()
    lage = h[h.index('<div class="lage">'):h.index('<div class="tiles3">')]
    assert "am meisten weg" in lage, lage[:400]
    assert 'href="#p-o_2f_weg"' not in h and 'id="p-o_2f_sichtbar"' in h and 'href="#p-o_2f_sichtbar"' in h, "Heute-Link nur mit Projektzeile"


@pruefung("ba71", "Bestandsaudit 71: Lagesatz und Kopfzahl aus derselben Rechnung, samt Token und Messlücken")
def ba71():
    db, web = umgebung()
    with db.verbinden(schreibend=True) as c:
        repo_zeile(c, "o/a")
        c.execute("INSERT INTO pruefungen (repo, ci, sicherheit, gesehen, ci_gemessen, sicher_gemessen) VALUES ('o/a', 'keine', 'ok', 'x', 'x', 'x')")
    web.TOKEN.write_text("{kaputt")
    h = web.seite()
    lage = h[h.index('<div class="lage">'):h.index('<div class="tiles3">')]
    assert '<div class="n befunde"><b>1</b>' in lage and "Punkt mit Handlungsbedarf" in lage, lage[:1500]


@pruefung("ba72", "Bestandsaudit 72: der Zweig, hinter dem ein Dienst läuft, kommt aus einer Quelle")
def ba72():
    db, web = umgebung()
    with db.verbinden(schreibend=True) as c:
        repo_zeile(c, "o/a", branch="main")
    web.DEPLOY.write_text(json.dumps({"dienst": {"repo": "o/a", "tag": "abc1234", "origin_main": "def5678", "branch": "trunk", "hinter": 2, "bildrelevant": 2,
                                                 "commits": [], "gemessen": web.iso_utc()}}))
    h = web.seite()
    hb = h[h.index('id="handlung"'):]
    assert "hinter trunk" in hb and "hinter main" not in hb, hb[:800]


@pruefung("ba11", "Bestandsaudit 11: Codezeilen mit nicht verfügbaren Details stehen als Teilsumme «x von y» in Kachel und Projekt")
def ba11():
    db, web = umgebung()
    # feste Uhr am Mittag: mit der echten Uhr fielen die Commits von «vor 30 Minuten» zwischen 00:00 und 00:30 auf gestern
    jetzt = datetime.now(web.TZ).replace(hour=12, minute=0, second=0, microsecond=0)
    os.environ["GITPULS_JETZT"] = jetzt.isoformat()
    with db.verbinden(schreibend=True) as c:
        repo_zeile(c, "o/a")
        commit(c, "a1", "o/a", jetzt - timedelta(minutes=20))
        commit(c, "a2", "o/a", jetzt - timedelta(minutes=10))
        c.execute("UPDATE commits SET dateien_geladen = 0 WHERE sha = 'a2'")
        c.execute("INSERT INTO commit_dateien (sha, pfad, plus, minus) VALUES ('a1', 'x.py', 5, 1)")
    h = web.seite()
    kacheln = h[h.index('<div class="tiles3">'):h.index('id="handlung"')]
    projekt = h[h.index('id="p-o_2f_a"'):]
    projekt = projekt[:projekt.index("</details>")]
    assert "1 von 2" in kacheln and "1 von 2" in projekt, (kacheln.count("1 von 2"), projekt.count("1 von 2"))


@pruefung("ba39", "Bestandsaudit 39: ein Repo ohne Prüfzeile ist nicht gemessen, nie «Kein Handlungsbedarf»")
def ba39():
    db, web = umgebung()
    with db.verbinden(schreibend=True) as c:
        repo_zeile(c, "o/a")
    h = web.seite()
    assert "Kein Handlungsbedarf" not in h and 'id="hb-messung-o_2f_a"' in h, h[h.index('<div class="n befunde">'):][:300]


@pruefung("ba21", "Bestandsaudit 21: ein Anteil über 100 % steht als «x von y» ohne Prozent, eine Paketanzahl, die keine Zahl ist, heisst nicht gemessen")
def ba21():
    db, web = umgebung()
    s = ba_server(web, pakete_upgradebar="viele")
    s["zustand"]["ram_belegt_bytes"] = s["maschine"]["ram_bytes"] * 2
    web.SERVER.write_text(json.dumps(s))
    h = web.seite()
    ram = h[h.index('<span class="mk">Arbeitsspeicher</span>'):]
    ram = ram[:ram.index("</div>")]
    pakete = h[h.index('<span class="mk">Pakete</span>'):]
    pakete = pakete[:pakete.index("</div>")]
    assert "200" not in ram and "%" not in ram and " von " in ram, ram
    assert "nicht gemessen" in pakete and "viele" not in pakete, pakete


@pruefung("ba47", "Bestandsaudit 47: ein Rückstand in Releases heisst Versionen, nicht Commits")
def ba47():
    db, web = umgebung()
    s = ba_server(web)
    eintrag = {"repo": s["dienste"][0]["repo"], "tag": "2.9.7", "origin_main": "v2.10.0", "branch": "v2.10.0", "hinter": 2, "bildrelevant": 2,
               "gleich": False, "neuer": "2.10.0", "commits": [], "gemessen": web.iso_utc()}
    s["dienste"][0]["deploy"] = eintrag
    web.SERVER.write_text(json.dumps(s))
    web.DEPLOY.write_text(json.dumps({s["dienste"][0]["name"]: eintrag}))
    h = web.seite()
    d = h[h.index('class="tile dienste"'):h.index('class="fuss"')]
    stand = d[d.index("Deploy-Stand"):][:300]
    assert "Commit" not in stand and "Version" in stand, stand


@pruefung("ba60", "Bestandsaudit 60: der Neustart nennt «seit» auch ohne Paketliste")
def ba60():
    db, web = umgebung()
    ba_server(web, neustart_noetig=True, neustart_pakete=None, neustart_seit_utc="2026-12-10T05:25:00Z")
    h = web.seite()
    z = h[h.index('<span class="mk">Neustart</span>'):][:300]
    assert "seit" in z and "Grund nicht gemeldet" in z, z



# Klasse E: Isolation und Escaping (harte Grenze «jeder Block rendert für sich»).

@pruefung("ba40", "Bestandsaudit 40: die Vorbereitung jeder Kachel liegt in ihrer Isolation, ein Fehler im Monatsfenster nimmt die übrigen Kacheln nicht mit")
def ba40():
    db, web = umgebung()
    jetzt = datetime.now(web.TZ)
    with db.verbinden(schreibend=True) as c:
        repo_zeile(c, "o/a")
        commit(c, "a1", "o/a", jetzt - timedelta(minutes=5))
    def kaputt(*a):
        raise ValueError("Monatsfenster kaputt")
    web.vormonat_fenster = kaputt
    h = web.seite()
    kacheln = h[h.index('<div class="tiles3">'):h.index('id="handlung"')]
    assert "Commits heute" in kacheln and "Commits letzte 7 Tage" in kacheln and kacheln.count("blockfehler") == 1, (kacheln.count("blockfehler"), kacheln[:600])


@pruefung("ba41", "Bestandsaudit 41: ein kaputtes Repo fällt allein weg, Lage, Handlungsbedarf und die übrigen Projektzeilen bleiben")
def ba41():
    db, web = umgebung()
    jetzt = datetime.now(web.TZ)
    with db.verbinden(schreibend=True) as c:
        for r in ("o/gut", "o/kaputt"):
            repo_zeile(c, r)
            c.execute("INSERT INTO pruefungen (repo, ci, sicherheit, gesehen, ci_gemessen, sicher_gemessen) VALUES (?, 'keine', 'ok', 'x', 'x', 'x')", (r,))
        commit(c, "g1", "o/gut", jetzt - timedelta(minutes=5))
        c.execute("INSERT INTO zweige (repo, name, ahead, behind, letzter_utc) VALUES ('o/kaputt', 'wip', 1, 0, 'kein Datum')")
    fehler = []
    h = web.seite(fehler=fehler)
    assert 'id="p-o_2f_gut"' in h and 'id="p-o_2f_kaputt"' not in h, "das kaputte Repo fällt allein weg"
    for teil in ("GitHub-Lage", "Handlungsbedarf", "Projekte"):
        assert teil not in fehler, (teil, fehler)
    assert any("o/kaputt" in f for f in fehler), ("der Ausfall bleibt sichtbar", fehler)


BOESE = "<x-boese>"


@pruefung("ba23", "Bestandsaudit 23: jede Ausgabe aus server.json, deploy.json und GitHub geht durch html.escape")
def ba23():
    db, web = umgebung()
    s = beispiel()
    s["erhoben_utc"] = web.iso_utc()
    s["maschine"]["vcores"] = BOESE
    s["zustand"].update(pakete_upgradebar=2, pakete_quellen={BOESE + ":stable": 2}, unattended_upgrades=True, neustart_pakete=[BOESE])
    s["firewall"] = {"art": BOESE, "ufw": None, "familien": {BOESE: {"INPUT": 3}}, "nicht_gemessen": [BOESE], "persistent": True, "wie_gespeichert": False,
                     "tabellen": {BOESE: {BOESE: False}}, "gespeichert_utc": None, "seit_neustart": False}
    d = s["dienste"][0]
    d["container"][0].update(status=BOESE, gesund=BOESE, neustarts=BOESE)
    d["timer"] = [{"unit": BOESE, "timer_aktiv": "active", "status": "inactive", "gestartet_utc": None, "letzter_utc": web.iso_utc(), "ergebnis": BOESE, "exit": BOESE,
                   "naechster_utc": None}]
    eintrag = {"repo": d["repo"], "tag": BOESE, "origin_main": BOESE, "branch": BOESE, "hinter": 1, "bildrelevant": 1, "gleich": False, "commits": [], "gemessen": web.iso_utc()}
    d["deploy"] = eintrag
    web.SERVER.write_text(json.dumps(s))
    web.DEPLOY.write_text(json.dumps({d["name"]: eintrag}))
    with db.verbinden(schreibend=True) as c:
        repo_zeile(c, d["repo"])
        c.execute("INSERT INTO pruefungen (repo, ci, ci_workflow, ci_utc, sicherheit, warnungen, warn_stufe, gesehen) VALUES (?, 'fehlgeschlagen', ?, NULL, 'ok', 1, ?, 'x')",
                  (d["repo"], BOESE, BOESE))
        c.execute("INSERT INTO warnungen (repo, nummer, paket, oekosystem, manifest, stufe, behoben, url, scope) VALUES (?, 1, ?, ?, ?, ?, ?, 'https://github.com/x', ?)",
                  (d["repo"], BOESE, BOESE, BOESE, BOESE, BOESE, BOESE))
    h = web.seite(handlung=frozenset({f"warn:{d['repo']}"}))
    stellen = [h[max(0, i - 120):i + 20] for i in range(len(h)) if h.startswith(BOESE, i)]
    assert not stellen, stellen[:4]


@pruefung("ba24", "Bestandsaudit 24: Links nur mit http oder https, sonst steht der Text da")
def ba24():
    db, web = umgebung()
    s = beispiel()
    s["erhoben_utc"] = web.iso_utc()
    s["dienste"][0]["link"] = "javascript:alert(1)"
    web.SERVER.write_text(json.dumps(s))
    with db.verbinden(schreibend=True) as c:
        repo_zeile(c, "o/a")
        c.execute("UPDATE repos SET html_url = 'javascript:alert(2)' WHERE repo = 'o/a'")
        c.execute("INSERT INTO pruefungen (repo, ci, ci_workflow, ci_utc, sicherheit, warnungen, warn_stufe, gesehen) VALUES ('o/a', 'fehlgeschlagen', 'CI', NULL, 'ok', 1, 'high', 'x')")
        c.execute("INSERT INTO warnungen (repo, nummer, paket, stufe, behoben, url, scope) VALUES ('o/a', 1, 'p', 'high', '1', 'javascript:alert(3)', 'runtime')")
    h = web.seite(handlung=frozenset({"warn:o/a"}))
    boese = re.findall(r'href="(?!https?://|#|/)[^"]*"', h)
    assert not boese, boese


# Letzter Durchgang nach dem Bestätigungslauf über d66bcd0..a099e27: je Befund eine Prüfung «blNN» oder «nbN», rot auf a099e27.

@pruefung("bl01", "BL1: Prüfen und Schreiben der Laufmarke sind ein Schritt unter einer Dateisperre; ein Timer, der dazwischen beginnt, behält seine Marke")
def bl01():
    import threading
    db, _ = umgebung()
    from app import sammler
    sammler.LAUF.write_text(json.dumps({"start": "2026-12-20T11:00:00Z", "fertig": "2026-12-20T11:05:00Z", "exit": 0}))
    echt, gesehen = db.schreiben, []
    timer = threading.Thread(target=lambda: sammler.merken(start="2026-12-20T12:00:00Z", phase="holt Repos", fertig=None, exit=None))
    def schreiben(ziel, text):
        if not gesehen:   # der Abschluss hat geprüft und schreibt gleich: jetzt beginnt der Timer
            gesehen.append(1)
            timer.start()
            timer.join(0.5)
        echt(ziel, text)
    db.schreiben = schreiben
    try:
        db.marke_abschliessen(sammler.LAUF, "2026-12-20T11:30:00Z", {"start": "2026-12-20T11:30:00Z", "fertig": "2026-12-20T11:40:00Z", "exit": 1})
    finally:
        timer.join(5)
        db.schreiben = echt
    l = json.loads(sammler.LAUF.read_text())
    assert l["start"] == "2026-12-20T12:00:00Z" and l["fertig"] is None, l


@pruefung("bl02", "BL2: der Fehler eines Laufs mit Beginn 11:59:40 ersetzt nie den Erfolg eines Laufs mit Beginn 11:59:56")
def bl02():
    _, _ = umgebung()
    from app import sammler
    erfolg = {"start": "2026-12-20T11:59:56Z", "phase": None, "fertig": "2026-12-20T12:00:20Z", "exit": 0, "fehler": None}
    sammler.LAUF.write_text(json.dumps(erfolg))
    sammler._lauf.clear()
    sammler._lauf.update(start="2026-12-20T11:59:40Z", phase="holt Repos")
    sammler.abschliessen(phase=None, fertig="2026-12-20T12:00:25Z", exit=1, fehler="GitHub 401")
    assert json.loads(sammler.LAUF.read_text()) == erfolg, sammler.LAUF.read_text()
    sammler._lauf.clear()
    sammler._lauf.update(start="2026-12-20T12:01:00Z", phase="holt Repos")
    sammler.abschliessen(phase=None, fertig="2026-12-20T12:01:30Z", exit=1, fehler="GitHub 401")
    assert json.loads(sammler.LAUF.read_text())["start"] == "2026-12-20T12:01:00Z", "ein jüngerer Lauf ersetzt die Marke"


@pruefung("bl08", "BL8: ein Knopf um 11:59:59, der an der Sperre hinter dem Timer von 12:00:00 wartet, beginnt nach dem Timer; der Abrufstand läuft nie rückwärts")
def bl08():
    import subprocess as sp
    db, web = umgebung()
    welt = {"o/a": {"id": 1, "branch": "main", "commits": [("c1", "2026-12-19T10:00:00Z")]}}
    frisch = lambda pfad, aus: [dict(x, pushed_at="2026-12-20T11:59:00Z") for x in aus] if pfad == "user/repos" else aus
    os.environ["GITPULS_JETZT"] = "2026-12-20T12:00:00+00:00"   # der Timer hat die Sperre um 12:00:00
    assert ba_lauf(welt, liste=frisch) is None
    os.environ["GITPULS_JETZT"] = "2026-12-20T12:00:30+00:00"   # der Knopf bekommt sie danach
    web.lauf_seit[0] = "2026-12-20T11:59:59Z"   # geklickt um 11:59:59
    def run(*a, **k):
        vorher = dict(os.environ)
        os.environ.update(k.get("env") or {})
        try:
            e = ba_lauf(welt, liste=frisch)
        finally:
            os.environ.clear()
            os.environ.update(vorher)
        return sp.CompletedProcess(a[0], 0 if e is None else 1, stdout="")
    alt, web.subprocess.run = web.subprocess.run, run
    try:
        web.lauf()
    finally:
        web.subprocess.run = alt
    with db.verbinden() as c:
        laeufe = [r[0] for r in c.execute("SELECT gestartet_utc FROM laeufe ORDER BY beendet_utc, gestartet_utc")]
        abg, ges = c.execute("SELECT abgerufen_utc, gesehen FROM repos").fetchone()
    marke = json.loads(web.LAUF.read_text())
    assert laeufe == ["2026-12-20T12:00:00Z", "2026-12-20T12:00:30Z"] and abg == ges == "2026-12-20T12:00:30Z" and marke["start"] == "2026-12-20T12:00:30Z", \
        (laeufe, abg, ges, marke)


@pruefung("bl03", "BL3: ist weder Inhalt noch Änderungszeit der Laufmarke lesbar, gibt es keine Startsperre, der Status heisst nicht gemessen mit Grund")
def bl03():
    _, web = umgebung()
    class Kaputt:
        name = "lauf.json"
        def exists(self): return True
        def stat(self): raise PermissionError("stat verweigert")
        def read_text(self): raise PermissionError("lesen verweigert")
        def with_name(self, n): return Path(tempfile.mkdtemp()) / n
    class Still:
        def __init__(self, *a, **k): pass
        def start(self): pass
    echt, web.LAUF = web.LAUF, Kaputt()
    alt, web.threading.Thread = web.threading.Thread, Still
    try:
        s = web.lauf_status()
        code, _ = web.lauf_starten()
    finally:
        web.LAUF, web.threading.Thread = echt, alt
        web.lauf_seit[0] = None
    assert s["zustand"] == "ungemessen" and s["fehler"] and s["sperre_s"] == 0 and code == 202, (s, code)


@pruefung("bl12", "BL12: nach Klick und 202 zeichnet keine ältere Statusantwort und gibt den Knopf nicht frei, auch nicht mit «nicht gemessen»")
def bl12():
    import shutil
    _, web = umgebung()
    knopf = ba_skript(web, "var kn=document.getElementById('lauf')", "status().then(function(s){if(s.zustand==='laeuft'")
    ungemessen = {"zustand": "ungemessen", "phase": None, "start": None, "fertig": None, "exit": None, "fehler": "lauf.json unlesbar", "sperre_s": 0}
    # Seite lädt (Status 1 offen), Klick, 202; danach kommt die ältere Antwort 1 mit «nicht gemessen» an
    schritte = [["klick"], ["post", {"gestartet": "2026-12-20T10:00:00Z"}, None, 202], ["status", ungemessen]]
    r = subprocess.run([shutil.which("node"), "-e", BA_HARNISCH.replace("SKRIPT", knopf), json.dumps(schritte)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr[-600:]
    e = json.loads(r.stdout)
    assert e["laeuft"] and e["info"].startswith("running since"), e


@pruefung("bl04", "BL4: eine Migration rechnet gespeicherte Zeitstempel mit Offset einmal nach UTC um, der Upsert ersetzt einen abweichenden")
def bl04():
    db, _ = umgebung()
    from app import sammler
    c = db.verbinden(schreibend=True)
    c.execute("INSERT INTO commits (sha, repo, zeitstempel_utc, autor_adresse) VALUES ('a1', 'o/a', '2026-12-14T00:30:00+02:00', 'dev@example.org')")
    c.execute("PRAGMA user_version = 1")   # Stand einer Datenbank vor dieser Migration
    c.commit()
    c.close()
    for _ in range(2):   # idempotent
        db.verbinden(schreibend=True).close()
    with db.verbinden() as c:
        assert c.execute("SELECT zeitstempel_utc FROM commits").fetchone()[0] == "2026-12-13T22:30:00Z"
    c = db.verbinden(schreibend=True)
    c.execute("UPDATE commits SET zeitstempel_utc = '2026-12-14T00:30:00+02:00'")
    c.commit()
    sammler.festschreiben(c, [("a1", "o/a", "2026-12-13T22:30:00Z", "dev@example.org", None, "x", 1)])
    assert c.execute("SELECT zeitstempel_utc FROM commits").fetchone()[0] == "2026-12-13T22:30:00Z"
    c.close()


@pruefung("bl15", "BL15: ein Commit 2026-12-14T00:30:00+02:00 in einem gelöschten Repo bricht keinen Block; Tage nur im Fenster, bei Summe 0 kein Anteil")
def bl15():
    db, web = umgebung()
    os.environ["GITPULS_JETZT"] = "2026-12-20T12:00:00+01:00"
    with db.verbinden(schreibend=True) as c:
        repo_zeile(c, "o/a")
        c.execute("INSERT INTO commits (sha, repo, zeitstempel_utc, autor_adresse, betreff, eltern) "
                  "VALUES ('g1', 'o/geloescht', '2026-12-14T00:30:00+02:00', 'dev@example.org', 'x', 1)")
    fehler = []
    web.seite(fehler=fehler)   # derselbe Aufbau wie GET /gesund
    assert not fehler, fehler
    with db.verbinden() as c:
        heute = web.db.jetzt(web.TZ).date()
        assert all(len(v) == 7 for v in web.tagesreihen(c, heute, web.db.jetzt(web.TZ), 7).values())


@pruefung("bl11", "BL11: die Korrektur zu dateien_versuche hängt an einem eigenen Marker und läuft auch nach einem Abbruch unter der alten Fassung nach")
def bl11():
    db, _ = umgebung()
    c = db.verbinden(schreibend=True)
    c.execute("INSERT INTO commits (sha, repo, zeitstempel_utc, autor_adresse, dateien_geladen) VALUES ('a1', 'o/a', '2026-12-13T10:00:00Z', 'dev@example.org', 1)")
    c.execute("PRAGMA user_version = 1")   # Spalte angelegt, Korrektur nie gelaufen (Abbruch unter der alten Fassung)
    c.commit()
    c.close()
    db.verbinden(schreibend=True).close()
    with db.verbinden() as c:
        assert c.execute("SELECT dateien_geladen FROM commits").fetchone()[0] is None


@pruefung("bl05", "BL5: jede Netzausnahme (Zeitüberschreitung, Verbindungsabbruch, unvollständige Antwort, TLS) ist ein Netzfehler, der den Lauf stoppt")
def bl05():
    import http.client
    import io
    import socket
    import ssl
    import urllib.request
    umgebung()
    from app import github
    os.environ["GITHUB_TOKEN"] = "t"
    class Liest(io.BytesIO):
        headers = {}
        def __init__(self, e): self.e = e
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self, *a): raise self.e
    alt = urllib.request.urlopen
    try:
        for fehler in (TimeoutError("timed out"), socket.timeout("timed out"), ConnectionResetError(104, "reset"), http.client.IncompleteRead(b"{"),
                       ssl.SSLError("bad record mac"), http.client.RemoteDisconnected("closed")):
            for beim in ("oeffnen", "lesen"):
                urllib.request.urlopen = ba_urlopen(fehler if beim == "oeffnen" else Liest(fehler))
                try:
                    github.holen("repos/o/a/commits")
                    raise AssertionError((fehler, beim, "kein Fehler"))
                except github.GitHubFehler as e:
                    assert e.global_, (fehler, beim)
    finally:
        urllib.request.urlopen = alt


@pruefung("bl14", "BL14: Token- und Fassungsmessung stoppen bei 401, Ratenlimit und Netzfehler; ein anderer Fehler trifft nur ihre Messung")
def bl14():
    umgebung()
    from app import github, sammler
    def fehler(status, global_):
        e = github.GitHubFehler(f"GitHub {status}")
        e.status, e.global_ = status, global_
        return e
    alt = github.holen
    try:
        for e in (fehler(401, True), fehler(403, True), fehler(None, True)):
            def holen(pfad, params=None, leer_bei_409=False, e=e):
                raise e
            github.holen = holen
            for messung in (sammler.token_messen, sammler.fassung_messen):
                try:
                    messung()
                    raise AssertionError((messung.__name__, e.status, "geschluckt"))
                except github.GitHubFehler as f:
                    assert f is e
        def nur_hier(pfad, params=None, leer_bei_409=False):
            raise fehler(404, False)
        github.holen = nur_hier
        sammler.token_messen()
        sammler.fassung_messen()
    finally:
        github.holen = alt


@pruefung("bl09", "BL9: eine Lücke im Erstimport steht mit import_seite in der Repozeile; ein 503 auf Seite 2 verliert sie nicht, das Repo bleibt teilweise")
def bl09():
    db, web = umgebung()
    from app import github, sammler
    alt = datetime.now(timezone.utc) - timedelta(days=60)
    welt = {"o/a": {"id": 1, "branch": "main", "commits": [(f"c{i:03d}", "" if i == 5 else iso(alt - timedelta(hours=i))) for i in range(150)]}}
    def seite2(nr):
        if nr == 2:
            e = github.GitHubFehler("GitHub 503 auf repos/o/a/commits")
            e.status, e.meldung, e.global_ = 503, "Service Unavailable", False
            raise e
    os.environ["GITPULS_JETZT"] = iso(datetime.now(timezone.utc) - timedelta(minutes=2))
    sammeln(sammler, welt, [], uhr={"o/a": seite2})
    os.environ["GITPULS_JETZT"] = iso(datetime.now(timezone.utc))
    sammeln(sammler, welt, [])
    with db.verbinden() as c:
        teil = [r[0] for r in c.execute("SELECT teilweise FROM laeufe ORDER BY gestartet_utc")]
        abg = c.execute("SELECT abgerufen_utc FROM repos").fetchone()[0]
    assert abg and teil[-1] == 1, ("die Lücke von Seite 1 ging verloren", teil, abg)
    hb = web.seite()
    hb = hb[hb.index('id="handlung"'):]
    assert "149 von 150" in hb, hb[:800]


@pruefung("nb3", "NB3: ein Commit mit dauerhaft leerem Datum hält den Erstimport nie fest, das Repo zeigt die Lücke als «x von y»")
def nb3():
    db, web = umgebung()
    from app import sammler
    alt = datetime.now(timezone.utc) - timedelta(days=60)
    welt = {"o/a": {"id": 1, "branch": "main", "commits": [(f"c{i:03d}", "" if i == 120 else iso(alt - timedelta(hours=i))) for i in range(150)]}}
    sammeln(sammler, welt, [])
    with db.verbinden() as c:
        abg, seite = c.execute("SELECT abgerufen_utc, import_seite FROM repos").fetchone()
        n = c.execute("SELECT COUNT(*) FROM commits").fetchone()[0]
        teil = c.execute("SELECT teilweise FROM laeufe").fetchone()[0]
    assert abg and seite is None and n == 149 and teil == 1, (abg, seite, n, teil)
    h = web.seite()
    assert "149 von 150" in h[h.index('id="handlung"'):], h[h.index('id="handlung"'):][:800]


@pruefung("bl10", "BL10: Authorization bleibt bei einer Weiterleitung auf api.github.com und fällt bei jedem anderen Host weg")
def bl10():
    import io
    import urllib.request
    import urllib.response
    from email.message import Message
    umgebung()
    from app import github
    os.environ["GITHUB_TOKEN"] = "geheim"
    gesehen, ziel = [], [None]
    def https_open(self, req):
        gesehen.append((req.full_url, req.get_header("Authorization")))
        h = Message()
        if req.full_url.startswith("https://api.github.com/repos/o/alt"):
            h["Location"] = ziel[0]
            r = urllib.response.addinfourl(io.BytesIO(b""), h, req.full_url, 301)
        else:
            r = urllib.response.addinfourl(io.BytesIO(b'{"id": 1}'), h, req.full_url, 200)
        r.msg = "x"
        return r
    alt = urllib.request.HTTPSHandler.https_open
    urllib.request.HTTPSHandler.https_open = https_open
    try:
        for z, mit in (("https://api.github.com/repositories/1", True), ("https://umweg.example/repositories/1", False)):
            ziel[0] = z
            gesehen.clear()
            github.holen("repos/o/alt")
            assert gesehen[0][1] == "Bearer geheim" and gesehen[1][0] == z and (gesehen[1][1] == "Bearer geheim") == mit, gesehen
    finally:
        urllib.request.HTTPSHandler.https_open = alt


@pruefung("bl06", "BL6: das Dienstdetail nimmt einen Eintrag aus deploy.json nur, wenn dessen Repo dem Repo des Dienstes entspricht")
def bl06():
    _, web = umgebung()
    s = beispiel()
    s["erhoben_utc"] = web.iso_utc()
    d0 = s["dienste"][0]
    web.SERVER.write_text(json.dumps(s))
    web.DEPLOY.write_text(json.dumps({d0["name"]: {"repo": "fremd/anderes", "tag": "abc1234", "origin_main": "def5678", "branch": "main", "hinter": 3,
                                                   "bildrelevant": 3, "commits": [], "gemessen": web.iso_utc()}}))
    h = web.server_dienste_block(s, datetime.now(timezone.utc))
    dienst = next(x for x in h.split('<details class="dienst">') if f'translate="no">{d0["name"]}<' in x)
    stand = dienst[dienst.index("Deploy-Stand"):][:200]
    assert "abc1234" not in stand and "nicht gemessen" in stand, stand


@pruefung("bl17", "BL17: jede Antwort liest deploy.json und server.json genau einmal")
def bl17():
    db, web = umgebung()
    s = beispiel()
    s["erhoben_utc"] = web.iso_utc()
    web.SERVER.write_text(json.dumps(s))
    web.DEPLOY.write_text(json.dumps({}))
    zaehler = {}
    class Zaehlend(type(web.SERVER)):
        def read_text(self, *a, **k):
            zaehler[self.name] = zaehler.get(self.name, 0) + 1
            return super().read_text(*a, **k)
    web.SERVER, web.DEPLOY = Zaehlend(web.SERVER), Zaehlend(web.DEPLOY)
    with db.verbinden(schreibend=True) as c:
        repo_zeile(c, s["dienste"][0]["repo"])
    web.seite()
    assert zaehler == {"server.json": 1, "deploy.json": 1}, zaehler


@pruefung("bl13", "BL13: der Handlungsbedarf trennt je Dienst Rückstand hinter seinem Zweig und neuere Version")
def bl13():
    db, web = umgebung()
    s = beispiel()
    s["erhoben_utc"] = web.iso_utc()
    s["dienste"] = [dict(s["dienste"][0], name="web", repo="o/a"), dict(s["dienste"][0], name="api", repo="o/a")]
    web.SERVER.write_text(json.dumps(s))
    stand = lambda **k: {"repo": "o/a", "tag": "abc1234", "origin_main": "def5678", "commits": [], "gemessen": web.iso_utc(), **k}
    web.DEPLOY.write_text(json.dumps({"web": stand(branch="staging", hinter=2, bildrelevant=2),
                                      "api": stand(branch="main", hinter=1, bildrelevant=1, neuer="2.0.0")}))
    jetzt = datetime.now(web.TZ)
    with db.verbinden(schreibend=True) as c:
        repo_zeile(c, "o/a")
    with db.verbinden() as c:
        karten = web.projekte(c, jetzt.date(), jetzt)
    text = web.art_text("server", "bf.server", 2, karten)
    assert "staging" in text and "v2.0.0" in text and "main" not in text, text


@pruefung("bl16", "BL16: ein Dienstlink ohne Schema bleibt ein Link, abgewiesen werden nur andere Schemata als http und https")
def bl16():
    _, web = umgebung()
    for link in ("/status", "//intern.example/x", "https://a.example/"):
        assert f'href="{link}"' in web.oeffnen_link(link, "d"), link
    for link in ("javascript:alert(1)", " javascript:alert(1)", "java\tscript:alert(1)", "data:text/html,x"):
        assert "href" not in web.oeffnen_link(link, "d"), link


@pruefung("bl07", "BL7: der Demodatensatz schreibt den Deploy-Stand von gitpuls in deploy.json, beide Szenen zeigen ihn")
def bl07():
    import importlib.util
    spec = importlib.util.spec_from_file_location("demodaten", WURZEL / "demo" / "demodaten.py")
    demo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(demo)
    tmp = Path(tempfile.mkdtemp())
    for szene in demo.SZENEN:
        demo.schreiben(tmp / szene, szene)
        u = json.loads((tmp / szene / "umgebung.json").read_text())
        h = subprocess.run([sys.executable, "-c", "from app import web; print(web.seite(sprache='de'))"], cwd=WURZEL, capture_output=True, text=True,
                           check=True, env={**os.environ, **u}).stdout
        dienst = next(x for x in h.split('<details class="dienst">') if 'translate="no">gitpuls<' in x)
        stand = dienst[dienst.index("Stand"):][:300]
        assert "4e1b7d2" in stand and "nicht gemessen" not in stand, (szene, stand)


@pruefung("nb1", "NB1: ein Zweigname, der kein Text ist, trifft nur sein Repo als Teilerfolg, der Lauf läuft weiter")
def nb1():
    db, _ = umgebung()
    jetzt = datetime.now(timezone.utc)
    welt = {"o/a": {"id": 1, "branch": "main", "commits": [("a1", iso(jetzt - timedelta(days=1)))], "zweige": ["z"]},
            "o/b": {"id": 2, "branch": "main", "commits": [("b1", iso(jetzt - timedelta(days=1)))]}}
    kaputt = lambda pfad, aus: [{"name": ["z"], "commit": {"sha": "kz"}}] if pfad == "repos/o/a/branches" else aus
    e = ba_lauf(welt, liste=kaputt)
    assert e is None, repr(e)
    with db.verbinden() as c:
        fehler = dict(c.execute("SELECT repo, fehler FROM repos"))
        geprueft = {r[0] for r in c.execute("SELECT repo FROM pruefungen")}
        teil = c.execute("SELECT teilweise FROM laeufe").fetchone()[0]
    assert fehler["o/a"] and not fehler["o/b"] and geprueft == {"o/a", "o/b"} and teil == 1, (fehler, geprueft, teil)


@pruefung("nb2", "NB2: author und committer eines Commits gehen durch einen Helfer, ein author in anderer Form trifft nie das Repo")
def nb2():
    db, _ = umgebung()
    jetzt = datetime.now(timezone.utc)
    welt = {"o/a": {"id": 1, "branch": "main", "commits": [("a1", iso(jetzt - timedelta(days=1)))]}}
    fremd = lambda pfad, aus: [dict(x, author="jemand") for x in aus] if pfad == "repos/o/a/commits" else aus
    assert ba_lauf(welt, liste=fremd) is None
    with db.verbinden() as c:
        n = c.execute("SELECT COUNT(*) FROM commits").fetchone()[0]
        fehler = c.execute("SELECT fehler FROM repos").fetchone()[0]
    assert n == 1 and fehler is None, (n, fehler)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        PRUEFUNGEN[sys.argv[1]][1]()
        sys.exit(0)
    rot = []
    for name, (befund, _) in PRUEFUNGEN.items():
        r = subprocess.run([sys.executable, "-m", "tests.test_codexaudit", name], cwd=WURZEL, capture_output=True, text=True, timeout=300)
        if r.returncode:
            rot.append(name)
            grund = (r.stderr.strip().splitlines() or ["?"])[-1][:220]
            print(f"rot   {befund}\n      {grund}")
        else:
            print(f"grün  {befund}")
    print(f"{len(PRUEFUNGEN) - len(rot)} von {len(PRUEFUNGEN)} grün" + (f", rot: {', '.join(rot)}" if rot else ""))
    sys.exit(1 if rot else 0)
