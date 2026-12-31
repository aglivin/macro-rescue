import sys
from pathlib import Path

from openpyxl import Workbook

PLANNED = [
    ("Tarkona", 41, "TV", 18200.5),
    ("Brenhof", 41, "Print", 3900.0),
    ("Quellmar", 42, "Hörfunk", 5120.75),
    ("Sorvelin", 43, "Online", 2980.0),
    ("Feldora", 44, "Kino", 2610.4),
]


def german(value: float) -> str:
    return f"{value:.2f}".replace(".", ",")


def write_period(folder: Path) -> None:
    folder.mkdir(parents=True)
    report = Workbook()
    sheet = report.active
    sheet.title = "Report"
    sheet.append(
        ["Marke", "KW", "Mediengattung", "Schaltungen", "Netto", "Provision", "Werbeabgabe"]
    )
    lines = ["Auftragsnr;Datum;Marke;Mediengattung;KW;Netto;Status"]
    for number, (brand, kw, media, net) in enumerate(PLANNED, start=1):
        reported = net * 1.2 if brand == "Quellmar" else net
        sheet.append([brand, kw, media, 4, reported, 0.15, 0.05])
        lines.append(f"A{number};01.10.2026;{brand};{media};{kw};{german(net)};bestätigt")
    report.save(folder / "agentur_report.xlsx")
    (folder / "auftraege.csv").write_text("\n".join(lines) + "\n", encoding="cp1252")
    plan = Workbook()
    plan.active.title = "Mediaplan"
    plan.save(folder / "mediaplan.xlsx")
    for name in ("werbetracking.csv", "online_sujets.csv"):
        (folder / name).write_text("ID;Datum\n", encoding="cp1252")
    (folder / "truth.csv").write_text("Quelle;ID;Marke;Falle\n", encoding="cp1252")


def write_all(folder: Path) -> None:
    for period in ("2026-Q3", "2026-Q4"):
        write_period(folder / period)


if __name__ == "__main__":
    write_all(Path(sys.argv[1]))
