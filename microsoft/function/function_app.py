import json
import logging
import os
from functools import cache
from pathlib import Path

import azure.functions as func
import service

RULES_FILE = Path(__file__).with_name("rules.json")
log = logging.getLogger("macro_rescue.function")

app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)


@app.route(route="reconcile", methods=["POST"])
def reconcile(req: func.HttpRequest) -> func.HttpResponse:
    return respond(service.reconcile(req.get_body(), load_tools))


@app.route(route="health", methods=["GET"])
def health(req: func.HttpRequest) -> func.HttpResponse:
    return respond(service.health(load_rules(), engine_ready(), model_configured()))


def respond(reply: service.Reply) -> func.HttpResponse:
    return func.HttpResponse(
        json.dumps(reply.body, ensure_ascii=False),
        status_code=int(reply.status),
        mimetype="application/json",
        charset="utf-8",
    )


def model_configured() -> bool:
    return bool(os.environ.get("AZURE_OPENAI_ENDPOINT"))


def engine_ready() -> bool:
    try:
        load_tools()
    except Exception:
        log.exception("engine is not ready")
        return False
    return True


@cache
def load_tools() -> service.Tools:
    from macro_rescue import engine
    from macro_rescue.report import excel

    return service.Tools(engine.run, excel.write, load_rules(), make_resolver())


def make_resolver():
    if not model_configured():
        return None
    from macro_rescue.brands import llm as brands_llm
    from macro_rescue.llm import AzureClient

    return brands_llm.make_resolver(AzureClient())


@cache
def load_rules() -> list:
    from macro_rescue.contracts import Rule

    if not RULES_FILE.is_file():
        return []
    return [Rule(**item) for item in json.loads(RULES_FILE.read_text(encoding="utf-8"))]
