import base64
import binascii
import io
import json
import logging
import re
import tempfile
import threading
import zipfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, fields
from http import HTTPStatus
from pathlib import Path
from typing import Any

from macro_rescue.contracts import BrandMatch, SourceRef

EXPECTED_FILES = (
    "mediaplan.xlsx",
    "auftraege.csv",
    "werbetracking.csv",
    "agentur_report.xlsx",
    "online_sujets.csv",
)
PROFILES = ("corrected", "legacy")
SITE_ONLY = ("text_ru",)
MAX_BODY_BYTES = 20 * 1024 * 1024
MODEL_SECONDS = 60
MODEL_BATCH = 20
PERIOD = re.compile(r"20\d{2}-Q[1-4]")

log = logging.getLogger("macro_rescue.function")


@dataclass(frozen=True)
class Tools:
    run: Callable[..., Any]
    write: Callable[..., None]
    rules: list
    resolver: Callable | None = None


@dataclass(frozen=True)
class Reply:
    status: int
    body: dict[str, Any]


class BadInput(Exception):
    def __init__(self, status: HTTPStatus, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def reconcile(raw: bytes, load_tools: Callable[[], Tools]) -> Reply:
    try:
        period, profile, files = parse(raw)
        return Reply(HTTPStatus.OK, _check(period, profile, files, load_tools()))
    except BadInput as error:
        return _error(error.status, error.code, error.message)
    except Exception:
        log.exception("reconcile failed")
        message = (
            "Die Prüfung ist fehlgeschlagen. Es wurde kein Bericht erstellt. "
            "Bitte die verantwortliche Person informieren."
        )
        return _error(HTTPStatus.INTERNAL_SERVER_ERROR, "interner_fehler", message)


def read_rules(path: Path, kind: type) -> list:
    if not path.is_file():
        return []
    names = [field.name for field in fields(kind)]
    items = json.loads(path.read_text(encoding="utf-8"))
    return [kind(**{name: item[name] for name in names}) for item in items]


def with_deadline(resolver: Callable, seconds: float = MODEL_SECONDS) -> Callable:
    def resolve(texts: list[tuple[SourceRef, str]]) -> list[BrandMatch]:
        stopped = threading.Event()

        def ask() -> list[BrandMatch]:
            found: list[BrandMatch] = []
            for start in range(0, len(texts), MODEL_BATCH):
                if stopped.is_set():
                    break
                found += resolver(texts[start : start + MODEL_BATCH])
            return found

        pool = ThreadPoolExecutor(max_workers=1)
        try:
            return pool.submit(ask).result(timeout=seconds)
        except TimeoutError:
            log.warning("model gave no answer within %s seconds", seconds)
            reason = "Modell hat nicht rechtzeitig geantwortet"
            return [BrandMatch(source, text, None, "review", 0.0, reason) for source, text in texts]
        finally:
            stopped.set()
            pool.shutdown(wait=False, cancel_futures=True)

    return resolve


def health(rules: list, engine_ready: bool, model_configured: bool) -> Reply:
    body = {
        "status": "ok" if engine_ready else "nicht_bereit",
        "expected_files": list(EXPECTED_FILES),
        "rules": len(rules),
        "model_configured": model_configured,
    }
    return Reply(HTTPStatus.OK if engine_ready else HTTPStatus.SERVICE_UNAVAILABLE, body)


def parse(raw: bytes) -> tuple[str, str, dict[str, bytes]]:
    if len(raw) > MAX_BODY_BYTES:
        limit = MAX_BODY_BYTES // (1024 * 1024)
        raise BadInput(
            HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
            "zu_gross",
            f"Die Dateien sind zusammen zu groß. Erlaubt sind {limit} MB pro Aufruf.",
        )
    try:
        body = json.loads(raw)
    except (ValueError, RecursionError):
        body = None
    if not isinstance(body, dict):
        raise _bad("kein_json", "Der Aufruf enthält kein gültiges JSON-Objekt.")
    period = body.get("period")
    if not isinstance(period, str) or not PERIOD.fullmatch(period):
        raise _bad("quartal_ungueltig", "Das Quartal fehlt oder ist falsch. Beispiel: 2026-Q4.")
    profile = body.get("profile", "corrected")
    if profile not in PROFILES:
        raise _bad("profil_ungueltig", f"Das Profil muss {' oder '.join(PROFILES)} sein.")
    return period, profile, _files(body.get("files"))


def _files(items: Any) -> dict[str, bytes]:
    if not isinstance(items, list):
        raise _bad("dateien_fehlen", "Die Liste der Dateien fehlt.")
    files: dict[str, bytes] = {}
    for item in items:
        name = item.get("name") if isinstance(item, dict) else None
        if name not in EXPECTED_FILES:
            allowed = ", ".join(EXPECTED_FILES)
            raise _bad("datei_unbekannt", f"Ein Dateiname ist nicht erlaubt. Erlaubt: {allowed}.")
        if name in files:
            raise _bad("datei_doppelt", f"Die Datei {name} wurde zweimal geschickt.")
        files[name] = _content(name, item.get("content_base64"))
    missing = [name for name in EXPECTED_FILES if name not in files]
    if missing:
        raise _bad("dateien_fehlen", f"Es fehlen Dateien: {', '.join(missing)}.")
    return files


def _content(name: str, encoded: Any) -> bytes:
    try:
        content = base64.b64decode(encoded, validate=True)
    except (binascii.Error, TypeError, ValueError):
        raise _bad("datei_defekt", f"Der Inhalt von {name} ist kein gültiges Base64.") from None
    if not content.strip():
        raise _unreadable(name, "Die Datei ist leer.")
    if name.endswith(".xlsx"):
        _check_workbook(name, content)
    elif b"\0" in content:
        raise _unreadable(name, "Die Datei ist keine CSV-Datei.")
    return content


def _check_workbook(name: str, content: bytes) -> None:
    if not zipfile.is_zipfile(io.BytesIO(content)) or b"xl/workbook.xml" not in content:
        raise _unreadable(name, "Die Datei ist keine Excel-Datei (.xlsx).")


def _check(period: str, profile: str, files: dict[str, bytes], tools: Tools) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as root:
        folder = Path(root) / period
        folder.mkdir()
        for name, content in files.items():
            (folder / name).write_bytes(content)
        try:
            result = tools.run(folder, profile=profile, resolver=tools.resolver)
        except Exception as error:
            message = _domain_message(error, Path(root))
            if message is None:
                raise
            log.warning("input rejected by the engine: %s", type(error).__name__)
            raise BadInput(
                HTTPStatus.UNPROCESSABLE_ENTITY, "datei_nicht_lesbar", message
            ) from error
        report = Path(root) / f"Werbecontrolling_{period}.xlsx"
        tools.write(result, tools.rules, report)
        data = result.to_dict()
        return {
            "period": period,
            "profile": profile,
            "finding_count": len(data["findings"]),
            "findings": [_finding(entry) for entry in data["findings"]],
            "skipped_count": len(data["skipped"]),
            "skipped": data["skipped"],
            "rows_read": data["rows_read"],
            "model_used": any(match["method"] == "llm" for match in data["matches"]),
            "report_name": report.name,
            "report_base64": base64.b64encode(report.read_bytes()).decode("ascii"),
        }


def _finding(entry: dict[str, Any]) -> dict[str, Any]:
    return {name: value for name, value in entry.items() if name not in SITE_ONLY}


def _domain_message(error: Exception, root: Path) -> str | None:
    if not type(error).__module__.startswith("macro_rescue."):
        return None
    message = str(error)
    for path in {str(root), str(root.resolve())}:
        message = message.replace(path, "")
    if not message.strip() or re.search(r"[\\/\n]", message):
        return "Eine der Dateien hat nicht den erwarteten Aufbau. Bitte Blatt und Spalten prüfen."
    return message


def _bad(code: str, message: str) -> BadInput:
    return BadInput(HTTPStatus.BAD_REQUEST, code, message)


def _unreadable(name: str, reason: str) -> BadInput:
    return BadInput(
        HTTPStatus.UNPROCESSABLE_ENTITY, "datei_defekt", f"{name} ist nicht lesbar. {reason}"
    )


def _error(status: HTTPStatus, code: str, message: str) -> Reply:
    return Reply(status, {"error": {"code": code, "message": message}})
