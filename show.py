"""Сводка по calls.jsonl: исходы по моделям, токены, цена.

Запуск: uv run show.py [путь к calls.jsonl]
"""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from kino import LOG, PRICE


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else LOG
    if not path.exists():
        sys.exit(f"Нет журнала {path}")
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

    outcomes = defaultdict(Counter)
    tokens_in = tokens_out = 0
    usd = 0.0
    for row in rows:
        outcomes[row["model"]][row["outcome"]] += 1
        usage = row.get("usage") or {}
        price_in, price_out = PRICE.get(row["model"], (0, 0))
        tokens_in += usage.get("prompt_tokens", 0)
        tokens_out += usage.get("completion_tokens", 0)
        usd += (usage.get("prompt_tokens", 0) * price_in
                + usage.get("completion_tokens", 0) * price_out) / 1_000_000

    print(f"Вызовов: {len(rows)}")
    for model, counter in outcomes.items():
        print(f"{model}: {dict(counter)}")
    print(f"Токены: prompt {tokens_in}, completion {tokens_out}")
    print(f"Цена всего: ${usd:.6f}")
    print(f"Цена одного запроса: ${usd / len(rows) if rows else 0:.6f}")


if __name__ == "__main__":
    main()
