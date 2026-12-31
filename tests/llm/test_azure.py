import json
from typing import ClassVar

import pytest

from macro_rescue.llm import AzureClient, LlmUnavailable

from .example import PROMPT, TASK, CapitalAnswer

openai = pytest.importorskip("openai")
httpx = pytest.importorskip("httpx2")
ANSWER = json.dumps({"capital": "Vienna", "river": "Danube"})


def text(value):
    return {"type": "output_text", "text": value, "annotations": []}


def body(content, status="completed", details=None):
    message = {
        "id": "m",
        "type": "message",
        "role": "assistant",
        "status": status,
        "content": [content],
    }
    return {
        "id": "r",
        "object": "response",
        "created_at": 0,
        "model": "gpt-5.4-mini-2026-03-17",
        "status": status,
        "incomplete_details": details,
        "output": [message],
        "tools": [],
        "tool_choice": "auto",
        "parallel_tool_calls": False,
        "usage": {
            "input_tokens": 20,
            "output_tokens": 8,
            "total_tokens": 28,
            "input_tokens_details": {"cached_tokens": 0},
            "output_tokens_details": {"reasoning_tokens": 0},
        },
    }


def client(handler, token=lambda: "token"):
    sdk = openai.OpenAI(
        base_url="https://example.invalid/openai/v1/",
        api_key=token,
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    return AzureClient("https://example.invalid", "gpt-5.4-mini", sdk=sdk)


def answering(payload, status=200):
    return client(lambda request: httpx.Response(status, json=payload))


def test_valid_answer_with_model_and_tokens():
    reply = answering(body(text(ANSWER))).reply(TASK, PROMPT, CapitalAnswer)
    assert reply.answer == CapitalAnswer(capital="Vienna", river="Danube")
    assert (reply.model, reply.tokens_in, reply.tokens_out) == ("gpt-5.4-mini-2026-03-17", 20, 8)


def test_request_has_strict_schema_and_is_not_stored():
    sent = []

    def handler(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json=body(text(ANSWER)))

    client(handler).ask(TASK, PROMPT, CapitalAnswer)
    assert sent[0]["model"] == "gpt-5.4-mini"
    assert sent[0]["store"] is False
    assert sent[0]["text"]["format"]["strict"] is True


def test_schema_may_ask_for_more_reasoning():
    sent = []

    class Careful(CapitalAnswer):
        effort: ClassVar[str] = "low"

    def handler(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json=body(text(ANSWER)))

    client(handler).ask(TASK, PROMPT, Careful)
    client(handler).ask(TASK, PROMPT, CapitalAnswer)
    assert sent[0]["reasoning"] == {"effort": "low"}
    assert "reasoning" not in sent[1]


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        (body({"type": "refusal", "refusal": "no"}), "refused"),
        (body(text('{"capital": "Vie')), "schema"),
        (body(text('{"capital": "Vienna"}')), "schema"),
        (
            body(text(ANSWER), "incomplete", {"reason": "max_output_tokens"}),
            "max_output_tokens",
        ),
    ],
)
def test_unusable_answer_is_unavailable(payload, message):
    with pytest.raises(LlmUnavailable, match=message):
        answering(payload).ask(TASK, PROMPT, CapitalAnswer)


@pytest.mark.parametrize("status", [401, 404, 429, 500])
def test_http_error_is_unavailable(status):
    with pytest.raises(LlmUnavailable, match=str(status)):
        answering({"error": {"message": "x"}}, status).ask(TASK, PROMPT, CapitalAnswer)


@pytest.mark.parametrize("error", [httpx.ReadTimeout, httpx.ConnectError])
def test_network_error_is_unavailable(error):
    def handler(request):
        raise error("x", request=request)

    with pytest.raises(LlmUnavailable, match="example"):
        client(handler).ask(TASK, PROMPT, CapitalAnswer)


def test_failed_login_is_unavailable():
    identity = pytest.importorskip("azure.identity")

    def token():
        raise identity.CredentialUnavailableError(message="az login")

    with pytest.raises(LlmUnavailable, match="az login"):
        client(lambda request: None, token).ask(TASK, PROMPT, CapitalAnswer)


def test_missing_endpoint_is_unavailable(monkeypatch):
    monkeypatch.delenv("AZURE_OPENAI_ENDPOINT", raising=False)
    with pytest.raises(LlmUnavailable, match="AZURE_OPENAI_ENDPOINT"):
        AzureClient()
