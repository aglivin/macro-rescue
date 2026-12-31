<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
  <img src="docs/assets/banner-light.svg" alt="macro-rescue" width="100%">
</picture>

# Das Makro weiß noch, wie der Ablauf funktioniert

**[Live-Demo](https://aglivin.github.io/macro-rescue/)** · **[English](README.md)**

Die Werbeausgaben der Eigenmarken wurden bei einem Händler mit einer Excel-Mappe samt Makro kontrolliert.
Wer sie gebaut hat, ist nicht mehr da. Eine Beschreibung gibt es nicht.

Dieses Projekt liest das Makro aus, weist nach, was es rechnet, und macht daraus einen Ablauf, den das Team selbst betreiben kann.
Alle Daten sind erfunden, auch die Marken.

## Ausgangslage

- Verglichen werden Mediaplan, Aufträge, Agenturreport und Werbetracking.
- Das Ergebnis steckt nur in der Zellfarbe.
- Die Regeln stehen im VBA-Code und in einem versteckten Blatt.
- Niemand kann sagen, ob die Zahlen stimmen.

## Was im Makro falsch ist

| Fehler | Auswirkung | Geänderte Felder im neuen Programm |
|---|---|---|
| Kalenderwoche | Spots vom Sonntag landen in der Folgewoche | <!-- n:fix_R01 -->tbd<!-- /n --> |
| Markenerkennung | Der fremde Werbetreibende „Brennhofer“ zählt als Brenhof | <!-- n:fix_R03 -->tbd<!-- /n --> |
| Storno | Aufträge mit Status „Storno“ zählen weiter mit | <!-- n:fix_R08 -->tbd<!-- /n --> |
| Unlesbarer Betrag | Es wird still der Betrag der Zeile darüber übernommen | <!-- n:fix_R11 -->tbd<!-- /n --> |

Felder, bei denen mehrere Korrekturen zusammenwirken: <!-- n:fix_overlap -->tbd<!-- /n -->.
Insgesamt ändern sich <!-- n:changed -->tbd<!-- /n --> von <!-- n:compared -->tbd<!-- /n --> Feldern.

## Der Nachweis

Zuerst rechnet das neue Programm exakt wie das Makro, mit allen Fehlern.
Erst danach wird korrigiert, jede Korrektur einzeln.

- Q3 2026: <!-- n:golden_q3 -->672<!-- /n --> von <!-- n:golden_q3 -->672<!-- /n --> Feldern identisch.
- Q4 2026: <!-- n:golden_q4 -->672<!-- /n --> von <!-- n:golden_q4 -->672<!-- /n --> Feldern identisch. Dieses Quartal diente nur zur Kontrolle.
- Ausgeführt wurde das Makro in **LibreOffice**, nicht in Microsoft Excel.

## So läuft es künftig

[![Ablauf auf dem Microsoft-Stack](docs/diagrams/microsoft.svg)](docs/diagrams/microsoft.svg?raw=true)

1. Die fünf Dateien des Quartals kommen in einen SharePoint-Ordner.
2. Der Bericht entsteht von selbst.
3. Teams meldet die Zahl der Auffälligkeiten.
4. Jede Auffälligkeit nennt Datei und Zeile.
5. Entschieden wird weiterhin von Menschen.

Der Flow und der Copilot-Agent liegen als Pakete bereit. Sie wurden noch **in keiner Kundenumgebung importiert**.

## Was das Sprachmodell darf

Es benennt Regeln und beurteilt unklare Schreibweisen von Marken.
Jede Antwort wird im Code gegen die Quelle geprüft.
Beträge rechnet ausschließlich das Programm.

## Offen für den Fachbereich

- Woher kommt der Faktor 0,62 auf den Bruttowerbewert?
- Warum wird Kestrin vor KW 36 ausgenommen?

## Weiterlesen

- [Anleitung für den Betrieb](docs/runbook.md) (englisch), [Anleitung für den Flow](microsoft/power-automate/README.md)
- [Bekannte Grenzen](docs/limits.md)
- [Methode zur Übernahme weiterer Makros](docs/method.md)
