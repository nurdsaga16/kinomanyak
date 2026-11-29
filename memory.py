"""Опыт с памятью модели: год и длительность по одному названию, без каталога.

Запуск: uv run memory.py [--model gpt-6-luna]
В calls.jsonl ничего не пишет (там только вызовы pick).
"""

import argparse
import json
from pathlib import Path

import openai
from dotenv import load_dotenv
from openai import OpenAI
from pydantic import BaseModel, ValidationError

# Разные годы (1966–2019), три казахстанских: Тюльпан, Шал, Томирис.
IDS = ["f-024", "f-030", "f-027", "f-009", "f-005", "f-001", "f-034", "kz-02", "f-015", "kz-05"]
YEAR_TOLERANCE = 0
MINUTES_TOLERANCE = 5
FILMS = Path(__file__).parent / "films.json"


class Facts(BaseModel):
    year: int
    minutes: int


def ask(client, model, title):
    completion = client.chat.completions.parse(
        model=model,
        messages=[
            {"role": "system", "content": "Ответь по памяти: год выхода фильма и длительность в минутах."},
            {"role": "user", "content": f"Фильм «{title}»"},
        ],
        response_format=Facts,
        max_completion_tokens=200,
        reasoning_effort="none",
    )
    message = completion.choices[0].message
    if message.refusal:
        raise ValueError(f"отказ: {message.refusal}")
    return message.parsed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="gpt-6-luna")
    args = parser.parse_args()

    load_dotenv()
    client = OpenAI()
    by_id = {f["id"]: f for f in json.loads(FILMS.read_text(encoding="utf-8"))}

    by_year = by_minutes = mismatched = answered = 0
    print(f"{'фильм':<34} | {'каталог':<13} | {'модель':<13} | расхождение")
    for fid in IDS:
        film = by_id[fid]
        catalog = f"{film['year']}, {film['minutes']} мин"
        try:
            facts = ask(client, args.model, film["title"])
        except (openai.OpenAIError, ValidationError, ValueError) as error:
            print(f"{film['title'][:34]:<34} | {catalog:<13} | ошибка: {error}")
            continue
        answered += 1
        bad_year = abs(facts.year - film["year"]) > YEAR_TOLERANCE
        bad_minutes = abs(facts.minutes - film["minutes"]) > MINUTES_TOLERANCE
        by_year += bad_year
        by_minutes += bad_minutes
        mismatched += bad_year or bad_minutes
        note = ", ".join(n for n, bad in (("год", bad_year), ("длительность", bad_minutes)) if bad) or "—"
        model_says = f"{facts.year}, {facts.minutes} мин"
        print(f"{film['title'][:34]:<34} | {catalog:<13} | {model_says:<13} | {note}")

    print(f"\nРасхождений: {mismatched} из {answered} (по году {by_year}, по длительности {by_minutes})")
    if answered < len(IDS):
        print(f"Без ответа: {len(IDS) - answered}")


if __name__ == "__main__":
    main()
