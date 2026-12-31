from pathlib import Path

import yaml

from macro_rescue.contracts import Rule

DECISIONS = {"rule": "kept", "mistake": "fixed", "question": "open", "dead": "removed"}
GERMAN = {
    "R01": (
        "Kalenderwoche beginnt am Sonntag",
        "Die Woche beginnt im Makro am Sonntag. Ein Spot vom Sonntag zählt deshalb eine Woche "
        "zu spät. Das gilt auch für Online-Sujets.",
    ),
    "R02": (
        "Marke kommt aus einer versteckten Liste",
        "Das Makro sucht die Markennamen des versteckten Blatts tmp2 im Text. Bei zwei Marken "
        "gewinnt die erste in der Liste.",
    ),
    "R03": (
        "Sonderfall Brennhof",
        "Findet die Liste nichts, zählt jeder Text mit „Brennhof“ als Brenhof. So zählt auch "
        "der fremde Werber Brennhofer mit.",
    ),
    "R04": (
        "Toleranz je Medium",
        "Bei TV und Hörfunk sind 5 % Abweichung erlaubt, sonst 10 %.",
    ),
    "R05": (
        "Netto der Agentur",
        "Vom Brutto gehen der Rabatt und 15 % Agenturprovision ab. Die Spalte Netto im "
        "Mediaplan wird nicht benutzt.",
    ),
    "R06": (
        "Werbeabgabe",
        "Auf Plan, Auftrag und Tracking kommen 5 % Werbeabgabe. Online ist ausgenommen.",
    ),
    "R07": (
        "Faktor 0,62 auf das Tracking",
        "Der Bruttowerbewert wird mit 0,62 multipliziert, bevor er mit der Agentur verglichen "
        "wird. Die Herkunft der Zahl ist unbekannt.",
    ),
    "R08": (
        "Stornierte Aufträge",
        "Nur das genaue Wort „storniert“ wird erkannt. Aufträge mit dem Status „Storno“ zählen "
        "weiter mit.",
    ),
    "R09": (
        "Mindestbetrag",
        "Aufträge und Tracking-Zeilen unter 50 Euro werden nicht gezählt.",
    ),
    "R10": (
        "Die Farbe ist der Status",
        "Das Ergebnis steht nur als Zellfarbe im Blatt: Grün passt, Gelb prüfen, Rot fehlt.",
    ),
    "R11": (
        "Betrag wird nie zurückgesetzt",
        "Ist ein Betrag nicht lesbar, rechnet das Makro mit dem Betrag der Zeile davor weiter.",
    ),
    "R12": (
        "Kestrin vor KW 36",
        "Alle Beträge von Kestrin vor Woche 36 werden gelöscht. Der Grund ist unbekannt.",
    ),
    "R13": (
        "Liste „erledigt“",
        "Die Liste liest die Farbe der Zelle zurück. Grün wird zu „erledigt“.",
    ),
    "R14": (
        "Rundung",
        "Die Summe einer Zelle wird vor dem Vergleich auf ganze Euro gerundet, bei ,5 zur "
        "geraden Zahl.",
    ),
    "R15": (
        "Alte Fassung in Modul3",
        "Modul3 enthält eine ältere Fassung mit 3 % Toleranz. Sie wird nie aufgerufen.",
    ),
}


def temporary_rules_from_truth(truth: Path) -> list[Rule]:
    """Stand-in until reader.final_rules is merged; not a result of the reader."""
    entries = yaml.safe_load(truth.read_text(encoding="utf-8"))["rules"]
    return [
        Rule(
            entry["id"],
            GERMAN[entry["id"]][0],
            entry["title"],
            GERMAN[entry["id"]][1],
            entry["effect"],
            entry["kind"],
            entry["module"],
            entry["line_from"],
            entry["line_to"],
            entry["quote"],
            DECISIONS[entry["kind"]],
        )
        for entry in entries
    ]
