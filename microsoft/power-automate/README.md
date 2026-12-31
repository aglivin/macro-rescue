# Anleitung: Der Flow für das Quartal

Der Flow macht das, was früher eine Person mit dem Makro gemacht hat:

1. Jemand legt die fünf Dateien in den Ordner des Quartals.
2. Der Flow schickt sie an die Prüfung.
3. Der Excel-Bericht liegt im Ordner `Berichte`.
4. Im Teams-Kanal steht die Zahl der Auffälligkeiten mit einem Link.
5. Geht etwas schief, bekommt die verantwortliche Person eine E-Mail mit dem Grund.

Power Automate kann `flow.json` nicht direkt importieren. Die Datei ist der Bauplan: Dort stehen alle Schritte, Namen und Ausdrücke. Du baust den Flow einmal nach. Du musst dafür nicht programmieren, nur kopieren.

## Das brauchst du

- Die Lizenz **Power Automate Premium** für die Person, der der Flow gehört. Grund: Die Aktion **HTTP** ist Premium.
- Von der IT: die Adresse der Funktion und den Funktionsschlüssel. Behandle den Schlüssel wie ein Passwort.
- Eine SharePoint-Website und einen Teams-Kanal, in denen du schreiben darfst.

## Schritt 1: Ordner anlegen

Lege in der Dokumentbibliothek der Website diese Ordner an:

```text
Werbecontrolling/
  Eingang/
    2026-Q4/        ein Ordner je Quartal, genau in dieser Schreibweise
  Berichte/
```

Der Ordner `Berichte` darf nicht im Ordner `Eingang` liegen.

In jeden Quartalsordner gehören genau diese Namen:
`mediaplan.xlsx`, `auftraege.csv`, `werbetracking.csv`, `agentur_report.xlsx`, `online_sujets.csv`.

## Schritt 2: Flow und Auslöser

1. Öffne <https://make.powerautomate.com>.
2. Wähle **Erstellen** > **Automatisierter Cloud-Flow**. Name: `Werbecontrolling: Quartal prüfen`.
3. Wähle den Auslöser **SharePoint: Wenn eine Datei erstellt wird (nur Eigenschaften)**.
4. Wähle Websiteadresse und Bibliothek. Wähle bei **Ordner** den Ordner `Eingang`.
5. Öffne die **Einstellungen** des Auslösers.
   - **Parallelitätssteuerung**: an, Grad `1`.
   - **Triggerbedingungen**: füge den Text aus `flow.json` ein, Feld `conditions` > `expression`.
6. Benenne den Auslöser um in `Datei_im_Eingang`.

## Schritt 3: Die Schritte nachbauen

Benenne jeden Schritt genau so wie in der Tabelle, sonst finden die Ausdrücke ihn nicht. Kopiere die Werte aus `flow.json`. Ein Text, der mit `@` beginnt, ist ein Ausdruck: Öffne im Feld das Symbol **fx** und füge ihn ohne das `@` am Anfang ein.

| Nr. | Name | Aktion in Power Automate | Was du einträgst |
|---|---|---|---|
| 1 | `Dateien_vorbereiten` | Variable initialisieren | Name `Dateien`, Typ Array, Wert `[]` |
| 2 | `Pruefung` | Bereich (Scope) | leer, die Schritte 3 bis 13 kommen hinein |
| 3 | `Kurz_warten` | Verzögerung | 1 Minute |
| 4 | `Quartal` | Verfassen | Ausdruck aus `Quartal` |
| 5 | `Dateien_im_Ordner` | SharePoint: Dateien abrufen (nur Eigenschaften) | Website, Bibliothek, Ordner als Ausdruck |
| 6 | `Nur_Eingabedateien` | Array filtern | Werte aus `Nur_Eingabedateien` |
| 7 | `Nummern` | Auswählen | Werte aus `Nummern` |
| 8 | `Quartal_vollstaendig` | Bedingung | zwei Zeilen, mit **Und** verbunden. Die Schritte 9 bis 13 kommen in **Ja**, **Nein** bleibt leer |
| 9 | `Dateien_lesen` | Auf alle anwenden | Ergebnis von `Nur_Eingabedateien`, Parallelität `1` |
| 9a | `Dateiinhalt` | SharePoint: Dateiinhalt abrufen | Bezeichner aus Schritt 9, **Inhaltstyp ableiten**: Nein |
| 9b | `Datei_anhaengen` | An Arrayvariable anfügen | Variable `Dateien`, Wert aus `flow.json` |
| 10 | `Bericht_anfordern` | HTTP | siehe Schritt 4 |
| 11 | `Bericht_speichern` | SharePoint: Datei erstellen | Ordner `Berichte`, Name und Inhalt aus `flow.json` |
| 12 | `Bericht_Link` | SharePoint: Dateieigenschaften abrufen | Id aus Schritt 11 |
| 13 | `Team_informieren` | Teams: Nachricht in einem Chat oder Kanal posten | Posten als Flow-Bot, Posten in Kanal, Text aus `flow.json` |

Nach dem Bereich `Pruefung` kommt ein zweiter Bereich `Fehler_melden`:

1. Öffne bei `Fehler_melden` die Einstellung **Ausführen nach**.
2. Wähle **ist fehlgeschlagen** und **Timeout**. Entferne den Haken bei **ist erfolgreich**.
3. Füge drei Aktionen ein: `Grund` (Verfassen), `Verantwortliche_informieren` (Outlook: E-Mail senden V2) und `Lauf_als_Fehler_beenden` (Beenden, Status Fehler).

## Schritt 4: Die Verbindung zur Prüfung

In der Aktion `Bericht_anfordern`:

1. Methode `POST`. Adresse: die Adresse der Funktion und dahinter `/api/reconcile`.
2. Zwei Kopfzeilen: `Content-Type` mit `application/json` und `x-functions-key` mit dem Schlüssel.
3. Textkörper aus `flow.json`.
4. Öffne die **Einstellungen** und schalte **Sichere Eingaben** ein. Dann steht der Schlüssel nicht im Ausführungsverlauf.

Wer den Flow bearbeiten darf, kann den Schlüssel sehen. Gib nur wenigen Personen dieses Recht. Die IT kann den Schlüssel jederzeit erneuern.

## Schritt 5: Testen

1. Lege vier Dateien in einen Quartalsordner. Erwartung: Der Flow läuft, aber es kommt keine Nachricht.
2. Lege die fünfte Datei dazu. Erwartung: Nach einigen Minuten kommt genau eine Nachricht in Teams.
3. Lege in einem Testordner statt `mediaplan.xlsx` eine leere Datei mit diesem Namen ab. Erwartung: Die verantwortliche Person bekommt eine E-Mail mit dem Grund.

## Gut zu wissen

- Jede neue Datei startet einen Lauf. Nur der Lauf der letzten Datei prüft. So entsteht ein Bericht und nicht fünf.
- Eine überschriebene Datei startet keinen Lauf. Für eine Korrektur: alte Datei löschen, neue Datei hochladen.
- Fehlt eine Datei, wartet der Ordner. Der Flow erinnert niemanden.
- Der Flow wartet höchstens zwei Minuten auf die Prüfung.

## Platzhalter in `flow.json`

| Name | Bedeutung |
|---|---|
| `SharePointSite` | Adresse der Website |
| `LibraryId` | die Bibliothek, in Power Automate ein Auswahlfeld |
| `InboxFolder`, `ReportFolder` | Eingang und Berichte |
| `TeamsTeamId`, `TeamsChannelId` | Team und Kanal, in Power Automate Auswahlfelder |
| `OwnerMail` | Adresse der verantwortlichen Person |
| `FunctionUrl`, `FunctionKey` | Adresse und Schlüssel der Funktion. Der Schlüssel hat in der Datei keinen Wert |
