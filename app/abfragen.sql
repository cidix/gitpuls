-- Die drei Ansichten. Parameter: :seit (UTC-Text), :adressen über IN (...), je durch db.norm wie die Spalte
-- (norm() registriert db.verbinden; Bestandsaudit 20.12.2026, Befund 14),
-- optional :repo. "Alle Repos" lässt die repo-Bedingung weg. Gezählt wird wie auf der Seite (Bestandsaudit 20.12.2026, Befund 74):
-- ohne Merges (eltern über 1; unbekannt zählt) und nur bis :jetzt, ein Zukunftscommit zählt nicht.

-- Tag (Kalenderraster, letzte 12 Monate)
SELECT date(zeitstempel_utc, 'localtime') AS tag, COUNT(*) AS n
FROM commits
WHERE zeitstempel_utc >= :seit AND zeitstempel_utc < :jetzt AND norm(autor_adresse) IN (:a1, :a2, :a3) AND COALESCE(eltern, 1) <= 1
GROUP BY tag ORDER BY tag;

-- Woche (Balken, 26 Wochen), ISO-Woche ab Montag
SELECT strftime('%G-W%V', zeitstempel_utc, 'localtime') AS woche, COUNT(*) AS n
FROM commits
WHERE zeitstempel_utc >= :seit AND zeitstempel_utc < :jetzt AND norm(autor_adresse) IN (:a1, :a2, :a3) AND COALESCE(eltern, 1) <= 1
GROUP BY woche ORDER BY woche;

-- Monat (Balken, 12 Monate)
SELECT strftime('%Y-%m', zeitstempel_utc, 'localtime') AS monat, COUNT(*) AS n
FROM commits
WHERE zeitstempel_utc >= :seit AND zeitstempel_utc < :jetzt AND norm(autor_adresse) IN (:a1, :a2, :a3) AND COALESCE(eltern, 1) <= 1
GROUP BY monat ORDER BY monat;

-- Ein Repo: dieselben drei Abfragen mit zusätzlich  AND repo = :repo
