"""Von Hand gestoppter Container (v2.12.0): Zeile, Detail, Lagesatz und Titelzahl in de und en, und die Gegenrichtung, in der es ein Fehler
bleibt. Alle Namen, Bilder und Zeiten sind erfunden, die Uhr steht fest. python3 -m tests.test_gestoppt"""
from datetime import datetime, timezone

from tests.test_audit import umgebung

db, web = umgebung()
jetzt = datetime(2026, 3, 5, 12, 0, tzinfo=timezone.utc)

LAEUFT = {"name": "probe-web-1", "status": "running", "seit_utc": "2026-03-01T08:00:00Z", "bild": "probe:1", "neustarts": 0, "gesund": None,
          "exit": 0, "beendet_utc": None, "regel": "unless-stopped", "docker_fehler": False}
AUS = {**LAEUFT, "name": "probe-bot-1", "status": "exited", "beendet_utc": "2026-03-04T17:20:05Z"}
TIMER = {"unit": "probe-lauf", "status": "inactive", "timer_aktiv": "active", "gestartet_utc": "2026-03-05T10:00:00Z",
         "letzter_utc": "2026-03-05T10:01:00Z", "ergebnis": "success", "exit": 0, "naechster_utc": "2026-03-05T14:00:00Z"}
dienst = lambda name, *container, timer=(), **k: {"name": name, "zweck": "", "link": None, "repo": None, "checkout": "/srv/probe", "zeilen": [],
                                                  "container": list(container), "timer": list(timer), **k}
ANDERE = [dienst(f"Dienst {i}", LAEUFT, timer=[TIMER]) for i in range(9)]
stand = lambda *d: {"erhoben_utc": "2026-03-05T11:58:00Z", "maschine": {}, "zustand": {"neustart_noetig": False}, "installiert": {},
                    "firewall": None, "dienste": list(d), "ungemessen": {}}


def titelteil(s):
    """Die Zahl, die der Lageblock für den Tab-Titel ablegt."""
    marke = web._titelteile.set({})
    try:
        web.server_lage_block(s, jetzt)
        return web._titelteile.get()["lage"]
    finally:
        web._titelteile.reset(marke)


html = lambda *c, **k: web.server_dienste_block(stand(dienst("Probe-Bot", *c, **k)), jetzt)
GESTOPPT = '<i class="punkt grau" aria-hidden="true"></i><span class="pname" translate="no">Probe-Bot</span>'
wort = lambda w: f'<span class="palter dzustand">{w}</span>'

# Lagesatz: keine Abweichung, nicht im Titel, nicht als laufend gezählt, mit Namen direkt nach der Zahl der Dienste
voll = stand(*ANDERE, dienst("Probe-Bot", AUS))
SATZ = {"de": "Es laufen neun von zehn Diensten, Probe-Bot gestoppt, letzter Lauf überall sauber beendet, kein Neustart nötig.",
        "en": "Running: nine of ten services, Probe-Bot stopped, last run finished cleanly everywhere, no restart required."}
for sprache, w in (("de", "gestoppt"), ("en", "stopped")):
    with web.gilt(sprache):
        assert web.server_lage(voll) == (SATZ[sprache], []), web.server_lage(voll)
        assert titelteil(voll) == 0, titelteil(voll)
        for h in (html(AUS), html(AUS, LAEUFT), html(LAEUFT, AUS), html(AUS, timer=[TIMER])):   # ein laufender daneben und ein sauberer Lauf ändern nichts
            zeit = web.lauf_zeit(AUS["beendet_utc"], jetzt.date())
            assert GESTOPPT in h and wort(w) in h and f'<span class="palter dzeit">{zeit}</span>' in h and zeit, h
            assert "glut" not in h, h
            seit = web.uhr(AUS["beendet_utc"], jetzt.date())
            satz = f"probe-bot-1 gestoppt seit {seit}, Bild probe:1" if sprache == "de" else f"probe-bot-1 stopped since {seit}, image probe:1"
            assert f"<span>{satz}</span>" in h, h
        # ohne Zeitpunkt des Endes bleibt es gestoppt, nur ohne Zeit
        h = html({**AUS, "beendet_utc": None})
        assert GESTOPPT in h and wort(w) in h and f"<span>probe-bot-1 {w}, " in h and "glut" not in h, h

# Kein Dienst läuft: der Name steht trotzdem
assert web.server_lage(stand(dienst("Probe-Bot", AUS)))[0].startswith("Probe-Bot gestoppt, ")
assert GESTOPPT in html({**AUS, "regel": "always"}) and wort("gestoppt") in html({**AUS, "regel": "always"})

# Gegenrichtung: jeder andere Zustand bleibt ein Fehler in Zeile, Lagesatz und Titel
ohne = lambda k: {x: v for x, v in AUS.items() if x != k}
FEHLER = {"Exit 1": {**AUS, "exit": 1}, "Exit false": {**AUS, "exit": False}, "docker_fehler": {**AUS, "docker_fehler": True},
          "docker_fehler null": {**AUS, "docker_fehler": None}, "regel no": {**AUS, "regel": "no"}, "on-failure": {**AUS, "regel": "on-failure"},
          "restarting": {**AUS, "status": "restarting"}, "ohne exit": ohne("exit"), "ohne regel": ohne("regel"), "ohne docker_fehler": ohne("docker_fehler")}
for name, c in FEHLER.items():
    for h in (html(c), html(AUS, c)):   # auch neben einem gestoppten Container: Fehler geht vor
        assert '<i class="punkt glut"' in h and wort('<span class="glut">Fehler</span>') in h and wort("gestoppt") not in h, (name, h)
    s = stand(*ANDERE, dienst("Probe-Bot", AUS, c))
    satz, ab = web.server_lage(s)
    assert ab == [f"Probe-Bot: Container probe-bot-1 {c['status']}"] and "gestoppt" not in satz and "neun von zehn" in satz, (name, satz)
    assert titelteil(s) == 1, name

# Vorrang: unvollständig und nicht gemessen gehen vor gestoppt
h = html(AUS, timer=[TIMER], lauf={"ergebnis": "unvollständig", "betroffen": 1, "gesamt": 3})
assert wort('<span class="glut">unvollständig</span>') in h, h
h = html(AUS, {**AUS, "status": "ungemessen", "grund": "kein Zugriff"})
assert GESTOPPT in h and wort("gestoppt") not in h and "nicht gemessen" in h, h
# ungesund zählt wie bisher als Abweichung und als laufend
krank = stand(dienst("Probe-Bot", {**LAEUFT, "gesund": "unhealthy"}))
assert web.server_lage(krank)[1] == ["Probe-Bot: Container probe-web-1 unhealthy"] and "Sonst laufen alle" in web.server_lage(krank)[0], web.server_lage(krank)
print("ok: gestoppt in Zeile, Detail, Lagesatz und Titel (de, en); Fehler bei", ", ".join(FEHLER))
