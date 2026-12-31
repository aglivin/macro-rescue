"""A small quarter whose amounts stand exactly on, just below and just above every limit."""

from pathlib import Path

from tools.make_data import write_csv, write_xlsx

PERIOD = "2026-Q4"
GOLDEN = Path(__file__).with_name("limits_2026-Q4.csv")
KW = 45
DAY = "03.11.2026"

ORDERED = 1904.76
REPORTED = {
    "TV": {"exact": (2000.0, 100.0), "over": (2001.0, 100.0)},
    "Hörfunk": {"exact": (2000.0, 100.0), "over": (2001.0, 100.0)},
    "Print": {"exact": (2100.0, 100.0), "over": (2101.0, 100.0)},
    "Kino": {"exact": (2100.0, 100.0), "over": (2101.0, 100.0)},
}
TRACKED = {
    "TV": {"exact": 3225.81, "over": 3227.34},
    "Hörfunk": {"exact": 3225.81, "over": 3227.34},
    "Print": {"exact": 3379.42, "over": 3380.95},
    "Kino": {"exact": 3379.42, "over": 3380.95},
}
DISCOUNTS = {"Quellmar": 1.2, "Brenhof": -0.1}


def number(value: float) -> str:
    return f"{value:.2f}".replace(".", ",")


class Limits:
    def __init__(self) -> None:
        self.plan: list[tuple] = []
        self.orders: list[tuple] = []
        self.agency: list[tuple] = []
        self.tracking: list[tuple] = []
        for medium in REPORTED:
            for case in ("exact", "over"):
                self._order_against_agency(medium, case)
                self._agency_against_tracking(medium, case)
        self._minimum()
        self._discounts()

    def _planned(self, brand: str, medium: str, week: int, discount: float = 0.1) -> None:
        row = ("Test", brand, medium, "Test", week, 1, 2500.0, discount, 0.0)
        self.plan.append(row)

    def _ordered(self, brand: str, medium: str, week: int, net: float) -> None:
        ident = f"A-{len(self.orders) + 1:03d}"
        self.orders.append((ident, "01.10.2026", brand, medium, week, number(net), "bestellt"))

    def _reported(self, brand: str, medium: str, week: int, net: float, levy: float) -> None:
        self.agency.append((brand, week, medium, 1, net, 0.0, levy))

    def _tracked(self, brand: str, medium: str, gross: float) -> None:
        ident = f"T-{len(self.tracking) + 1:03d}"
        self.tracking.append((ident, DAY, medium, "Test", f"{brand} Aktion", number(gross)))

    def _order_against_agency(self, medium: str, case: str) -> None:
        week = KW if case == "exact" else KW + 1
        self._planned("Tarkona", medium, week)
        self._ordered("Tarkona", medium, week, ORDERED)
        self._reported("Tarkona", medium, week, *REPORTED[medium][case])

    def _agency_against_tracking(self, medium: str, case: str) -> None:
        brand = "Sorvelin" if case == "exact" else "Feldora"
        self._planned(brand, medium, KW)
        self._ordered(brand, medium, KW, ORDERED)
        self._reported(brand, medium, KW, 1900.0, 100.0)
        self._tracked(brand, medium, TRACKED[medium][case])

    def _minimum(self) -> None:
        for week, net in ((KW, 50.0), (KW + 1, 49.99)):
            self._ordered("Almedo", "TV", week, net)
        self._tracked("Almedo", "Print", 50.0)
        self._tracked("Almedo", "Kino", 49.99)

    def _discounts(self) -> None:
        for brand, discount in DISCOUNTS.items():
            self._planned(brand, "TV", KW, discount)


def write_limits(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    limits = Limits()
    title = [("Mediaplan Test",), (f"Quartal {PERIOD}",), ("Beträge in EUR",)]
    head = ("Kampagne", "Marke", "Mediengattung", "Werbeträger", "KW", "Schaltungen")
    plan = [*title, (*head, "Brutto", "Rabatt", "Netto"), *limits.plan]
    write_xlsx(folder / "mediaplan.xlsx", "Mediaplan", plan, {"A:D": 22})
    head = ("Marke", "KW", "Mediengattung", "Schaltungen", "Netto", "Provision", "Werbeabgabe")
    write_xlsx(folder / "agentur_report.xlsx", "Report", [head, *limits.agency], {"A:G": 16})
    head = ("Auftragsnr", "Datum", "Marke", "Mediengattung", "KW", "Netto", "Status")
    write_csv(folder / "auftraege.csv", "cp1252", head, limits.orders)
    head = ("TrackingID", "Datum", "Mediengattung", "Werbeträger", "Sujettext", "Bruttowerbewert")
    write_csv(folder / "werbetracking.csv", "cp1252", head, limits.tracking)
    head = ("SujetID", "Datum", "Plattform", "Anzeigentext", "Landingpage")
    creative = ("S-1", DAY, "Test", "Kestrin Aktion", "https://www.example.com")
    write_csv(folder / "online_sujets.csv", "utf-8-sig", head, [creative])
