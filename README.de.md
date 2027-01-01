<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
  <img src="docs/assets/banner-light.svg" alt="macro-rescue" width="100%">
</picture>

# Das Makro weiß noch, wie der Ablauf funktioniert

**[Live-Demo](https://aglivin.github.io/macro-rescue/)** · **[English](README.md)**

**In 5 Minuten:** 1 [altes Makro](legacy/src/Modul2.bas) → 2 [Nachweis-Test](tests/engine/test_golden.py) → 3 [Regeln](src/macro_rescue/engine/rules.yaml) → 4 [Auffälligkeiten](src/macro_rescue/engine/findings.py) → 5 [Microsoft-Teil](microsoft/README.md) → 6 [Betriebsanleitung](docs/runbook.md)

[![Von der alten Mappe zu den Auffälligkeiten](docs/diagrams/architecture.de.svg)](docs/diagrams/architecture.de.svg?raw=true)

Bild anklicken, dann ein Kästchen: Der Code öffnet sich.

Die Werbeausgaben der Eigenmarken wurden bei einem Händler mit einer Excel-Mappe samt Makro kontrolliert.
Wer sie gebaut hat, ist nicht mehr da. Eine Beschreibung gibt es nicht.

Dieses Projekt liest das Makro aus, weist nach, was es rechnet, und macht daraus einen Ablauf, den das Team selbst betreiben kann.
Alle Daten sind erfunden, auch die Marken.

## Ausgangslage

- Verglichen werden Mediaplan, Aufträge, Agenturbericht und Werbetracking.
- Das Ergebnis steckt nur in der Zellfarbe.
- Die Regeln stehen im VBA-Code und in einem versteckten Blatt.
- Niemand kann sagen, ob die Zahlen stimmen.

[![Die Demo: Problem, Makro, Beweis, Ergebnis und ein Lauf im Browser](docs/assets/demo.de.gif)](https://aglivin.github.io/macro-rescue/)

## Was hineingeht, was herauskommt

Hinein: fünf Dateien für ein Quartal.

| Datei | Was das ist |
|---|---|
| `mediaplan.xlsx` | Die geplante Werbung je Marke, Mediengattung und Kalenderwoche. |
| `auftraege.csv` | Die Aufträge für diese Werbung, jeder mit Betrag und Status. |
| `agentur_report.xlsx` | Was die Agentur je Marke, Mediengattung und Woche meldet. |
| `werbetracking.csv` | Die Werbung, die ein Tracking-Dienst gesehen hat, mit Anzeigentext und Bruttowerbewert. |
| `online_sujets.csv` | Die gesehenen Online-Anzeigen, mit Anzeigentext und Zielseite. |

Heraus:

- **Ein Excel-Bericht.** Die wichtigsten Blätter:
  - `Übersicht`: die wichtigsten Zahlen und eine Ampel je Marke, Mediengattung und Woche.
  - `Auffälligkeiten`: nach Schwere sortiert. Jede Auffälligkeit nennt Quelldatei, Zeile und bei Excel-Dateien das Blatt.
  - `Marken prüfen`: Anzeigentexte, die ein Mensch einer Marke zuordnen muss.
  - `Nicht zugeordnet`: Zeilen, die wegen Woche, Marke oder Mediengattung nicht gezählt werden, mit Grund.
- **Eine Teams-Nachricht** mit der Zahl der Auffälligkeiten, der Zahl der nicht zugeordneten Zeilen und einem Link zum Bericht.
- **Eine E-Mail an die verantwortliche Person** mit dem Grund, wenn ein Schritt im Flow fehlschlägt.

Teams-Nachricht und E-Mail gehören zum Power-Automate-Flow. Der lokale Lauf schreibt nur den Bericht.

## Was sich ändert

**Das alte Makro setzt <!-- n:quality_macro -->109<!-- /n --> von <!-- n:quality_cells -->1.344<!-- /n --> Ampeln falsch. Im neuen Ablauf sind es noch <!-- n:quality_new -->8<!-- /n -->. Die Texte dahinter stehen alle auf der Prüfliste.**
Falsch heißt: Mit der richtigen Marke in jedem Text und ohne die vier Fehler käme eine andere Farbe heraus. Die richtige Marke ist bekannt, weil die Daten erfunden sind.
Die Referenz nutzt dieselben Regeln und Toleranzen. Ob diese Regeln richtig sind, prüft sie nicht.

Vier Fehler sind korrigiert und ein Verfahren ist verbessert.

| Änderung | Was im Makro schiefgeht | Geänderte Zellen im neuen Programm |
|---|---|---|
| Kalenderwoche | Spots vom Sonntag landen in der Folgewoche | <!-- n:fix_R01 -->51<!-- /n --> |
| Sonderfall BRENNHOF | Der fremde Werbetreibende „Brennhofer“ zählt als Brenhof | <!-- n:fix_R03 -->16<!-- /n --> |
| Storno | Aufträge mit Status „Storno“ zählen weiter mit | <!-- n:fix_R08 -->9<!-- /n --> |
| Unlesbarer Betrag | Das Makro übernimmt stillschweigend den Betrag der Zeile darüber | <!-- n:fix_R11 -->11<!-- /n --> |
| Neue Markenerkennung | Kein Fehler, sondern ein besseres Verfahren: Andere Schreibweisen findet das Makro nicht | <!-- n:fix_M01 -->35<!-- /n --> |

Zellen mit mehr als einem Grund: <!-- n:fix_overlap -->11<!-- /n -->.
Insgesamt ändern sich <!-- n:changed -->133<!-- /n --> von <!-- n:compared -->1.344<!-- /n --> Zellen.

## Der Nachweis

Zuerst rechnet das neue Programm exakt wie das Makro, mit allen Fehlern.
Erst danach wird korrigiert, jede Korrektur einzeln.

- Q3 2026: <!-- n:golden_q3 -->672<!-- /n --> von <!-- n:golden_q3 -->672<!-- /n --> Zellen identisch.
- Q4 2026: <!-- n:golden_q4 -->672<!-- /n --> von <!-- n:golden_q4 -->672<!-- /n --> Zellen identisch.
- Ausgeführt wurde das Makro in **LibreOffice**, nicht in Microsoft Excel.
- Ändern sich Makro, Daten, Markenerkennung oder Rechenkern, erzeugt die CI zusätzlich ein Quartal aus einem neuen Zufallswert. Das echte Makro rechnet es, und jede Zelle wird verglichen: [Test](tests/legacy/test_random_quarter.py).

[![Nachweis](docs/diagrams/proof.de.svg)](docs/diagrams/proof.de.svg?raw=true)

## Ergebnisse

| Ergebnis | Wert | Nachrechnen mit |
|---|---|---|
| Identische Zellen je Quartal | <!-- n:golden_q4 -->672<!-- /n --> | `uv run pytest -q tests/engine/test_golden.py` |
| Falsche Ampeln: Makro / neuer Ablauf | <!-- n:quality_macro -->109<!-- /n --> / <!-- n:quality_new -->8<!-- /n --> von <!-- n:quality_cells -->1.344<!-- /n --> | `uv run pytest -q tests/report/test_quality.py` |
| Durch die vier Korrekturen und das neue Verfahren geänderte Zellen | <!-- n:changed -->133<!-- /n --> von <!-- n:compared -->1.344<!-- /n --> | `uv run macro-rescue compare data/2026-Q3 data/2026-Q4` |
| Marken, altes Makro: Präzision / Trefferquote | <!-- n:macro_precision -->98,4<!-- /n --> % / <!-- n:macro_recall -->97,9<!-- /n --> % | `uv run macro-rescue evaluate data/2026-Q4` |
| Marken, Wörterbuch und Ähnlichkeit | <!-- n:dictionary_precision -->100,0<!-- /n --> % / <!-- n:dictionary_recall -->99,5<!-- /n --> % | derselbe Befehl |
| Marken, zusätzlich Sprachmodell | <!-- n:llm_precision -->100,0<!-- /n --> % / <!-- n:llm_recall -->99,6<!-- /n --> % | derselbe Befehl |
| Regeln, vom Modell vorgeschlagen / richtig beurteilt | <!-- n:reader_proposed -->12<!-- /n --> / <!-- n:reader_found -->10<!-- /n --> von <!-- n:reader_rules_in_truth -->15<!-- /n -->, <!-- n:reader_false_alarms -->3<!-- /n --> Fehlalarme. Richtig beurteilt über <!-- n:reader_runs -->3<!-- /n --> Läufe: <!-- n:reader_found_min -->9<!-- /n --> bis <!-- n:reader_found_max -->12<!-- /n --> | gespeichert in `docs/reader-score.json` |
| Auffälligkeiten in Q4 (davon hoch) | <!-- n:findings_q4 -->50<!-- /n --> (<!-- n:findings_q4_high -->10<!-- /n -->) | `uv run macro-rescue run data/2026-Q4` |

## So läuft es in Power Automate

[![Ablauf auf dem Microsoft-Stack](docs/diagrams/microsoft.de.svg)](docs/diagrams/microsoft.de.svg?raw=true)

1. Eine neue Datei mit einem der fünf Namen kommt in einen Quartalsordner in SharePoint, zum Beispiel `2026-Q4`. Das startet den Flow.
2. Der Flow wartet eine Minute, damit gleichzeitige Uploads fertig werden.
3. Er prüft, ob alle fünf Dateien da sind. Nur der Lauf der letzten Datei macht weiter.
4. Er liest die Dateien und ruft die Azure-Funktion auf.
5. Er speichert den Excel-Bericht im Berichtsordner in SharePoint.
6. Er sendet die Teams-Nachricht.
7. Schlägt ein Schritt fehl oder dauert er zu lange, sendet er die E-Mail an die verantwortliche Person und beendet den Lauf als Fehler.

Gerechnet wird in der Funktion und nicht im Flow, denn dort ist es Code, den automatische Tests prüfen können.
Ein Copilot-Agent erklärt die Auffälligkeiten.

Der Power-Automate-Flow ist eine **Definition zum Nachbauen von Hand**, keine Datei zum Importieren. Er wurde in einem Microsoft-365-Tenant von Hand nachgebaut und lief dort mit den Demodaten, siehe [Ergebnisse](microsoft/README.md#tested-and-not-tested) (englisch): [Anleitung](microsoft/power-automate/README.md).
Der Copilot-Agent ist ein **App-Paket**, das **in keinen Tenant hochgeladen** wurde.
Derselbe Ablauf **lief in Azure als Logic App**. Ein Speicherkonto ersetzt dort SharePoint, eine Textdatei ersetzt die Nachricht in Teams: [microsoft/logic-app](microsoft/logic-app/README.md).
Lizenzen und Grenzen (englisch): [microsoft/README.md](microsoft/README.md).

## Was das Sprachmodell darf

[![Prüfung des Sprachmodells](docs/diagrams/llm-guard.de.svg)](docs/diagrams/llm-guard.de.svg?raw=true)

Es benennt Regeln und beurteilt unklare Schreibweisen von Marken.
Jede Antwort wird im Code gegen die Quelle geprüft.
Belegt das Zitat die Marke nicht, entscheidet ein Mensch.
Der Excel-Bericht zeigt alle Texte, die das Modell entschieden hat, im Blatt „Vom Modell entschieden“.
Beträge rechnet ausschließlich das Programm.

## Offen für den Fachbereich

- Woher kommt der Faktor 0,62 auf den Bruttowerbewert?
- Warum wird Kestrin vor KW 36 ausgenommen?

## Grenzen

- Das Makro lief in LibreOffice, nicht in Excel.
- Die Daten sind erfunden. Echte Dateien bringen weitere Fälle.
- Die Markenerkennung ist nicht fehlerfrei. Unklare Texte prüft ein Mensch.
- Der Power-Automate-Flow lief in einem Tenant mit einem Benutzer, nicht im Produktivbetrieb. Der Copilot-Agent wurde nicht hochgeladen. Flow, Azure-Funktion und Logic App wurden nur mit erfundenen Daten getestet.

## Selbst ausprobieren

Benötigt wird nur [uv](https://docs.astral.sh/uv/), kein Azure-Konto.

```shell
git clone https://github.com/aglivin/macro-rescue && cd macro-rescue
uv sync
uv run macro-rescue run data/2026-Q4
```

Danach den Excel-Bericht `outbox/Werbecontrolling_2026-Q4.xlsx` öffnen.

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
