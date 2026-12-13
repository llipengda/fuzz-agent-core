"""Exercise the shared model selection boundary from either parent checkout."""

from contextlib import ExitStack
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

if Path.cwd().resolve() == Path(__file__).resolve().parents[1]:
    raise unittest.SkipTest("Run from a parent checkout with project dependencies")

from pydantic import SecretStr

from core import chat_endpoint, model_config
from core.chat_endpoint import ChatEndpoint, ModelDefaults
from core.embedding_endpoint import EmbeddingEndpoint


class EntryPointPolicyTests(unittest.TestCase):
    def test_web_is_the_default_and_cli_choice_is_scoped(self) -> None:
        with patch.dict(os.environ, {"LLM_MODEL": "local-test"}, clear=True):
            with self.assertRaises(chat_endpoint.ModelNotConfigured):
                chat_endpoint.model_defaults()
            with model_config.use_policy("cli"):
                self.assertEqual(chat_endpoint.model_defaults().model, "local-test")
                with ThreadPoolExecutor(max_workers=1) as pool:
                    self.assertEqual(pool.submit(chat_endpoint.model_defaults).result().model, "local-test")
                with model_config.use_policy("web"):
                    with self.assertRaises(chat_endpoint.ModelNotConfigured):
                        chat_endpoint.model_defaults()
                    with self.assertRaises(ValueError):
                        chat_endpoint.embedding_default()
                self.assertEqual(chat_endpoint.model_defaults().model, "local-test")
            with self.assertRaises(chat_endpoint.ModelNotConfigured):
                chat_endpoint.client_options()

    def test_earlier_imports_follow_startup_choice_and_restore_on_error(self) -> None:
        from core.config import load_env

        dotenv = Mock()
        with patch.dict(sys.modules, {"dotenv": dotenv}):
            load_env()
            dotenv.load_dotenv.assert_not_called()
            with self.assertRaisesRegex(RuntimeError, "fixture error"):
                with model_config.use_policy("cli"):
                    load_env()
                    raise RuntimeError("fixture error")
            load_env()
            dotenv.load_dotenv.assert_called_once_with(".env", override=True, verbose=True)

    def test_unknown_policy_never_enables_environment_defaults(self) -> None:
        with self.assertRaisesRegex(ValueError, "Unknown model policy"):
            with model_config.use_policy("unknown"):  # type: ignore[arg-type]
                self.fail("Invalid policy was accepted")
        with self.assertRaises(chat_endpoint.ModelNotConfigured):
            model_config.cli_defaults()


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
        with model_config.use_policy("cli"), patch.dict(sys.modules, {"dotenv": dotenv}):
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
