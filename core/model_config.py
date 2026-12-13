"""Select the model policy for a process entry point, including its worker threads."""

from collections.abc import Generator
from contextlib import contextmanager
from typing import Literal

from core import chat_endpoint, model_config_web
from core.embedding_endpoint import EmbeddingEndpoint

Policy = Literal["cli", "web"]
_mode: Policy = "web"


@contextmanager
def use_policy(mode: Policy) -> Generator[None, None, None]:
    """Scope a startup choice to the entry point, never to a request."""
    global _mode
    if mode not in ("cli", "web"):
        raise ValueError(f"Unknown model policy: {mode!r}")
    previous = _mode
    _mode = mode
    try:
        yield
    finally:
        _mode = previous


def _provider():
    if _mode == "cli" and chat_endpoint.worker_chat_endpoint is None:
        from core import model_config_cli

        return model_config_cli
    return model_config_web


def load_env(*, override: bool = True) -> None:
    _provider().load_env(override=override)


def cli_defaults() -> chat_endpoint.ModelDefaults:
    return _provider().cli_defaults()


def cli_chat_options() -> chat_endpoint.ChatEndpointOptions:
    return _provider().cli_chat_options()


def cli_embedding() -> EmbeddingEndpoint:
    return _provider().cli_embedding()


def print_reasoning() -> bool:
    return _provider().print_reasoning()


def prepare_cli_diagnosis() -> None:
    _provider().prepare_cli_diagnosis()


def diagnosis_model_help() -> str:
    return _provider().DIAGNOSIS_MODEL_HELP
