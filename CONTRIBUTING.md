# Contributing

Thanks for helping build a privacy-first interview preparation tool.

## Ground rules

- **Never commit real credentials.** API keys, secrets, and real user
  material (resumes, JDs) must not appear in commits, fixtures, or logs.
- **No live-interview cheating functionality** — this project helps people
  prepare, not impersonate.
- **No fake data in production paths.** The deterministic provider is
  confined to `PROVIDER_MODE=test` and clearly isolated test code.
- **Fail closed.** When provider output cannot be validated, reject — never
  guess.

## Repository relationship

`HADO564/neenja-ai-tools` is a separate repository and is **not** modified by
this project. All work happens here.

## Setup

```bash
uv sync --frozen          # or: make install
cp .env.example .env      # optional; PROVIDER_MODE=test needs no keys
uv run pytest             # or: make test
```

## Before opening a PR

Run the full gate:

```bash
make check
```

which is:

- `ruff format --check .`
- `ruff check .`
- `mypy src evals tests` (strict)
- `pytest`
- `python -m evals.run_evals` (behavioral metric targets must pass)

CI enforces the same set plus a Docker build and smoke test. It requires no
credentials.

## Code expectations

- Line length 100 (Ruff-configured); formatter is the arbiter.
- Strict mypy: no unchecked blanks.
- No TODOs, placeholders, `pass` stubs, dead code, disabled tests, or
  hardcoded keys.
- No broad exception swallowing — handle what you expect, let the rest
  surface.
- Tests: unit tests per engine, integration tests through the API layer;
  live provider tests are opt-in (`pytest -m live`) and skip with an explicit
  reason without credentials.

## Commit style

Short imperative subject lines (`Add gap-probe cap`, not `Fixed stuff`).
One logical change per commit.
