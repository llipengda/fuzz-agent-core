# fuzz-agent-core

Shared files for `llm-generated-mutators-framework` and `fuzz-agent` live here.
Each parent pins one commit of this repository at `shared/`. The parents keep
their own entry points, dependencies and project tests.
This repository is a source dependency. Run project commands from a parent.

## Make a shared change

Keep the three working copies side by side. Edit files in the standalone
`fuzz-agent-core` checkout and commit them there. Then run these commands in
that same checkout.

```sh
uv run --no-project pin.py
uv run --no-project pin.py --apply
```

The first command previews both parent updates. The second checks both
checkouts before moving either, fetches the committed version from this local
checkout, and stages the gitlinks and any new or removed links. It leaves both
parent commits and all remotes to the maintainer. Inspect the result using
`git diff --cached --submodule=log` in each parent. To update one checkout or use a different
layout, pass its directory explicitly, for example
`uv run --no-project pin.py --apply ../fuzz-agent`.

If a parent has edits inside `shared/`, preserve that work before changing
versions. A parent can stay at its previous commit independently. To restore
its recorded version after unstaging a pin, use
`git submodule update --checkout -- shared` from that parent.

## File ownership

- `agent-reference/` and `prompts/` are linked as directories.
- Core owns all of `chat-backend/`, including the conversation prompts, knowledge
  document and service. The host exposes these through individual file links,
  as it does for shared files in `core/`, `peach_dsl/`, `pipeline/` and `examples/`.
  The root `.python-version` is shared as well.
- Core owns `core/model_config.py` and both policy implementations. The
  entry point passes `"cli"` or `"web"` to `model_config.use_policy` for
  the lifetime of the process, including its threads. The default is Web.
  Choose once at startup, never per message. CLI entry points use
  `core/model_config_cli.py`. The API and each fresh worker select
  `core/model_config_web.py`. A selected Web profile always takes precedence.
  Run `uv run python -m unittest discover -s shared/tests -p test_model_config.py`
  in each parent to check this boundary.
- Keep variant-specific files in the parent. Adding a shared path that would
  replace a local file stops the update. Reconcile ownership before retrying.
- Preserve the host directory when using a linked module's `__file__`.
  Take the parent directories first, then call `.resolve()` on the directory.
  Keep runtime data, generated files, environments and credentials out of Core.

## Git layout

Use a filesystem with symbolic link support. In each parent use
`git submodule update --init --recursive` after cloning or switching versions,
or clone with `--recurse-submodules`. The relative URL `../fuzz-agent-core`
expects Core alongside the parent repositories on the same Git host.
For a trusted local checkout, set the parent's local
`submodule.fuzz-agent-core.url` to the absolute Core path and run
`git -c protocol.file.allow=always submodule update --init -- shared`.
Keep local overrides out of `.gitmodules`. Make the pinned Core commit
available to collaborators before sharing parent commits.
