"""Прогоняет queries.json через kino.pick на настоящей модели.

Запуск: uv run check.py [--model gpt-6-luna]
"""

import argparse
import json
from collections import Counter

from dotenv import load_dotenv
from openai import OpenAI

import kino


def passed(expect, outcome, ids):
    if expect.get("no_match"):
        return outcome == "no_match"
    must, forbid = expect.get("must", []), expect.get("forbid", [])
    # Без must (только forbid) достаточно ok и отсутствия запрещённых.
    return outcome == "ok" and (not must or any(i in ids for i in must)) and not any(i in ids for i in forbid)


def log_rows():
    if not kino.LOG.exists():
        return []
    return [json.loads(line) for line in kino.LOG.read_text(encoding="utf-8").splitlines() if line.strip()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=kino.MODEL)
    args = parser.parse_args()

    load_dotenv()
    client = OpenAI()
    films = json.loads(kino.FILMS.read_text(encoding="utf-8"))
    queries = json.loads((kino.ROOT / "queries.json").read_text(encoding="utf-8"))

    before = len(log_rows())
    outcomes, failed, total = Counter(), [], 0
    for q in queries:
        print(f"\n=== {q['query']}")
        outcome, ids = kino.pick(client, args.model, q["query"], films)
        outcomes[outcome] += 1
        if "expect" in q:
            total += 1
            if not passed(q["expect"], outcome, ids):
                failed.append((q["query"], q["expect"], outcome, ids))

    caught = sum(len(row.get("rejected", [])) for row in log_rows()[before:])
    print(f"\nМодель: {args.model}")
    print(f"Исходы: {dict(outcomes)}")
    print(f"Чужих id поймано: {caught}")
    print(f"Пройдено: {total - len(failed)} из {total} запросов с ожиданием")
    for query, expect, outcome, ids in failed:
        print(f"  НЕ ПРОЙДЕН: {query} | ожидалось {expect} | получено {outcome} {ids}")


if __name__ == "__main__":
    main()
