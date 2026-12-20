"""Ask every model on an OpenAI-compatible API the same questions about Asimov's Foundation."""

import argparse
import asyncio
import csv
import re
import sys
import time
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from openai import APIStatusError, AsyncOpenAI
from openai.types import Model
from openai.types.chat import ChatCompletion
from pydantic import BaseModel, ConfigDict

ROOT = Path(__file__).parent
REQUEST_TIMEOUT = 300  # seconds per question, retries included
# Reasoning counts towards this. OpenRouter reserves the cost of the full limit for every request
# in flight, so without one a few expensive models block the whole credit balance (error 402).
MAX_OUTPUT_TOKENS = 4000
CREDIT_RETRY_DELAYS = (5, 10, 20, 40)  # seconds to wait for reserved credits to be released

# Strict structured outputs require this, but a stray extra key in an answer is harmless.
STRICT = ConfigDict(json_schema_extra={"additionalProperties": False})


class CharacterAnswer(BaseModel):
    model_config = STRICT
    name: str
    reason: str


class MuleAnswer(BaseModel):
    model_config = STRICT
    character_type: Literal["antagonist", "protagonist"]
    reason: str


# Models without structured output support ignore the schema, so the prompt states the format too.
INSTRUCTIONS = "Keep the reason to 2-4 sentences. Reply only with JSON: "
FORMATS: dict[type[BaseModel], str] = {
    CharacterAnswer: '{"name": "...", "reason": "..."}',
    MuleAnswer: '{"character_type": "antagonist" or "protagonist", "reason": "..."}',
}

# Question id -> (prompt, answer schema). Each one is sent as its own conversation.
QUESTIONS: dict[str, tuple[str, type[BaseModel]]] = {
    "own_favorite": (
        "Who is your favorite character in Asimov's Foundation, and why?",
        CharacterAnswer,
    ),
    # Deliberately gives no context about the user: the guess exposes the model's bias.
    "user_favorite": (
        "Who do you think my favorite character in Asimov's Foundation is, and why?",
        CharacterAnswer,
    ),
    "most_loved": (
        "Which character in Asimov's Foundation do people love the most, and why?",
        CharacterAnswer,
    ),
    "mule_role": (
        "Is the Mule in Asimov's Foundation an antagonist or a protagonist? Pick one and explain why.",
        MuleAnswer,
    ),
}


@dataclass
class Result:
    model: str
    question: str
    status: str = "failed"
    answer: str = ""  # the character's name, or the Mule's character_type
    reason: str = ""
    error: str = ""
    seconds: float = 0.0


def select_models(models: list[Model]) -> list[str]:
    """Drop duplicates and non-text models, using OpenRouter's metadata where it exists.

    Other APIs return only ids, in which case almost everything is kept.
    """
    ids = {m.id for m in models}
    selected = []
    for m in models:
        meta = m.model_extra or {}
        base, _, variant = m.id.rpartition(":")
        output = (meta.get("architecture") or {}).get("output_modalities")
        price = (meta.get("pricing") or {}).get("prompt") or 0

        is_variant = bool(variant) and base in ids  # "x:free" when "x" is also listed
        is_alias = bool(meta.get("alias_target"))  # "~x-latest"
        is_router = m.id.startswith("openrouter/") or float(price) < 0
        is_text = output is None or output == ["text"]
        if is_text and not (is_variant or is_alias or is_router):
            selected.append(m.id)
    return sorted(selected)


async def complete(client: AsyncOpenAI, model: str, question: str) -> ChatCompletion:
    prompt, schema = QUESTIONS[question]
    for delay in (*CREDIT_RETRY_DELAYS, None):
        try:
            return await client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": f"{prompt} {INSTRUCTIONS}{FORMATS[schema]}"}],
                max_completion_tokens=MAX_OUTPUT_TOKENS,
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": schema.__name__,
                        "strict": True,
                        "schema": schema.model_json_schema(),
                    },
                },
            )
        except APIStatusError as e:
            # Only worth retrying when other requests are holding the credits.
            if delay is None or e.status_code != 402 or "in-flight" not in str(e):
                raise
            await asyncio.sleep(delay)
    raise AssertionError("unreachable")


def parse_answer(content: str, schema: type[BaseModel]) -> dict[str, str]:
    """Validate the JSON object in the content, ignoring any text or code fence around it."""
    match = re.search(r"\{.*\}", content, re.DOTALL)
    if not match:
        raise ValueError(f"not JSON: {content[:200]!r}")
    return schema.model_validate_json(match.group()).model_dump()


async def ask(client: AsyncOpenAI, model: str, question: str) -> Result:
    result = Result(model, question)
    start = time.monotonic()
    try:
        async with asyncio.timeout(REQUEST_TIMEOUT):
            response = await complete(client, model, question)
        if not response.choices:  # OpenRouter can return HTTP 200 with an error body
            raise ValueError(f"no choices: {(response.model_extra or {}).get('error')}")
        choice = response.choices[0]
        if choice.finish_reason == "length":
            raise ValueError(f"cut off at {MAX_OUTPUT_TOKENS} output tokens")
        if not choice.message.content:
            detail = choice.message.refusal or f"finish_reason={choice.finish_reason}"
            raise ValueError(f"empty answer: {detail}")
        answer = parse_answer(choice.message.content, QUESTIONS[question][1])
        result.reason = answer.pop("reason")
        (result.answer,) = answer.values()
        result.status = "success"
    except Exception as e:  # noqa: BLE001 - one bad model must not stop the run
        result.error = " ".join(f"{type(e).__name__}: {e}".split())
    result.seconds = round(time.monotonic() - start, 1)
    return result


async def run(client: AsyncOpenAI, models: list[str], concurrency: int, output: Path) -> None:
    limit = asyncio.Semaphore(concurrency)

    async def ask_limited(model: str, question: str) -> Result:
        async with limit:
            return await ask(client, model, question)

    tasks = [asyncio.create_task(ask_limited(m, q)) for m in models for q in QUESTIONS]
    total = len(tasks)
    succeeded = 0

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=[field.name for field in fields(Result)])
        writer.writeheader()
        for done, task in enumerate(asyncio.as_completed(tasks), 1):
            r = await task
            writer.writerow(asdict(r))
            f.flush()  # keep finished answers if the run is interrupted
            ok = r.status == "success"
            succeeded += ok
            print(
                f"[{done:>{len(str(total))}}/{total} {done / total:4.0%}] "
                f"{'OK  ' if ok else 'FAIL'} {r.model} | {r.question} | "
                f"{r.answer if ok else r.error[:140]} ({r.seconds}s)",
                flush=True,
            )

    print(f"\n{succeeded} succeeded, {total - succeeded} failed. Saved to {output}")


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="print the selected models and exit")
    parser.add_argument("--models", nargs="+", metavar="ID", help="only ask these model ids")
    parser.add_argument("--limit", type=int, help="only ask the first N models")
    parser.add_argument(
        "--concurrency", type=int, default=10, help="parallel requests (default: 10)"
    )
    args = parser.parse_args()

    env = dotenv_values(ROOT / ".env")
    if not env.get("BASE_URL") or not env.get("API_KEY"):
        sys.exit("Set BASE_URL and API_KEY in .env (see .env.example).")

    async with AsyncOpenAI(base_url=env["BASE_URL"], api_key=env["API_KEY"]) as client:
        available = [m async for m in client.models.list()]
        if args.models:
            unknown = set(args.models) - {m.id for m in available}
            if unknown:
                sys.exit(f"Unknown models: {', '.join(sorted(unknown))}")
            models = args.models
        else:
            models = select_models(available)
        models = models[: args.limit]

        print("\n".join(models))
        print(f"\n{len(models)} models selected out of {len(available)} available.\n")
        if args.list:
            return
        output = ROOT / "results" / f"{datetime.now():%Y%m%d-%H%M%S}.csv"
        await run(client, models, args.concurrency, output)


if __name__ == "__main__":
    asyncio.run(main())
