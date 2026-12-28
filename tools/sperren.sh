#!/bin/bash
# Sperren über den ganzen Bestand in app/, ohne Netz und ohne Build; der Hook tools/hooks/pre-commit ruft sie vor jedem Commit auf.
#   1. Ein Vergleich mit "running" ausserhalb von container_lage() in app/web.py: die Lage eines Containers beurteilt genau eine Funktion.
#   2. write_text( ausserhalb von app/db.py: geschrieben wird atomar über db.schreiben().
# Exit 1 bei einem Treffer, 2, wenn keine Datei gelesen wurde.
# shortcut: ein über mehrere Zeilen umbrochener Vergleich fällt nicht auf, erst mit einem Parser.
set -euo pipefail
cd "$(dirname "$0")/.."
dateien=()
while IFS= read -r f; do dateien+=("$f"); done < <(find app -type f -name '*.py' | sort)
if [ "${#dateien[@]}" -eq 0 ]; then echo "sperren: keine Datei gelesen" >&2; exit 2; fi
awk '
    BEGIN { r = "[\"\047]running[\"\047]" }
    FNR == 1 { drin = 0 }
    /^[^ \t#)]/ { drin = (FILENAME == "app/web.py" && /^def container_lage\(/) }
    !drin && ($0 ~ "[=!]= *" r || $0 ~ r " *[=!]=" || $0 ~ "(^|[^a-z_])in *[(\\[{][^])}]*" r) {
        print FILENAME ":" FNR ": Vergleich mit \"running\" ausserhalb von container_lage(): " $0; n++ }
    FILENAME != "app/db.py" && /write_text\(/ { print FILENAME ":" FNR ": write_text( ausserhalb von app/db.py: " $0; n++ }
    END { if (n) exit 1 }
' "${dateien[@]}"
echo "sperren: ${#dateien[@]} Dateien, kein Treffer"
