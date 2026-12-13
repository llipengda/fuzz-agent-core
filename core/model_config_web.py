"""The Web-only host requires a selected model and never reads CLI settings."""

from typing import NoReturn

from core.chat_endpoint import ModelNotConfigured

DIAGNOSIS_MODEL_HELP = "Requires a worker model configuration (standalone --llm is unavailable)"


def load_env(*, override: bool = True) -> None:
    """This host has no local environment configuration."""


def _missing_profile() -> NoReturn:
    raise ModelNotConfigured("Select a model configured through the model API before running an agent")


cli_chat_options = _missing_profile
cli_defaults = _missing_profile


def print_reasoning() -> bool:
    return False


def cli_embedding() -> NoReturn:
    raise ValueError("Embedding configuration is required")


def prepare_cli_diagnosis() -> NoReturn:
    raise ModelNotConfigured("LLM diagnosis requires a model selected through the model API")
