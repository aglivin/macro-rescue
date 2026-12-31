"""Generate the synthetic input files of both quarters."""

import argparse
import csv
import datetime as dt
import random
from collections import defaultdict
from dataclasses import dataclass, replace
from pathlib import Path

import xlsxwriter

ROOT = Path(__file__).parents[1]
SEED = 20260701
QUARTERS = {
    "2026-Q3": (dt.date(2026, 7, 1), dt.date(2026, 9, 30)),
    "2026-Q4": (dt.date(2026, 10, 1), dt.date(2026, 12, 31)),
}
BRANDS = {
    "Tarkona": ("Kaffee", "Espresso", "Crema", "Kaffeebohnen"),
    "Sorvelin": ("Pflege", "Shampoo", "Duschgel", "Handcreme"),
    "Quellmar": ("Mineralwasser", "Mineralwasser still", "Sprudel"),
    "Brenhof": ("Butter", "Joghurt", "Bergkäse", "Vollmilch"),
    "Feldora": ("Gemüse", "Erbsen", "Karotten", "Blattsalat"),
    "Almedo": ("Snacks", "Chips Paprika", "Nüsse", "Cracker"),
    "Kestrin": ("Reinigung", "Allzweckreiniger", "Spülmittel"),
    "Brauwin": ("Bier", "Pils", "Märzen", "Radler"),
}
MEDIA = {
    "TV": (18000, (4, 8), ("Bergblick TV", "Kanal Talwelle", "Regional Eins TV")),
    "Hörfunk": (5200, (4, 8), ("Radio Talwelle", "Welle Mitte", "Radio Seeblick")),
    "Print": (4300, (1, 3), ("Abendblatt Mitte", "Talwelle Woche", "Das Hausmagazin")),
    "Außenwerbung": (6500, (1, 3), ("Citylight Zentrum", "Großfläche Ring", "Rolling Board Nord")),
    "Kino": (1800, (2, 4), ("Lichtspiel am Park", "Kinocenter Ost")),
    "Online": (2400, (1, 3), ("Suchnetz", "Videoportal", "Bannernetz")),
}
STRICT = ("TV", "Hörfunk")
SUMMER = ("Quellmar", "Brauwin", "Feldora")
ADVENT = ("Tarkona", "Almedo", "Brenhof")
TEMPLATES = (
    "{b} {p} jetzt im Angebot",
    "{b} {p}, nur diese Woche",
    "Der neue Genuss: {b} {p}",
    "{b} {p} -25 %",
    "Aktion! {b} {p} zum Dauertiefpreis",
    "Eigenmarke {b} {p}, Qualität aus der Region",
    "{b} {p}, 2 + 1 gratis",
)
SPELLINGS = {
    "2026-Q3": {
        "Tarkona": ("Tarkonna", "Tarcona", "Tar kona"),
        "Sorvelin": ("Sorvellin", "Sörvelin"),
        "Quellmar": ("Quell mar", "Quelmar", "Quell\u00a0mar"),
        "Brenhof": ("Brenhoff", "Brennhof", "Bren hof"),
        "Feldora": ("Feld-Ora", "Fëldora", "Felldora"),
        "Almedo": ("Alm Edo", "Almeddo"),
        "Kestrin": ("Cestrin", "KESTRÍN"),
        "Brauwin": ("Brau Win", "Brauvin"),
    },
    "2026-Q4": {
        "Tarkona": ("Tarknoa", "Tar-Kona", "Tärkona"),
        "Sorvelin": ("Sorvlin", "Sor velin", "Sorvelyn"),
        "Quellmar": ("Quell-Mar", "Qellmar", "Quellmaar"),
        "Brenhof": ("Brennhof", "Brehnof", "Bren-Hof"),
        "Feldora": ("Feld\u00a0Ora", "Feldorra", "Fedlora"),
        "Almedo": ("Almdeo", "Alm-Edo", "Allmedo"),
        "Kestrin": ("Kestrinn", "Kes trin", "Kesstrin"),
        "Brauwin": ("Brauwinn", "Brau-Win", "Bruawin"),
    },
}
FALSE_FRIENDS = (
    "Quelle der Erholung: Thermenwochenende",
    "Quelle Naturbad, Saisonkarte",
    "Brennholz trocken, Lieferung frei Haus",
    "Brennholz Aktion, Buche und Fichte",
    "Brauwirt Stammtisch jeden Freitag",
    "Beim Brauwirt spielt die Musik",
    "Feldherr, das Brettspiel des Jahres",
    "Almhütte zu vermieten, freie Termine",
    "Almhütte mit Panoramablick",
)
FOREIGN_BRENNHOFER = (
    "Brennhofer Landmilch 1 l",
    "Brennhofer Landmilch, frisch vom Hof",
    "BRENNHOFER LANDMILCH Aktion",
)
STRANGERS = (
    "Möbelhaus Lindtal, Küchenwochen",
    "Autohaus Seeblick, Probefahrt am Samstag",
    "Sporthaus Gipfelruf, alles für den Winter",
    "Optik Klarblick, zweite Brille gratis",
    "Reisebüro Fernweh, Städtereisen",
    "Baumarkt Hammerfest, Gartentage",
    "Buchhandlung Leselampe, Neuerscheinungen",
)
PAIRS = (
    ("Brauwin", "Almedo", "Brauwin Pils mit Almedo Nüssen"),
    ("Almedo", "Quellmar", "Almedo Cracker und dazu Quellmar Sprudel"),
    ("Feldora", "Brenhof", "Feldora Karotten in Brenhof Butter"),
)
SMALL = "unter_50"


@dataclass(frozen=True)
class Spot:
    date: dt.date
    brand: str
    media: str
    week: int
    outlet: str
    text: str
    amount: str | float
    trap: str = ""


def week_of(day: dt.date) -> int:
    return day.isocalendar().week


def german(value: str | float) -> str:
    return value if isinstance(value, str) else f"{value:.2f}".replace(".", ",")


def season(brand: str, week: int) -> float:
    factor = 1.0
    if brand in SUMMER:
        factor = 1.35 if week <= 34 else 0.85
    if brand in ADVENT and 47 <= week <= 51:
        factor = 1.55
    return factor * (0.6 if week >= 52 else 1.0)


def off_half(value: float, *factors: float) -> float:
    while any(abs(value * factor % 1 - 0.5) < 0.004 for factor in factors):
        value = round(value + 0.01, 2)
    return value


class Quarter:
    def __init__(self, period: str, seed: int = SEED) -> None:
        self.period = period
        self.start, self.end = QUARTERS[period]
        self.rng = random.Random(f"{seed}-{period}")
        self.weeks = list(range(week_of(self.start), week_of(self.end) + 1))
        self.code = f"{period[2:4]}{period[-2:]}"
        self.plan: list[tuple] = []
        self.orders: list[tuple] = []
        self.agency: list[tuple] = []
        self.spots: list[Spot] = []
        self.creatives: list[Spot] = []
        self.truth: list[tuple] = []
        self.traps: dict[tuple, str] = {}
        self.cells = self._flights()
        self._assign_traps()
        for key, base in self.cells.items():
            self._cell(key, base)
        self._spot_traps()
        self._other_advertisers()

    def _days(self, week: int) -> list[dt.date]:
        monday = dt.date.fromisocalendar(2026, week, 1)
        days = [monday + dt.timedelta(n) for n in range(6)]
        return [day for day in days if self.start <= day <= self.end]

    def _sunday(self, week: int) -> dt.date | None:
        day = dt.date.fromisocalendar(2026, week, 7)
        return day if self.start <= day <= self.end else None

    def _flights(self) -> dict[tuple, float]:
        cells = {}
        for brand in BRANDS:
            count = self.rng.choice((3, 4, 4, 5))
            for media in sorted(self.rng.sample(list(MEDIA), count), key=list(MEDIA).index):
                length = self.rng.randint(6, 11)
                offset = self.rng.randint(0, len(self.weeks) - length)
                level = MEDIA[media][0] * self.rng.uniform(0.6, 1.5)
                for week in self.weeks[offset : offset + length]:
                    if self.rng.random() < 0.92:
                        noise = self.rng.uniform(0.85, 1.15)
                        cells[brand, media, week] = level * season(brand, week) * noise
        for week in self.weeks:
            cells.setdefault(("Kestrin", "Hörfunk", week), 4100 * self.rng.uniform(0.9, 1.1))
        return cells

    def _assign_traps(self) -> None:
        free = [key for key in self.cells if key[0] != "Kestrin" or key[2] >= 36]
        self.rng.shuffle(free)

        def take(trap: str, count: int, media: tuple[str, ...]) -> None:
            for key in [k for k in free if k[1] in media][:count]:
                free.remove(key)
                self.traps[key] = trap

        loose = ("Print", "Außenwerbung", "Kino")
        every = (*STRICT, *loose, "Online")
        for trap in ("abweichung_4.6", "abweichung_5.4", "abweichung_7.5"):
            take(trap, 2, STRICT)
        for trap in ("abweichung_7.5", "abweichung_9.5", "abweichung_10.5"):
            take(trap, 2, loose)
        take("abweichung_22", 3, every)
        take("agentur_luecke", 5, every)
        take("nicht_beauftragt", 4, every)
        take("nicht_geplant", 3, every)
        take("nur_getrackt", 2, (*STRICT, *loose))
        take("storniert", 3, every)
        take("storniert_ersetzt", 3, every)
        take("Storno", 3, every)
        take("Storno_ersetzt", 2, every)
        take("kleinauftrag", 4, every)

    def _order(self, key: tuple, net: float, status: str, trap: str = "") -> None:
        first = dt.date.fromisocalendar(2026, key[2], 1)
        placed = first - dt.timedelta(self.rng.randint(12, 40))
        self.orders.append((placed, *key, net, status, trap))

    def _cell(self, key: tuple, base: float) -> None:
        brand, media, week = key
        trap = self.traps.get(key, "")
        count = self.rng.randint(*MEDIA[media][1])
        outlet = self.rng.choice(MEDIA[media][2])
        discount = self.rng.choice((0.05, 0.08, 0.1, 0.12, 0.15, 0.2))
        levy = 0.0 if media == "Online" else 0.05
        gross = float(round(base / (1 - discount) / 0.85 / 10) * 10)
        if trap not in ("nicht_geplant", "nur_getrackt"):
            campaign = f"{brand} {'Sommer' if week < 40 else 'Herbst/Winter'} 2026"
            net = round(gross * (1 - discount), 2)
            self.plan.append((campaign, *key[:2], outlet, week, count, gross, discount, net))
        ordered = round(gross * (1 - discount) * 0.85, 2)
        if media == "Online":
            ordered = float(int(ordered)) + self.rng.choice((0.0, 0.5))
        ordered = ordered if levy == 0 else off_half(ordered, 1.05)
        cancelled = trap.split("_")[0]
        if cancelled in ("storniert", "Storno"):
            self._order(key, ordered, cancelled, cancelled)
        if trap not in ("storniert", "Storno", "nicht_beauftragt", "nur_getrackt"):
            status = self.rng.choice(("bestellt", "fakturiert", "fakturiert"))
            if self.rng.random() < 0.15 and levy:
                part = round(ordered * 0.4, 2)
                self._order(key, part, status)
                self._order(key, round(ordered - part, 2), status)
            else:
                self._order(key, ordered, status)
        if trap == "kleinauftrag":
            self._order(key, float(self.rng.randint(15, 49)), "bestellt", SMALL)
        if trap in ("storniert", "Storno"):
            return
        self._report(key, ordered, levy, count, trap)
        self._advertise(key, ordered, count, outlet)

    def _report(self, key: tuple, ordered: float, levy: float, count: int, trap: str) -> None:
        label = "|".join(map(str, key))
        if trap in ("agentur_luecke", "nur_getrackt"):
            self.truth.append(("agentur_report.xlsx", label, key[0], trap))
            return
        net = ordered
        if trap.startswith("abweichung"):
            sign = self.rng.choice((-1, 1))
            net = round(ordered * (1 + sign * float(trap.split("_")[1]) / 100), 2)
        if levy:
            while abs((net + round(net * levy, 2)) % 1 - 0.5) < 0.004:
                net = round(net + 0.01, 2)
        elif net != ordered:
            net = float(round(net))
        fee = round(net / 0.85 * 0.15, 2)
        self.agency.append((key[0], key[2], key[1], count, net, fee, round(net * levy, 2)))
        if trap.startswith(("abweichung", "nicht")):
            self.truth.append(("agentur_report.xlsx", label, key[0], trap))

    def _text(self, brand: str) -> str:
        name = brand.upper() if self.rng.random() < 0.15 else brand
        product = self.rng.choice(BRANDS[brand])
        return self.rng.choice(TEMPLATES).format(b=name, p=product)

    def _advertise(self, key: tuple, net: float, count: int, outlet: str) -> None:
        brand, media, week = key
        if media == "Online":
            for _ in range(count):
                day = self.rng.choice(self._days(week))
                self.creatives.append(Spot(day, *key, outlet, self._text(brand), 0.0))
            return
        total = net / 0.62 * self.rng.uniform(0.985, 1.015)
        weights = [self.rng.uniform(0.7, 1.3) for _ in range(count)]
        text = self._text(brand)
        for weight in weights:
            day = self.rng.choice(self._days(week))
            amount = round(total * weight / sum(weights), 2)
            self.spots.append(Spot(day, *key, outlet, text, amount))

    def _change(self, spots: list[Spot], count: int, trap: str, change, test) -> None:
        options = [
            n
            for n, spot in enumerate(spots)
            if not spot.trap
            and test(spot)
            and (spot.brand, spot.media, spot.week) not in self.traps
            and (spot.brand != "Kestrin" or spot.week >= 36)
        ]
        for n in self.rng.sample(options, min(count, len(options))):
            spots[n] = replace(change(spots[n]), trap=trap)

    def _misspell(self, spot: Spot) -> Spot:
        spelling = self.rng.choice(SPELLINGS[self.period][spot.brand])
        product = self.rng.choice(BRANDS[spot.brand])
        return replace(spot, text=self.rng.choice(TEMPLATES).format(b=spelling, p=product))

    def _to_sunday(self, spot: Spot) -> Spot:
        return replace(spot, date=self._sunday(spot.week))

    def _pair(self, spot: Spot) -> Spot:
        return replace(spot, text=next(text for main, _, text in PAIRS if main == spot.brand))

    def _spot_traps(self) -> None:
        def on_air(spot: Spot) -> bool:
            return spot.media != "Print" and self._sunday(spot.week) is not None

        edge = self.weeks[-2] if self.period == "2026-Q4" else self.weeks[0]
        self._change(
            self.spots, 2, "sonntag", self._to_sunday, lambda s: on_air(s) and s.week == edge
        )
        self._change(self.spots, 14, "sonntag", self._to_sunday, on_air)
        self._change(self.spots, 16, "schreibweise", self._misspell, lambda s: True)
        self._change(
            self.spots, 6, "betrag_unlesbar", lambda s: replace(s, amount="k.A."), lambda s: True
        )
        mains = {main for main, _, _ in PAIRS}
        self._change(self.spots, 4, "zwei_marken", self._pair, lambda s: s.brand in mains)
        self._change(self.creatives, 3, "sonntag", self._to_sunday, on_air)
        self._change(self.creatives, 6, "schreibweise", self._misspell, lambda s: True)
        for spot in self.rng.sample([s for s in self.spots if not s.trap], 6):
            amount = round(self.rng.uniform(12, 49), 2)
            self.spots.append(replace(spot, amount=amount, trap=SMALL))

    def _other(self, media: str, text: str, trap: str, week: int | None = None) -> Spot:
        week = week or self.rng.choice(self.weeks)
        day = self.rng.choice(self._days(week))
        amount = round(MEDIA[media][0] * self.rng.uniform(0.15, 0.6), 2)
        return Spot(day, "", media, week, self.rng.choice(MEDIA[media][2]), text, amount, trap)

    def _other_advertisers(self) -> None:
        offline = [media for media in MEDIA if media != "Online"]
        own = [key for key in self.cells if key[0] == "Brenhof" and key[1] != "Online"]
        for number, text in enumerate(FOREIGN_BRENNHOFER * 3):
            media, week = self.rng.choice(own)[1:] if number % 2 else (None, None)
            media = media or self.rng.choice(offline)
            self.spots.append(self._other(media, text, "fremder_brennhofer", week))
        for text in FALSE_FRIENDS * 2:
            self.spots.append(self._other(self.rng.choice(offline), text, "falscher_freund"))
        for _ in range(170):
            text = self.rng.choice(STRANGERS)
            self.spots.append(self._other(self.rng.choice(offline), text, ""))
        for text in (*FOREIGN_BRENNHOFER[:2], *self.rng.sample(FALSE_FRIENDS, 5)):
            trap = "fremder_brennhofer" if text.startswith("Brennhofer") else "falscher_freund"
            self.creatives.append(self._other("Online", text, trap))
        for _ in range(12):
            self.creatives.append(self._other("Online", self.rng.choice(STRANGERS), ""))


def write_csv(path: Path, encoding: str, header: tuple, rows: list[tuple]) -> None:
    with path.open("w", encoding=encoding, newline="") as handle:
        writer = csv.writer(handle, delimiter=";", lineterminator="\r\n")
        writer.writerow(header)
        writer.writerows(rows)


def write_xlsx(path: Path, sheet: str, rows: list[tuple], widths: dict[str, int]) -> None:
    book = xlsxwriter.Workbook(str(path))
    book.set_properties({"created": dt.datetime(2026, 1, 1)})
    page = book.add_worksheet(sheet)
    for number, row in enumerate(rows):
        page.write_row(number, 0, row)
    for columns, width in widths.items():
        page.set_column(columns, width)
    book.close()


def numbered(spots: list[Spot], prefix: str, rng: random.Random) -> list[tuple[str, Spot]]:
    mixed = sorted(spots, key=lambda spot: (spot.text, spot.amount == "k.A.", str(spot.amount)))
    rng.shuffle(mixed)
    mixed.sort(key=lambda spot: spot.date)
    return [(f"{prefix}-{number:05d}", spot) for number, spot in enumerate(mixed, 1)]


def write_quarter(period: str, folder: Path, seed: int = SEED) -> None:
    quarter = Quarter(period, seed)
    folder.mkdir(parents=True, exist_ok=True)
    head = ("Kampagne", "Marke", "Mediengattung", "Werbeträger", "KW", "Schaltungen")
    title = [("Mediaplan Eigenmarken",), (f"Quartal {period}",), ("Beträge in EUR, ohne Abgaben",)]
    plan = [*title, (*head, "Brutto", "Rabatt", "Netto"), *quarter.plan]
    write_xlsx(folder / "mediaplan.xlsx", "Mediaplan", plan, {"A:D": 22})
    head = ("Marke", "KW", "Mediengattung", "Schaltungen", "Netto", "Provision", "Werbeabgabe")
    report = sorted(quarter.agency, key=lambda row: (row[1], row[0], row[2]))
    write_xlsx(folder / "agentur_report.xlsx", "Report", [head, *report], {"A:G": 16})
    truth = []
    orders = []
    for number, row in enumerate(sorted(quarter.orders, key=lambda row: row[:5]), 1):
        placed, brand, media, week, net, status, trap = row
        ident = f"A{quarter.code}-{number:04d}"
        day = placed.strftime("%d.%m.%Y")
        orders.append((ident, day, brand, media, week, german(net), status))
        if trap:
            truth.append(("auftraege.csv", ident, brand, trap))
    head = ("Auftragsnr", "Datum", "Marke", "Mediengattung", "KW", "Netto", "Status")
    write_csv(folder / "auftraege.csv", "cp1252", head, orders)
    truth += sorted(quarter.truth)
    tracking = numbered(quarter.spots, f"T{quarter.code}", quarter.rng)
    head = ("TrackingID", "Datum", "Mediengattung", "Werbeträger", "Sujettext", "Bruttowerbewert")
    rows = [
        (i, s.date.strftime("%d.%m.%Y"), s.media, s.outlet, s.text, german(s.amount))
        for i, s in tracking
    ]
    write_csv(folder / "werbetracking.csv", "cp1252", head, rows)
    creatives = numbered(quarter.creatives, f"S{quarter.code}", quarter.rng)
    head = ("SujetID", "Datum", "Plattform", "Anzeigentext", "Landingpage")
    rows = [
        (i, s.date.strftime("%d.%m.%Y"), s.outlet, s.text, f"https://www.example.com/aktion/{i}")
        for i, s in creatives
    ]
    write_csv(folder / "online_sujets.csv", "utf-8-sig", head, rows)
    for name, found in (("werbetracking.csv", tracking), ("online_sujets.csv", creatives)):
        truth += [(name, ident, spot.brand, spot.trap) for ident, spot in found]
    write_csv(folder / "truth.csv", "utf-8", ("Quelle", "ID", "Marke", "Falle"), truth)
    traps = defaultdict(int)
    for row in truth:
        traps[row[3]] += 1
    print(period, len(tracking), "tracking rows,", len(quarter.cells), "cells", dict(traps))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=Path, default=ROOT / "data")
    parser.add_argument("--seed", type=int, default=SEED)
    options = parser.parse_args()
    for period in QUARTERS:
        write_quarter(period, options.target / period, options.seed)


if __name__ == "__main__":
    main()
