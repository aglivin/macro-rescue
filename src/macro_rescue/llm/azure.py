import os

from pydantic import BaseModel, ValidationError

from .client import DEFAULT_MODEL, LlmUnavailable, Reply

TOKEN_SCOPE = "https://ai.azure.com/.default"
TIMEOUT_SECONDS = 60


def _sdk(endpoint: str):
    try:
        from azure.identity import DefaultAzureCredential, get_bearer_token_provider
        from openai import OpenAI
    except ImportError as error:
        raise LlmUnavailable("Install the extra 'azure' to call the model") from error
    return OpenAI(
        base_url=f"{endpoint.rstrip('/')}/openai/v1/",
        api_key=get_bearer_token_provider(DefaultAzureCredential(), TOKEN_SCOPE),
        timeout=TIMEOUT_SECONDS,
    )


def _refusal(response) -> str | None:
    for item in response.output:
        for content in getattr(item, "content", None) or []:
            if content.type == "refusal":
                return content.refusal
    return None


class AzureClient:
    def __init__(self, endpoint: str | None = None, deployment: str | None = None, sdk=None):
        endpoint = endpoint or os.environ.get("AZURE_OPENAI_ENDPOINT")
        if not endpoint:
            raise LlmUnavailable("AZURE_OPENAI_ENDPOINT is not set")
        self.model = deployment or os.environ.get("AZURE_OPENAI_DEPLOYMENT") or DEFAULT_MODEL
        self._openai = sdk or _sdk(endpoint)

    def ask[T: BaseModel](self, task: str, prompt: str, schema: type[T]) -> T:
        return self.reply(task, prompt, schema).answer

    def reply[T: BaseModel](self, task: str, prompt: str, schema: type[T]) -> Reply[T]:
        response = self._request(task, prompt, schema)
        if response.status != "completed":
            reason = getattr(response.incomplete_details, "reason", None) or response.status
            raise LlmUnavailable(f"Task '{task}': answer is not complete: {reason}")
        refusal = _refusal(response)
        if refusal is not None:
            raise LlmUnavailable(f"Task '{task}': the model refused: {refusal}")
        if response.output_parsed is None:
            raise LlmUnavailable(f"Task '{task}': the model gave no answer")
        usage = response.usage
        return Reply(
            response.output_parsed, response.model, usage.input_tokens, usage.output_tokens
        )

    def _request(self, task: str, prompt: str, schema: type[BaseModel]):
        from azure.core.exceptions import AzureError
        from openai import OpenAIError

        effort = getattr(schema, "effort", None)
        options = {"reasoning": {"effort": effort}} if effort else {}
        try:
            return self._openai.responses.parse(
                model=self.model, input=prompt, text_format=schema, store=False, **options
            )
        except ValidationError as error:
            raise LlmUnavailable(f"Task '{task}': answer does not match the schema") from error
        except (OpenAIError, AzureError) as error:
            raise LlmUnavailable(f"Task '{task}': {error}") from error
