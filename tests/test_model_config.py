"""Exercise the shared model selection boundary from either parent checkout."""

from contextlib import ExitStack
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

if Path.cwd().resolve() == Path(__file__).resolve().parents[1]:
    raise unittest.SkipTest("Run from a parent checkout with core.model_config")

from pydantic import SecretStr

from core import chat_endpoint, model_config
from core.chat_endpoint import ChatEndpoint, ModelDefaults
from core.embedding_endpoint import EmbeddingEndpoint


class WebModelConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict(os.environ, {
            "LLM_MODEL": "ambient", "LLM_PEACH_MODEL": "ambient-pipeline",
            "LLM_DIAGNOSER_MODEL": "ambient-diagnosis", "LLM_TEMPERATURE": "0.1",
            "LLM_PEACH_TEMPERATURE": "0.2", "LLM_REASONING_FORMAT": "ambient",
            "LLM_THINKING_TYPE": "enabled", "LLM_REASONING_EFFORT": "high",
            "LLM_PRINT_REASONING": "1", "LLM_EMBEDDING_MODEL": "ambient-embedding",
            "LLM_EMBEDDING_CHUNK_SIZE": "invalid",
        }, clear=True))
        for name in ("cli_defaults", "cli_embedding"):
            stack.enter_context(patch.object(model_config, name, side_effect=AssertionError(name)))

    def test_web_defaults_follow_the_selected_snapshot(self) -> None:
        dotenv = Mock()
        with patch.dict(sys.modules, {"dotenv": dotenv}):
            for name in ("first", "second"):
                embedding = EmbeddingEndpoint(f"{name}-embedding", "https://embed.invalid", SecretStr(""))
                selected = ChatEndpoint(name, "https://chat.invalid", SecretStr(""), embedding)
                with patch.object(chat_endpoint, "worker_chat_endpoint", selected):
                    model_config.load_env()
                    self.assertFalse(model_config.print_reasoning())
                    self.assertEqual(chat_endpoint.model_defaults(), ModelDefaults(name, name))
                    self.assertIs(chat_endpoint.embedding_default(), embedding)
                    self.assertIs(EmbeddingEndpoint.from_environment(), embedding)
        dotenv.load_dotenv.assert_not_called()

    def test_missing_web_embedding_never_uses_cli_settings(self) -> None:
        selected = ChatEndpoint("selected", "https://chat.invalid", SecretStr(""))
        with patch.object(chat_endpoint, "worker_chat_endpoint", selected):
            with self.assertRaisesRegex(ValueError, "Embedding configuration is required"):
                chat_endpoint.embedding_default()
