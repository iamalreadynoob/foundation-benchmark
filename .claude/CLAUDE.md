# foundation-benchmark

Asks every model on an OpenAI-compatible API the same four questions about Asimov's Foundation and saves the answers to CSV. It measures model opinion and bias, so there are no right answers.

## Commands

- `uv sync && uv run pre-commit install`: install, including the git hook
- `uv run pre-commit run --all-files`: lint and format with ruff (tracked files only)
- `uv run benchmark.py --list`: show the selected models (free, no completions)
- `uv run benchmark.py --models ID [ID ...]`: cheap check on specific models
- `uv run benchmark.py`: full run. This costs money (1,200+ requests on OpenRouter), so ask before running it.

There are no tests yet.

## Conventions

- Configuration comes only from `.env` (`BASE_URL`, `API_KEY`), never from shell variables.
- Keep it provider-neutral: OpenRouter metadata is optional, and plain OpenAI-style model lists must still work.
- Each question is a separate conversation. Never add context about the user: `user_favorite` depends on its absence.
- Failed requests are recorded as rows in the CSV, not dropped.
- Keep `MAX_OUTPUT_TOKENS` set: OpenRouter reserves the full limit's cost per in-flight request, so removing it brings back 402 errors.
- Many models ignore `response_format`, so each prompt must also state the JSON format.
