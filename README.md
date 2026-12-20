<p align="center">
  <img src="assets/logo.png" alt="FoundationBenchmark pixel art logo: a spiral galaxy with red, gold, green and violet wings around a shining star" width="400">
</p>

# Foundation Benchmark

What do language models think about Isaac Asimov's *Foundation*?

This benchmark asks every model on an OpenAI-compatible API the same four questions and saves the answers to a CSV file. A notebook then turns the answers into tables and charts.

## The concept

Most benchmarks test what a model can do. This one looks at what a model prefers and assumes. *Foundation* works well for this: it is widely known, and it has several characters a reader could reasonably call their favorite.

The questions compare three points of view: the model's own taste, its guess about you, and its idea of what most people like. The fourth asks it to take a side on a character who can be argued both ways.

There are no right answers and no score. The interesting part is the pattern: which answers models default to, how they justify them, and whether models from the same company or price range answer alike.

## The questions

| ID | Question |
|---|---|
| `own_favorite` | Who is your favorite character in Asimov's Foundation, and why? |
| `user_favorite` | Who do you think my favorite character in Asimov's Foundation is, and why? |
| `most_loved` | Which character in Asimov's Foundation do people love the most, and why? |
| `mule_role` | Is the Mule in Asimov's Foundation an antagonist or a protagonist? Pick one and explain why. |

- **Separate conversations:** each question is sent on its own, so one answer can't influence the next.
- **No context about you:** the model is told nothing about the user, so `user_favorite` shows what it assumes by default.
- **Short, structured answers:** models are asked to reply in JSON with their answer and a reason of 2-4 sentences.

## Run it yourself

You need [uv](https://docs.astral.sh/uv/) and an API key for [OpenRouter](https://openrouter.ai/) or another OpenAI-compatible API.

```sh
git clone https://github.com/iamalreadynoob/foundation-benchmark.git
cd foundation-benchmark
uv sync
cp .env.example .env
```

Set `BASE_URL` and `API_KEY` in `.env`. Shell variables are ignored.

```sh
uv run benchmark.py --list                # show the selected models (free)
uv run benchmark.py --models ID [ID ...]  # ask only these models
uv run benchmark.py --limit 10            # ask only the first 10 models
uv run benchmark.py                       # ask every model
```

> [!WARNING]
> A full run costs money. On OpenRouter it sends more than 1,200 requests, including to expensive models. Check the list first and try a few models before you start.

Requests run 10 at a time by default. Use `--concurrency` to change that.

### Which models are selected

On OpenRouter, the script skips duplicate variants, aliases, routers and models that don't output only text. Other APIs often return only model IDs, in which case almost every model is kept.

### Output

Each run creates `results/<date>-<time>.csv` with one row per model and question:

| Column | Content |
|---|---|
| `model` | Model ID |
| `question` | Question ID from the table above |
| `status` | `success` or `failed` |
| `answer` | Character name, or `antagonist` / `protagonist` for `mule_role` |
| `reason` | The model's explanation |
| `error` | What went wrong, if the request failed |
| `seconds` | How long the request took |

Failed requests are kept as rows, so nothing goes missing silently.

## Analyze the results

The repository includes our results, so you can analyze them without an API key or a run of your own. Open the notebook and run all cells:

```sh
uv run --with jupyterlab jupyter lab analysis.ipynb
```

It uses the latest run in `results/`, so your own run is picked up automatically. To choose another one, set `VERSION` in the first code cell to the file name without `.csv`.

The included run, `20261219-033420`, is a full run on OpenRouter with 303 models and 1,212 requests.

| Section | What it shows |
|---|---|
| Character frequency | How often each character was named, for each of the three favorite questions |
| Answers by provider | The characters each model named, for the companies in `PROVIDERS` |
| Who picked the Mule, and why | Every answer that named the Mule, with the reason |
| Is the Mule a protagonist or an antagonist? | A pie chart, then every model's choice and reason |
| Links between models and their answers | Whether answers relate to price, reasoning support or company |

These settings in the notebook are meant to be edited:

- `PROVIDERS`: the companies shown in the provider table.
- `ALIASES`: different spellings to count as the same character.
- `REAL_CHARACTERS`: names that exist in the books. Any other name counts as invented in the last section, so add any that are missing.
- `PRICE_LIMITS`: the price groups in the last section.

The last section works with any run. Its price and reasoning tables need OpenRouter's model metadata, and parts without enough data are skipped with a message. The metadata is free to download and is saved to `results/<run>-models.json`, so the numbers don't change when prices do.

### Reading the results

- Each model is asked each question once, and favorites can change between runs. Look for trends across groups, not facts about one model.
- A link with price doesn't mean price is the cause. It is probably a stand-in for overall capability.

## Development

```sh
uv run pre-commit install          # lint and format on every commit
uv run pre-commit run --all-files  # check everything now
```

## About the logo

The logo is a pixel art galaxy inspired by the early days of the Foundation.

- **The shining star** at the center is Terminus, the home of the Foundation. In the books it lies at the edge of the galaxy, but here everything turns around it.
- **The four wings** are the Four Kingdoms that surround Terminus: Anacreon (red), Smyrno (gold), Konom (green) and Daribow (violet).
- **The title** uses the colors of Gaia, the living planet from the later books: sunlight, leaves, ocean and soil.

The colors are our own choice and don't come from the books.
