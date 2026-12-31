<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
  <img src="docs/assets/banner-light.svg" alt="macro-rescue" width="100%">
</picture>

# Das Makro weiß noch, wie der Ablauf funktioniert

**[Live-Demo](https://aglivin.github.io/macro-rescue/)** · **[English](README.md)**

**In 5 Minuten:** 1 [altes Makro](legacy/src/Modul2.bas) → 2 [Nachweis-Test](tests/engine/test_golden.py) → 3 [Regeln](src/macro_rescue/engine/rules.yaml) → 4 [Auffälligkeiten](src/macro_rescue/engine/findings.py) → 5 [Microsoft-Teil](microsoft/README.md) → 6 [Betriebsanleitung](docs/runbook.md)

[![Von der alten Mappe zu den Auffälligkeiten](docs/diagrams/architecture.de.svg)](docs/diagrams/architecture.de.svg?raw=true)

Zuerst auf das Bild klicken, dann auf ein Feld: So öffnet sich der Code.

Die Werbeausgaben der Eigenmarken wurden bei einem Händler mit einer Excel-Mappe samt Makro kontrolliert.
Wer sie gebaut hat, ist nicht mehr da. Eine Beschreibung gibt es nicht.

Dieses Projekt liest das Makro aus, weist nach, was es rechnet, und macht daraus einen Ablauf, den das Team selbst betreiben kann.
Alle Daten sind erfunden, auch die Marken.

## Ausgangslage

- Verglichen werden Mediaplan, Aufträge, Agenturreport und Werbetracking.
- Das Ergebnis steckt nur in der Zellfarbe.
- Die Regeln stehen im VBA-Code und in einem versteckten Blatt.
- Niemand kann sagen, ob die Zahlen stimmen.

[![Die Demo: Problem, Makro, Beweis, Ergebnis und ein Lauf im Browser](docs/assets/demo.de.gif)](https://aglivin.github.io/macro-rescue/)

## Was sich ändert

**Das alte Makro setzt <!-- n:quality_macro -->109<!-- /n --> von <!-- n:quality_cells -->1.344<!-- /n --> Ampeln falsch. Der neue Ablauf <!-- n:quality_new -->8<!-- /n -->, und jede davon steht auf der Liste zur Durchsicht.**
Falsch heißt: Mit der richtigen Marke in jedem Text und ohne die vier Fehler käme eine andere Farbe heraus. Die richtige Marke ist bekannt, weil die Daten erfunden sind.

Vier Fehler sind korrigiert und ein Verfahren ist verbessert.

| Änderung | Was im Makro schiefgeht | Geänderte Felder im neuen Programm |
|---|---|---|
| Kalenderwoche | Spots vom Sonntag landen in der Folgewoche | <!-- n:fix_R01 -->51<!-- /n --> |
| Sonderfall BRENNHOF | Der fremde Werbetreibende „Brennhofer“ zählt als Brenhof | <!-- n:fix_R03 -->16<!-- /n --> |
| Storno | Aufträge mit Status „Storno“ zählen weiter mit | <!-- n:fix_R08 -->9<!-- /n --> |
| Unlesbarer Betrag | Es wird still der Betrag der Zeile darüber übernommen | <!-- n:fix_R11 -->11<!-- /n --> |
| Neue Markenerkennung | Kein Fehler, sondern ein besseres Verfahren: Andere Schreibweisen findet das Makro nicht | <!-- n:fix_M01 -->35<!-- /n --> |

Felder mit mehr als einem Grund: <!-- n:fix_overlap -->12<!-- /n -->.
Insgesamt ändern sich <!-- n:changed -->134<!-- /n --> von <!-- n:compared -->1.344<!-- /n --> Feldern.

## Der Nachweis

Zuerst rechnet das neue Programm exakt wie das Makro, mit allen Fehlern.
Erst danach wird korrigiert, jede Korrektur einzeln.

- Q3 2026: <!-- n:golden_q3 -->672<!-- /n --> von <!-- n:golden_q3 -->672<!-- /n --> Feldern identisch.
- Q4 2026: <!-- n:golden_q4 -->672<!-- /n --> von <!-- n:golden_q4 -->672<!-- /n --> Feldern identisch.
- Ausgeführt wurde das Makro in **LibreOffice**, nicht in Microsoft Excel.
- Bei jedem CI-Lauf entsteht zusätzlich ein Quartal aus einem neuen Zufallswert. Das echte Makro rechnet es, und jedes Feld wird verglichen: [Test](tests/legacy/test_random_quarter.py).

[![Nachweis](docs/diagrams/proof.de.svg)](docs/diagrams/proof.de.svg?raw=true)

## Ergebnisse

| Ergebnis | Wert | Nachrechnen mit |
|---|---|---|
| Identische Felder je Quartal | <!-- n:golden_q4 -->672<!-- /n --> | `uv run pytest -q tests/engine/test_golden.py` |
| Falsche Ampeln: Makro / neuer Ablauf | <!-- n:quality_macro -->109<!-- /n --> / <!-- n:quality_new -->8<!-- /n --> von <!-- n:quality_cells -->1.344<!-- /n --> | `uv run pytest -q tests/report/test_quality.py` |
| Durch die vier Korrekturen und das neue Verfahren geänderte Felder | <!-- n:changed -->134<!-- /n --> von <!-- n:compared -->1.344<!-- /n --> | `uv run macro-rescue compare data/2026-Q3 data/2026-Q4` |
| Marken, altes Makro: Präzision / Trefferquote | <!-- n:macro_precision -->98,4<!-- /n --> % / <!-- n:macro_recall -->97,9<!-- /n --> % | `uv run macro-rescue evaluate data/2026-Q4` |
| Marken, Wörterbuch und Ähnlichkeit | <!-- n:dictionary_precision -->100,0<!-- /n --> % / <!-- n:dictionary_recall -->99,5<!-- /n --> % | derselbe Befehl |
| Marken, zusätzlich Sprachmodell | <!-- n:llm_precision -->100,0<!-- /n --> % / <!-- n:llm_recall -->99,6<!-- /n --> % | derselbe Befehl |
| Auffälligkeiten in Q4 (davon hoch) | <!-- n:findings_q4 -->50<!-- /n --> (<!-- n:findings_q4_high -->10<!-- /n -->) | `uv run macro-rescue run data/2026-Q4` |

## So läuft es künftig

[![Ablauf auf dem Microsoft-Stack](docs/diagrams/microsoft.de.svg)](docs/diagrams/microsoft.de.svg?raw=true)

1. Die fünf Dateien des Quartals kommen in einen SharePoint-Ordner.
2. Der Bericht entsteht von selbst.
3. Teams meldet die Zahl der Auffälligkeiten.
4. Jede Auffälligkeit nennt Datei und Zeile.
5. Entschieden wird weiterhin von Menschen.

Der Flow und der Copilot-Agent liegen als Pakete bereit. Sie wurden noch **in keiner Kundenumgebung importiert**.

## Was das Sprachmodell darf

[![Prüfung des Sprachmodells](docs/diagrams/llm-guard.de.svg)](docs/diagrams/llm-guard.de.svg?raw=true)

Es benennt Regeln und beurteilt unklare Schreibweisen von Marken.
Jede Antwort wird im Code gegen die Quelle geprüft.
Beträge rechnet ausschließlich das Programm.

## Offen für den Fachbereich

- Woher kommt der Faktor 0,62 auf den Bruttowerbewert?
- Warum wird Kestrin vor KW 36 ausgenommen?

## Grenzen

- Das Makro lief in LibreOffice, nicht in Excel.
- Die Daten sind erfunden. Echte Dateien bringen weitere Fälle.
- Die Markenerkennung ist nicht fehlerfrei. Unklare Texte prüft ein Mensch.
- Flow, Copilot-Agent und Azure-Funktion sind nicht in einer Kundenumgebung getestet.

## Selbst ausprobieren

Benötigt wird nur [uv](https://docs.astral.sh/uv/), kein Azure-Konto.

```shell
git clone https://github.com/aglivin/macro-rescue && cd macro-rescue
uv sync
uv run macro-rescue run data/2026-Q4 --out outbox/bericht.xlsx
```

Danach den Excel-Bericht im Ordner `outbox` öffnen.

[![Excel-Bericht mit den Auffälligkeiten eines Quartals](docs/assets/report.png)](docs/assets/report.png?raw=true)

Für eine Vorführung am Mac:

```shell
./demo.sh
./demo.sh watch
```

- `./demo.sh` startet die Website und öffnet den Browser.
- `./demo.sh watch` öffnet einen leeren Eingang und Ausgang. Die fünf Dateien aus `data/2026-Q4` in den Eingang kopieren, dann erscheint der Bericht.

## Weiterlesen

- [Anleitung für den Betrieb](docs/runbook.md) (englisch), [Anleitung für den Flow](microsoft/power-automate/README.md)
- [Bekannte Grenzen](docs/limits.md)
- [Methode zur Übernahme weiterer Makros](docs/method.md)
