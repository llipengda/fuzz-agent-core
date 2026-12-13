"""Framework CLI model defaults. The shared Web path always takes precedence."""

import os

from pydantic import SecretStr

from core import chat_endpoint
from core.embedding_endpoint import EmbeddingEndpoint

DIAGNOSIS_MODEL_HELP = (
    "Model for --llm (default: LLM_DIAGNOSER_MODEL, LLM_PEACH_MODEL, LLM_MODEL, then gpt-5.2)"
)


def load_env(*, override: bool = True) -> None:
    if chat_endpoint.worker_chat_endpoint is None:
        import dotenv

        dotenv.load_dotenv(".env", override=override, verbose=override)


def _temperature(key: str, default: float) -> float:
    try:
        return float(os.environ.get(key, default))
    except ValueError:
        return default


def _option(key: str) -> str | None:
    return os.environ.get(key, "").strip() or None


def cli_chat_options() -> chat_endpoint.ChatEndpointOptions:
    # The CLI client uses its own environment defaults.
    return {}


def cli_defaults() -> chat_endpoint.ModelDefaults:
    model = os.environ.get("LLM_MODEL")
    pipeline_model = os.environ.get("LLM_PEACH_MODEL")
    temperature = _temperature("LLM_TEMPERATURE", 0.7)
    return chat_endpoint.ModelDefaults(
        model=model or "gpt-5.2",
        pipeline_model=pipeline_model or model or "gpt-5.4",
        diagnosis_model=os.environ.get("LLM_DIAGNOSER_MODEL") or pipeline_model or None,
        temperature=temperature,
        pipeline_temperature=_temperature("LLM_PEACH_TEMPERATURE", temperature),
        reasoning_format=_option("LLM_REASONING_FORMAT"),
        thinking_type=_option("LLM_THINKING_TYPE"),
        reasoning_effort=_option("LLM_REASONING_EFFORT"),
    )


def print_reasoning() -> bool:
    if chat_endpoint.worker_chat_endpoint is not None:
        return False
    return bool(_option("LLM_REASONING_FORMAT")) or os.environ.get("LLM_PRINT_REASONING", "").lower() in {
        "1", "true", "yes", "on",
    }


def cli_embedding() -> EmbeddingEndpoint:
    return EmbeddingEndpoint(
        chunk_size=int(os.environ.get("LLM_EMBEDDING_CHUNK_SIZE", "64") or "64"),
        model=os.environ.get("LLM_EMBEDDING_MODEL", "text-embedding-ada-002"),
        url=(os.environ.get("LLM_EMBEDDING_BASE_URL")
             or os.environ.get("OPENAI_API_BASE")
             or os.environ.get("OPENAI_BASE_URL")
             or "https://api.openai.com/v1").rstrip("/"),
        api_key=SecretStr(os.environ.get("LLM_EMBEDDING_API_KEY") or os.environ.get("OPENAI_API_KEY", "")),
    )


def prepare_cli_diagnosis() -> None:
    load_env(override=False)
    if not os.environ.get("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY is required when --llm is used")
