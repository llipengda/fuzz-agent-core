"""Bind the host's model policy once per process. Web snapshots take precedence."""

from pathlib import Path

# Resolve the host directory before following the individual module link.
_POLICY_FILE = Path(__file__).parents[1].resolve() / "model-policy.txt"


def _read_policy(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError) as exc:
        raise RuntimeError(f"Cannot read {path}. Expected cli-web or web-only.") from exc


POLICY = _read_policy(_POLICY_FILE)
if POLICY == "cli-web":
    from core import model_config_cli as _policy
elif POLICY == "web-only":
    from core import model_config_web as _policy
else:
    raise RuntimeError(f"Invalid model policy in {_POLICY_FILE}. Expected cli-web or web-only.")

DIAGNOSIS_MODEL_HELP = _policy.DIAGNOSIS_MODEL_HELP
load_env = _policy.load_env
cli_defaults = _policy.cli_defaults
cli_chat_options = _policy.cli_chat_options
cli_embedding = _policy.cli_embedding
print_reasoning = _policy.print_reasoning
prepare_cli_diagnosis = _policy.prepare_cli_diagnosis
