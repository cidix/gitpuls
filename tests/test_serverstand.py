"""Kleinste Prüfung für den Regelzähler der zweiten Reihe. python3 -m tests.test_serverstand

Vorlage ist der echte Ausschnitt aus `iptables-save` auf dem VPS, gemessen am 08.09.2026 um 17:22, nach dem
Neustart um 17:03: sieben INPUT- und vier DOCKER-USER-Regeln. Der Sprung in tailscaleds eigene Kette steht
mit in der Datei, zählt aber nicht mit; sonst stünden acht Regeln da, wo sieben gesetzt wurden.
"""
import importlib.util
from importlib.machinery import SourceFileLoader
from pathlib import Path

pfad = Path(__file__).resolve().parent.parent / "tools" / "server-stand"
spec = importlib.util.spec_from_loader("serverstand", SourceFileLoader("serverstand", str(pfad)))
ss = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ss)

ECHT = """*filter
:INPUT ACCEPT [0:0]
:DOCKER-USER - [0:0]
-A INPUT -j ts-input
-A INPUT -i lo -j ACCEPT
-A INPUT -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT
-A INPUT -i tailscale0 -j ACCEPT
-A INPUT -p tcp -m tcp --dport 22 -j ACCEPT
-A INPUT -p udp -m udp --dport 41641 -j ACCEPT
-A INPUT -p icmp -j ACCEPT
-A INPUT -j DROP
-A FORWARD -j DOCKER-USER
-A FORWARD -j ts-forward
-A DOCKER-USER -i lo -j RETURN
-A DOCKER-USER -i tailscale0 -j RETURN
-A DOCKER-USER -i eth0 -m conntrack --ctstate RELATED,ESTABLISHED -j RETURN
-A DOCKER-USER -i eth0 -j DROP
COMMIT
"""

r = ss.regeln(ECHT)
assert {k: len(v) for k, v in r.items()} == {"INPUT": 7, "DOCKER-USER": 4}, r
assert not any("ts-input" in z for z in r["INPUT"]), "tailscaleds eigener Sprung zählt nicht mit"
assert not any(z.startswith("-A FORWARD") for v in r.values() for z in v), "nur die zwei gezählten Ketten"

# Gleicher Text heisst gleicher Stand: so entscheidet firewall(), ob der laufende Stand dem gespeicherten
# entspricht. Eine gelöschte Regel muss diesen Vergleich brechen, sonst meldet die Seite Deckung, die es nicht gibt.
assert ss.regeln(ECHT) == r
assert ss.regeln(ECHT.replace("-A DOCKER-USER -i eth0 -j DROP\n", "")) != r

# Leere Ketten sind messbar, nicht abwesend: die Seite macht daraus einen Befund.
leer = ss.regeln("*filter\n:INPUT ACCEPT [0:0]\n:DOCKER-USER - [0:0]\nCOMMIT\n")
assert leer == {"INPUT": [], "DOCKER-USER": []}, leer

# Ein Container, den docker inspect nicht kennt: der Eintrag trägt jeden Schlüssel, nicht ermittelbare Werte als None,
# damit der Webprozess nie auf einen fehlenden Schlüssel läuft (KeyError 'bild', 11.09.2026).
import subprocess  # noqa: E402
def kein_docker(*cmd):
    raise subprocess.CalledProcessError(1, cmd, stderr="Error: No such object")
ss.lauf = kein_docker
c = ss.container("wochenlog-wochenlog-1")
assert c == {"name": "wochenlog-wochenlog-1", "status": "fehlt", "seit_utc": None, "bild": None, "neustarts": None, "gesund": None,
             "exit": None, "beendet_utc": None, "regel": None, "docker_fehler": None}, c
# Ein von Hand gestoppter Container (v2.12.0): Exit, Ende, Restart-Policy und ob Docker selbst einen Fehler nennt, nie dessen Text.
import json  # noqa: E402
def inspect(regel="unless-stopped", **st):
    j = {"State": {"Status": "exited", "StartedAt": "2026-03-01T08:00:00.123456789Z", "FinishedAt": "2026-03-04T17:20:05.987654321Z",
                   "ExitCode": 0, "Error": "", "OOMKilled": False, **st},
         "Config": {"Image": "probe:1"}, "RestartCount": 0, "HostConfig": {"RestartPolicy": {"Name": regel}}}
    ss.lauf = lambda *cmd: json.dumps([j])
    return ss.container("probe-1")
c = inspect()
assert c == {"name": "probe-1", "status": "exited", "seit_utc": "2026-03-01T08:00:00Z", "bild": "probe:1", "neustarts": 0, "gesund": None,
             "exit": 0, "beendet_utc": "2026-03-04T17:20:05Z", "regel": "unless-stopped", "docker_fehler": False}, c
assert inspect(FinishedAt="0001-01-01T00:00:00Z")["beendet_utc"] is None, "Dockers Nullwert ist kein Zeitpunkt"
c = inspect(Error="erfundener Text", ExitCode=128)
assert c["docker_fehler"] is True and c["exit"] == 128 and "erfundener Text" not in json.dumps(c), c
assert inspect(OOMKilled=True)["docker_fehler"] is True
assert inspect(OOMKilled=None)["docker_fehler"] is None, "nicht ermittelbar ist null, nie false"
def kein_zugriff(*cmd):
    raise subprocess.CalledProcessError(1, cmd, stderr="permission denied")
ss.lauf = kein_zugriff
c = ss.container("probe-1")
assert c["status"] == "ungemessen" and all(c[k] is None for k in ("exit", "beendet_utc", "regel", "docker_fehler")), c
ss.lauf = kein_docker
# Atomar geschrieben: über eine temporäre Datei IM ZIELVERZEICHNIS plus rename, nie über /tmp. Dort liegt auf dem
# VPS ein tmpfs neben dem ext4-Volume, und os.replace kopiert über die Grenze, statt zu tauschen; ein Leser erwischt
# dann ein halbes JSON. Der Ringpuffer auslastung.json ist am 20.09.2026 ersatzlos zurückgebaut, server.json bleibt.
import json, os, tempfile  # noqa: E402
BEISPIEL = json.loads((Path(__file__).with_name("server.beispiel.json")).read_text())
ordner = tempfile.mkdtemp()
ss.ZIEL = os.path.join(ordner, "server.json")
assert not hasattr(ss, "verlauf") and not hasattr(ss, "VERLAUF") and not hasattr(ss, "PUNKTE"), "Ringpuffer ersatzlos weg"

class MkstempSpion:   # merkt sich, in welchem Verzeichnis die temporäre Datei angelegt wird
    def __init__(self, echt): self.echt, self.orte = echt, []
    def mkstemp(self, **kw): self.orte.append(kw.get("dir")); return self.echt.mkstemp(**kw)
spion = MkstempSpion(ss.tempfile)
ss.tempfile = spion
try:
    ss.schreiben(ss.ZIEL, BEISPIEL)
finally:
    ss.tempfile = spion.echt
assert spion.orte == [os.path.dirname(ss.ZIEL)], ("temporäre Datei nicht im Zielverzeichnis", spion.orte)
assert json.load(open(ss.ZIEL)) == BEISPIEL
assert os.listdir(ordner) == ["server.json"], ("keine temporäre Datei liegen geblieben", os.listdir(ordner))
# Getauscht, nicht in-place geschrieben: die Inode wechselt mit jedem Lauf.
vorher = os.stat(ss.ZIEL).st_ino
ss.schreiben(ss.ZIEL, BEISPIEL)
assert os.stat(ss.ZIEL).st_ino != vorher, "in-place geschrieben statt getauscht"

# Firewall (03.10.2026, Codex-Sammellauf): eine Familie, deren Messung scheitert, steht als nicht gemessen in der Datei und fällt nicht
# still weg; scheitern beide, heisst das nicht «keine zweite Reihe».
import types  # noqa: E402
from datetime import datetime, timezone  # noqa: E402
def lauf_fw(ausfall):
    def lauf_(*cmd):
        if cmd[0] == "ufw":
            raise FileNotFoundError("ufw")
        if cmd[0] in ausfall:
            raise subprocess.CalledProcessError(1, cmd)
        return ECHT
    return lauf_
echt_sp = ss.subprocess
ss.subprocess = types.SimpleNamespace(run=lambda *a, **k: types.SimpleNamespace(stdout="enabled\n"), CalledProcessError=subprocess.CalledProcessError,
                                      SubprocessError=subprocess.SubprocessError, TimeoutExpired=subprocess.TimeoutExpired)
try:
    ss.lauf = lauf_fw({"ip6tables-save"})
    fw = ss.firewall(datetime(2026, 10, 3, tzinfo=timezone.utc))
    assert fw["nicht_gemessen"] == ["IPv6"] and list(fw["familien"]) == ["IPv4"] and fw["art"] == "iptables", fw
    ss.lauf = lauf_fw({"iptables-save", "ip6tables-save"})
    fw = ss.firewall(datetime(2026, 10, 3, tzinfo=timezone.utc))
    assert fw["nicht_gemessen"] == ["IPv4", "IPv6"] and fw["familien"] == {} and fw["art"] == "iptables", fw
finally:
    ss.subprocess = echt_sp

# Fremde Hosts (11.10.2026, Probe auf dem VPS): nur iptables-persistent ist messbar. Ein ufw-Host (Ubuntu 24.04, systemctl is-enabled
# netfilter-persistent gibt not-found) hat weder Unit noch /etc/iptables: Persistenz und Vergleich sind nicht gemessen, nicht «nicht aktiv»
# und «weicht ab». Ein Host mit nft und ohne iptables-save heisst nftables. Rootless-Docker und Podman legen im Netz des Hosts keine
# DOCKER-USER an: die Kette fehlt, sie ist nicht leer.
UFW = """*filter
:INPUT DROP [0:0]
:DOCKER-USER - [0:0]
-A INPUT -j ufw-before-logging-input
-A INPUT -j ufw-before-input
COMMIT
"""
def fremd(befehle, is_enabled, ausgabe=UFW):
    ss.UNGEMESSEN.clear()
    ss.lauf = lambda *cmd: "Status: active\n" if cmd[0] == "ufw" else ausgabe
    ss.shutil = types.SimpleNamespace(which=lambda b: f"/usr/sbin/{b}" if b in befehle else None)
    ss.subprocess = types.SimpleNamespace(run=lambda *a, **k: types.SimpleNamespace(stdout=is_enabled), CalledProcessError=subprocess.CalledProcessError,
                                          SubprocessError=subprocess.SubprocessError, TimeoutExpired=subprocess.TimeoutExpired)
    return ss.firewall(datetime(2026, 10, 11, tzinfo=timezone.utc))
echt_shutil, echt_fam = ss.shutil, ss.FAMILIEN
ss.FAMILIEN = tuple((n, b, os.path.join(tempfile.mkdtemp(), "fehlt")) for n, b, _ in echt_fam)
try:
    fw = fremd({"ufw", "iptables-save", "ip6tables-save"}, "not-found\n")
    assert (fw["art"], fw["persistent"], fw["wie_gespeichert"]) == ("ufw", None, None), fw
    assert {"firewall.persistent", "firewall.gespeichert"} <= set(ss.UNGEMESSEN), ss.UNGEMESSEN
    fw = fremd({"nft"}, "not-found\n")
    assert (fw["art"], fw["familien"], fw["nicht_gemessen"], fw["wie_gespeichert"]) == ("nftables", {}, [], None) and "firewall.nftables" in ss.UNGEMESSEN, fw
    fw = fremd({"iptables-save", "ip6tables-save"}, "", "*filter\n:INPUT ACCEPT [0:0]\n-A INPUT -i lo -j ACCEPT\nCOMMIT\n")
    assert fw["familien"] == {"IPv4": {"INPUT": 1}, "IPv6": {"INPUT": 1}}, ("ohne Kette DOCKER-USER kein Zähler dafür", fw)
    fw = fremd({"iptables-save", "ip6tables-save"}, "disabled\n")
    assert fw["persistent"] is False and fw["wie_gespeichert"] is False, ("installiert, aber aus: das bleibt ein Befund", fw)
finally:
    ss.shutil, ss.subprocess, ss.FAMILIEN = echt_shutil, echt_sp, echt_fam

# Timer (03.10.2026, Codex-Audit): der ActiveState der Timer-Unit wird getrennt vom Service gemessen. Ein gestoppter Timer mit sauberem
# letztem Lauf steht als timer_aktiv «inactive» in der Datei; die Selbstmessung von gitpuls-server ersetzt nur das Service-Ergebnis.
def show_(unit, *props):
    if unit.endswith(".timer"):
        return {"LoadState": "loaded", "ActiveState": "inactive", "NextElapseUSecRealtime": "", "TimersCalendar": ""}
    return {"Result": "success", "ExecMainStatus": "0", "ExecMainStartTimestamp": "Sat 2026-10-03 01:00:00 UTC",
            "ExecMainExitTimestamp": "Sat 2026-10-03 01:00:30 UTC", "ActiveState": "inactive"}
echt_show, ss.show = ss.show, show_
try:
    t_ = ss.timer("gitpuls-sammler")
    assert (t_["timer_aktiv"], t_["status"], t_["ergebnis"], t_["exit"], t_["naechster_utc"]) == ("inactive", "inactive", "success", 0, None), t_
    t_ = ss.timer(ss.EIGENE)
    assert t_["timer_aktiv"] == "inactive" and t_["ergebnis"] == "success", ("die Selbstmessung ersetzt den Timerzustand nicht", t_)
finally:
    ss.show = echt_show

# Deploy-Abstand (03.10.2026, Codex-Sammellauf): tools/deploy-stand.sh mit nachgebautem docker, git und bildrelevant.sh. Ein Messfehler
# behält den letzten Eintrag samt altem Zeitpunkt und vermerkt den Fehler; ohne früheren Eintrag steht nur der Fehler; ein Erfolg
# ersetzt den Eintrag ganz, auch einen alten Fehler.
import shutil, stat  # noqa: E402
werk = tempfile.mkdtemp()
os.makedirs(os.path.join(werk, "tools")); os.makedirs(os.path.join(werk, "bin"))
shutil.copy(pfad.with_name("deploy-stand.sh"), os.path.join(werk, "tools", "deploy-stand.sh"))
def skript(name, text):
    p_ = os.path.join(werk, name)
    open(p_, "w").write("#!/bin/sh\n" + text)
    os.chmod(p_, os.stat(p_).st_mode | stat.S_IEXEC)
skript("tools/bildrelevant.sh", 'case "$4" in --log) printf "def5678\\tNeu\\n";; *) echo "3 2";; esac\n')   # --log seit 11.10.2026: nur bildrelevante Commits
skript("bin/docker", 'case "$2" in kaputt-1) exit 1;; esac\necho "bild:abc1234"\n')
skript("bin/git", 'case "$2:$3" in *ohnenetz*:fetch) exit 1;; esac\ncase "$3" in rev-parse) case "$4" in --verify) ;; *) echo def5678;; esac;; '
                 'ls-remote) printf "ref: refs/heads/main\\tHEAD\\n";; log) printf "def5678\\tNeu\\n";; esac\n')
def dienste(*eintraege):
    json.dump({"dienste": [{"name": r_, "repo": r_, "container": [c_], "checkout": k_} for r_, c_, k_ in eintraege]}, open(os.path.join(werk, "tools", "dienste.json"), "w"))
ziel = os.path.join(werk, "deploy.json")
def deploy_lauf():
    subprocess.run(["sh", os.path.join(werk, "tools", "deploy-stand.sh")], check=True, capture_output=True,
                   env={**os.environ, "PATH": os.path.join(werk, "bin") + os.pathsep + os.environ["PATH"], "GITPULS_DEPLOY_ZIEL": ziel})
    return json.load(open(ziel))
# mit Repo wie jeder Eintrag seit 11.10.2026: ein alter Stand gilt nur für dasselbe Repo (Bestandsaudit 20.12.2026, Befund 44)
alt_eintrag = {"repo": "fernwerk-studio/a", "tag": "aaa1111", "origin_main": "bbb2222", "hinter": 1, "bildrelevant": 1, "commits": [], "gemessen": "2026-10-01T10:00:00+02:00"}
json.dump({"fernwerk-studio/a": alt_eintrag}, open(ziel, "w"))
dienste(("fernwerk-studio/a", "a-1", "/srv/ohnenetz"), ("fernwerk-studio/b", "kaputt-1", "/srv/b"), ("fernwerk-studio/c", "c-1", "/srv/c"))
d = deploy_lauf()
assert d["fernwerk-studio/a"] == {**alt_eintrag, "repo": "fernwerk-studio/a", "fehler": "git fetch in /srv/ohnenetz gescheitert"}, ("alter Stand, alter Zeitpunkt, Fehler dazu", d["fernwerk-studio/a"])
assert d["fernwerk-studio/b"] == {"repo": "fernwerk-studio/b", "fehler": "Container kaputt-1 nicht gefunden"}, d["fernwerk-studio/b"]
assert {k: v for k, v in d["fernwerk-studio/c"].items() if k != "gemessen"} == {"repo": "fernwerk-studio/c", "tag": "abc1234", "origin_main": "def5678", "branch": "main", "hinter": 2, "bildrelevant": 2,
                                                                     "gleich": True, "commits": [{"sha": "def5678", "betreff": "Neu"}]}, d["fernwerk-studio/c"]
dienste(("fernwerk-studio/a", "a-1", "/srv/a"))
d = deploy_lauf()
assert "fehler" not in d["fernwerk-studio/a"] and d["fernwerk-studio/a"]["tag"] == "abc1234" and list(d) == ["fernwerk-studio/a"], ("Erfolg ersetzt den Fehler", d)
assert sorted(os.listdir(werk)) == ["bin", "deploy.json", "tools"], ("keine temporäre Datei liegen geblieben", os.listdir(werk))

# Grund für den Neustart (15.11.2026): /var/run/reboot-required.pkgs in der Reihenfolge der Datei, ohne Doppel; ohne Datei None.
pk = os.path.join(tempfile.mkdtemp(), "reboot-required.pkgs")
echt_pk, ss.NEUSTART_PAKETE = ss.NEUSTART_PAKETE, pk
try:
    assert ss.neustart_pakete() is None, "ohne Datei kein Grund"
    open(pk, "w").write("linux-image-9.9.9-probe\nlibc6\nlinux-image-9.9.9-probe\n\n")
    assert ss.neustart_pakete() == ["linux-image-9.9.9-probe", "libc6"], ss.neustart_pakete()
finally:
    ss.NEUSTART_PAKETE = echt_pk

# Seit wann der Neustart aussteht (2.10.0): Änderungszeit des Markers als UTC-ISO wie boot_utc; ohne Marker None.
mk = os.path.join(tempfile.mkdtemp(), "reboot-required")
echt_mk, ss.NEUSTART_MARKER = ss.NEUSTART_MARKER, mk
try:
    assert ss.neustart_seit() is None, "ohne Marker kein Zeitpunkt"
    open(mk, "w").write("*** System restart required ***\n")
    os.utime(mk, (1796191500, 1796191500))   # 2026-12-02T06:05:00Z
    assert ss.neustart_seit() == "2026-12-02T06:05:00Z", ss.neustart_seit()
finally:
    ss.NEUSTART_MARKER = echt_mk

# nat und raw (15.11.2026): je Tabelle und Familie verglichen, ohne die Zeilen, die Docker und tailscaled selbst schreiben. Künstliche Sätze
# nach der Form auf dem VPS: Docker ordnet DNAT, MASQUERADE und raw-DROP nach jedem Start anders, tailscaled hängt seinen Sprung anders ein.
GESP = """*nat
:PREROUTING ACCEPT [0:0]
:POSTROUTING ACCEPT [0:0]
:DOCKER - [0:0]
:ts-postrouting - [0:0]
-A PREROUTING -m addrtype --dst-type LOCAL -j DOCKER
-A POSTROUTING -j ts-postrouting
-A POSTROUTING -s 10.88.0.0/16 ! -o docker0 -j MASQUERADE
-A POSTROUTING -s 10.89.0.0/16 ! -o br-0123456789ab -j MASQUERADE
-A DOCKER -d 127.0.0.1/32 ! -i br-0123456789ab -p tcp -m tcp --dport 9101 -j DNAT --to-destination 10.89.0.2:9101
-A ts-postrouting -m mark --mark 0x40000/0xff0000 -j MASQUERADE
COMMIT
*raw
:PREROUTING ACCEPT [0:0]
:OUTPUT ACCEPT [0:0]
-A PREROUTING -d 10.89.0.2/32 ! -i br-0123456789ab -j DROP
-A PREROUTING -d 127.0.0.1/32 ! -i lo -p tcp -m tcp --dport 9101 -j DROP
COMMIT
"""
LAUF = """*nat
:PREROUTING ACCEPT [5:300]
:POSTROUTING ACCEPT [7:420]
:DOCKER - [0:0]
:ts-postrouting - [0:0]
-A PREROUTING -m addrtype --dst-type LOCAL -j DOCKER
-A POSTROUTING -s 10.88.0.0/16 ! -o docker0 -j MASQUERADE
-A POSTROUTING -j ts-postrouting
-A POSTROUTING -s 10.89.0.0/16 ! -o br-0123456789ab -j MASQUERADE
-A POSTROUTING -s 10.90.0.0/16 ! -o br-ba9876543210 -j MASQUERADE
-A DOCKER -d 127.0.0.1/32 ! -i br-0123456789ab -p tcp -m tcp --dport 9101 -j DNAT --to-destination 10.89.0.2:9101
-A ts-postrouting -m mark --mark 0x40000/0xff0000 -j MASQUERADE
COMMIT
*raw
:PREROUTING ACCEPT [0:0]
:OUTPUT ACCEPT [0:0]
-A PREROUTING -d 127.0.0.1/32 ! -i lo -p tcp -m tcp --dport 9101 -j DROP
-A PREROUTING -d 10.89.0.3/32 ! -i br-0123456789ab -j DROP
-A PREROUTING -d 10.89.0.2/32 ! -i br-0123456789ab -j DROP
COMMIT
"""
for tab in ss.NAT_RAW:
    assert ss.regelsatz(GESP, tab) == ss.regelsatz(LAUF, tab), (tab, ss.regelsatz(GESP, tab), ss.regelsatz(LAUF, tab))
assert ss.regelsatz(LAUF, "nat") == [] and ss.regelsatz(LAUF, "raw") == [], "nur Policies ACCEPT gilt wie keine Tabelle"
assert ss.regelsatz(GESP, "raw") == ss.regelsatz("*filter\nCOMMIT\n", "raw"), "eine ungespeicherte Tabelle gleicht einer leeren"
assert ss.regelsatz(LAUF) == [], "ohne nur bleiben nat und raw aus dem Vergleich von filter und mangle"
# Betreiberregeln bleiben im Vergleich, auch auf docker0 und in Docker-Form mit anderem Ziel; ein Port-DROP ohne DNAT gehört nicht Docker.
for tab, zeile in (("nat", "-A POSTROUTING -o eth0 -j MASQUERADE"), ("nat", "-A POSTROUTING -s 10.88.0.0/16 -o docker0 -j MASQUERADE"),
                   ("nat", "-A PREROUTING -i docker0 -p tcp -m tcp --dport 53 -j REDIRECT --to-ports 5353"),
                   ("nat", "-A POSTROUTING -s 10.89.0.2/32 -d 10.89.0.2/32 -p tcp -m tcp --dport 9101 -j MASQUERADE"),
                   ("raw", "-A PREROUTING -d 127.0.0.1/32 ! -i lo -p tcp -m tcp --dport 2222 -j DROP"),
                   ("raw", "-A PREROUTING -d 10.89.0.2/32 ! -i eth0 -j DROP"), ("raw", "-A PREROUTING -j CT --notrack")):
    eigen = LAUF.replace(f"*{tab}\n", f"*{tab}\n{zeile}\n", 1)
    assert ss.regelsatz(GESP, tab) != ss.regelsatz(eigen, tab), ("Betreiberregel fiel weg", tab, zeile)
assert ss.regelsatz(GESP, "nat") != ss.regelsatz(LAUF.replace(":POSTROUTING ACCEPT [7:420]", ":POSTROUTING DROP [7:420]"), "nat"), "Policy zählt"

# tailscaled in filter und mangle (15.11.2026): nach dem Neustart stand nur der Sprung ts-forward an anderer Stelle in FORWARD; das ist gleich.
# Ketten ts-* und ihre Regeln fallen auf beiden Seiten weg, eine Betreiberregel in FORWARD oder INPUT bleibt im Vergleich.
TS = """*filter
:INPUT DROP [0:0]
:FORWARD DROP [0:0]
:DOCKER-USER - [0:0]
:DOCKER-FORWARD - [0:0]
:ts-forward - [0:0]
:ts-input - [0:0]
-A INPUT -j ts-input
-A INPUT -i lo -j ACCEPT
-A FORWARD -j ts-forward
-A FORWARD -j DOCKER-USER
-A FORWARD -j DOCKER-FORWARD
-A DOCKER-USER -i eth0 -j DROP
-A ts-forward -i tailscale0 -j MARK --set-xmark 0x40000/0xff0000
-A ts-input -i lo -s 100.64.0.1/32 -j ACCEPT
COMMIT
*mangle
:PREROUTING ACCEPT [0:0]
:ts-mangle - [0:0]
-A PREROUTING -j ts-mangle
COMMIT
"""
verschoben = TS.replace("-A FORWARD -j ts-forward\n", "").replace("-A FORWARD -j DOCKER-FORWARD\n", "-A FORWARD -j DOCKER-FORWARD\n-A FORWARD -j ts-forward\n")
assert verschoben != TS and ss.regelsatz(verschoben) == ss.regelsatz(TS), "nur ts-forward verschoben ist gleich"
assert ss.regelsatz(TS.replace("100.64.0.1", "100.64.0.9").replace(":ts-mangle - [0:0]\n-A PREROUTING -j ts-mangle\n", "")) == ss.regelsatz(TS), "tailscaleds Regeln fallen weg"
assert not any("ts-" in z for z in ss.regelsatz(TS)), ss.regelsatz(TS)
for eigen in ("-A FORWARD -i eth0 -p tcp -m tcp --dport 8080 -j DROP\n", "-A INPUT -p tcp -m tcp --dport 2222 -j ACCEPT\n", "-A DOCKER-USER -i tailscale0 -j RETURN\n"):
    assert ss.regelsatz(verschoben.replace("-A DOCKER-USER -i eth0 -j DROP\n", "-A DOCKER-USER -i eth0 -j DROP\n" + eigen)) != ss.regelsatz(TS), ("Betreiberregel fiel weg", eigen)
assert ss.regelsatz(TS.replace(":FORWARD DROP", ":FORWARD ACCEPT")) != ss.regelsatz(TS), "Policy zählt"
assert ss.regeln(verschoben) == ss.regeln(TS) and len(ss.regeln(TS)["INPUT"]) == 1, ss.regeln(TS)

# firewall(): je Tabelle und Familie True oder False; ohne lesbare Regeldatei None.
regeldateien = tempfile.mkdtemp()
for n_ in ("v4", "v6"):
    open(os.path.join(regeldateien, n_), "w").write(ECHT + GESP)
ss.FAMILIEN = (("IPv4", "iptables-save", os.path.join(regeldateien, "v4")), ("IPv6", "ip6tables-save", os.path.join(regeldateien, "v6")))
ss.subprocess = types.SimpleNamespace(run=lambda *a, **k: types.SimpleNamespace(stdout="enabled\n"), CalledProcessError=subprocess.CalledProcessError,
                                      SubprocessError=subprocess.SubprocessError, TimeoutExpired=subprocess.TimeoutExpired)
try:
    ss.lauf = lambda *cmd: ECHT + (LAUF if cmd[0] == "iptables-save" else LAUF.replace("10.89.0.0/16 ! -o br-0123456789ab -j MASQUERADE", "10.89.0.0/16 -j ACCEPT"))
    fw = ss.firewall(datetime(2026, 11, 15, tzinfo=timezone.utc))
    assert fw["tabellen"] == {"nat": {"IPv4": True, "IPv6": False}, "raw": {"IPv4": True, "IPv6": True}}, fw["tabellen"]
    assert fw["wie_gespeichert"] is True, "nat und raw ändern den Vergleich von filter und mangle nicht"
    os.unlink(os.path.join(regeldateien, "v6"))
    fw = ss.firewall(datetime(2026, 11, 15, tzinfo=timezone.utc))
    assert fw["tabellen"] == {"nat": {"IPv4": True, "IPv6": None}, "raw": {"IPv4": True, "IPv6": None}}, fw["tabellen"]
finally:
    ss.subprocess, ss.FAMILIEN = echt_sp, echt_fam

print("ok: sieben INPUT- und vier DOCKER-USER-Regeln, tailscaleds Sprung zählt nicht, leere Kette bleibt messbar;"
      " Neustart-Pakete aus reboot-required.pkgs, Neustart seit Änderungszeit des Markers; nat und raw je Familie ohne Docker- und tailscaled-Zeilen verglichen, Betreiberregeln bleiben;"
      " server.json atomar über das Zielverzeichnis getauscht, Ringpuffer ersatzlos zurückgebaut; Firewall-Familie und Timer-Unit"
      " getrennt gemessen; ufw-, nftables- und Rootless-Host ohne falschen Firewall-Befund; Deploy-Messfehler behält den letzten Stand")

# 02.12.2026, Befund 1: ein Sprungziel gilt nur als echtes Ziel der Regel, nie als -j im Text eines Kommentars oder eines anderen Arguments.
# Vorher fiel eine eigene DROP-Regel mit dem Kommentar «note -j ts-input sample» als Zeile von tailscaled aus dem Vergleich, und zwei
# Regeln, die sich nur im Leerraum innerhalb einer Zeichenkette unterscheiden, galten als gleich.
KOMMENTAR = '-A INPUT -p tcp -m tcp --dport 2222 -m comment --comment "note -j ts-input sample" -j DROP\n'
mit = TS.replace("-A INPUT -i lo -j ACCEPT\n", "-A INPUT -i lo -j ACCEPT\n" + KOMMENTAR)
assert any("--dport 2222" in z for z in ss.regelsatz(mit)), "die eigene Regel mit -j im Kommentar bleibt im Vergleich"
assert ss.regelsatz(mit) != ss.regelsatz(TS), "laufend mit, gespeichert ohne die Regel ist eine Abweichung"
assert len(ss.regeln(mit)["INPUT"]) == 2, ss.regeln(mit)
for k in ('--comment "-j"', '--comment "ts-input"', '--comment "x" -j LOG --log-prefix "-j ts-input"', '--comment "a b -j DOCKER"'):
    eigen = f"-A INPUT -p tcp -m tcp --dport 2222 -m comment {k}\n" if "LOG" in k else f"-A INPUT -p tcp -m tcp --dport 2222 -m comment {k} -j DROP\n"
    r = ss.regelsatz(TS.replace("-A INPUT -i lo -j ACCEPT\n", "-A INPUT -i lo -j ACCEPT\n" + eigen))
    assert r != ss.regelsatz(TS), ("eigene Regel fiel weg", k)
# in nat ebenso: das Ziel der eigenen Regel ist REDIRECT, nicht das DOCKER im Kommentar; unzitiert schreibt iptables-save ein Wort ohne Leerraum
for natregel in ('-A PREROUTING -p tcp -m tcp --dport 8081 -m comment --comment "wie -j DOCKER" -j REDIRECT --to-ports 8080',
                 "-A PREROUTING -p tcp -m tcp --dport 8081 -m comment --comment -j -j REDIRECT --to-ports 8080"):
    eigen = LAUF.replace("*nat\n", f"*nat\n{natregel}\n", 1)
    assert any("8081" in z for z in ss.regelsatz(eigen, "nat")) and ss.regelsatz(GESP, "nat") != ss.regelsatz(eigen, "nat"), natregel
# Leerraum innerhalb einer Zeichenkette zählt, Leerraum zwischen den Argumenten nicht
eins = TS.replace("-A INPUT -i lo -j ACCEPT\n", '-A INPUT -i lo -m comment --comment "a b" -j ACCEPT\n')
zwei = TS.replace("-A INPUT -i lo -j ACCEPT\n", '-A INPUT -i lo -m comment --comment "a  b" -j ACCEPT\n')
assert ss.regelsatz(eins) != ss.regelsatz(zwei), "zwei Leerzeichen im Kommentar sind eine andere Regel"
assert ss.regelsatz(eins) == ss.regelsatz(eins.replace("-A INPUT -i lo -m", "-A INPUT  -i lo   -m")), "Leerraum zwischen Argumenten zählt nicht"
# die echten Regeln und Sprünge von Docker und tailscaled bleiben ausgenommen
assert ss.regelsatz(verschoben) == ss.regelsatz(TS) and not any("ts-" in z for z in ss.regelsatz(TS))
assert ss.sprungziel(ss.teile("-A FORWARD -j ts-forward")) == "ts-forward" and ss.sprungziel(ss.teile(KOMMENTAR.strip())) == "DROP"
assert ss.sprungziel(ss.teile("-A INPUT -i lo")) == "" and ss.sprungziel(ss.teile("-A INPUT -m comment --comment -j -j DROP")) == "DROP"
assert ss.teile('-A INPUT -m comment --comment "offen') == ['-A', 'INPUT', '-m', 'comment', '--comment', '"offen'], "unlesbare Anführung: Zerlegung am Leerraum"
print("ok: Sprungziel nur als echtes Ziel, Leerraum in Zeichenketten zählt")
