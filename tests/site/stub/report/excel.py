from openpyxl import Workbook


def write(result, rules, path) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Auffälligkeiten"
    sheet.append(["Marke", "Mediengattung", "KW", "Text"])
    for finding in result.findings:
        sheet.append([finding.key.brand, finding.key.media, finding.key.kw, finding.text_de])
    rule_sheet = workbook.create_sheet("Regeln")
    for rule in rules:
        rule_sheet.append([rule.id, rule.title_de])
    workbook.save(path)
