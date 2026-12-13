"""Exercise the shared model selection boundary from either parent checkout."""

from contextlib import ExitStack
from importlib.util import module_from_spec, spec_from_file_location
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import ModuleType
import unittest
from unittest.mock import Mock, patch

if Path.cwd().resolve() == Path(__file__).resolve().parents[1]:
    raise unittest.SkipTest("Run from a parent checkout with core.model_config")

from pydantic import SecretStr

import core
from core import chat_endpoint, model_config
from core.chat_endpoint import ChatEndpoint, ModelDefaults
from core.embedding_endpoint import EmbeddingEndpoint


class HostModelPolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict(os.environ, {"LLM_MODEL": "local-test"}, clear=True))
        stack.enter_context(patch.dict(vars(core)))
        stack.enter_context(patch.dict(sys.modules, {"dotenv": None}))
        self.host = Path(stack.enter_context(TemporaryDirectory()))
        (self.host / "core").mkdir()
        self.link = self.host / "core" / "model_config.py"
        self.link.symlink_to(Path(model_config.__file__).resolve())

    def load_policy(self, value: str | None) -> ModuleType:
        if value is not None:
            (self.host / "model-policy.txt").write_text(value, encoding="utf-8")
        spec = spec_from_file_location("core._policy_probe", self.link)
        if spec is None or spec.loader is None:
            self.fail("Unable to import the temporary policy selector")
        module = module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_cli_host_uses_local_defaults(self) -> None:
        selected = self.load_policy("cli-web\n")
        self.assertEqual(selected.POLICY, "cli-web")
        self.assertEqual(selected.cli_defaults().model, "local-test")

    def test_web_host_rejects_local_defaults(self) -> None:
        selected = self.load_policy("web-only\n")
        self.assertEqual(selected.POLICY, "web-only")
        with self.assertRaises(chat_endpoint.ModelNotConfigured):
            selected.cli_defaults()

    def test_missing_or_invalid_policy_is_an_error(self) -> None:
        for value in (None, "", "  \n", "unexpected", "cli-web\nweb-only\n"):
            with self.subTest(value=value), self.assertRaisesRegex(RuntimeError, r"model-policy\.txt"):
                self.load_policy(value)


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
