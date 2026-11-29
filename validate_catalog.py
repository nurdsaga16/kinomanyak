"""Проверяет films.json. Запуск: uv run validate_catalog.py [путь]. Код выхода 1 при ошибках."""

import json
import re
import sys
from pathlib import Path

from fetch_films import ALLOWED_GENRES

FIELDS = {"id", "title", "year", "minutes", "genres", "countries", "languages", "description", "source"}
ID_RE = re.compile(r"^(f-\d{3}|kz-\d{2})$")


def validate(films):
    errors = []
    if not isinstance(films, list):
        return ["корень films.json должен быть списком"]
    if not 40 <= len(films) <= 60:
        errors.append(f"фильмов {len(films)}, нужно 40–60")

    ids = [f.get("id") for f in films if isinstance(f, dict)]
    dupes = sorted({i for i in ids if ids.count(i) > 1}, key=str)
    if dupes:
        errors.append(f"повторяются id: {dupes}")

    for n, f in enumerate(films):
        where = f"#{n} {f.get('id') if isinstance(f, dict) else ''}"
        if not isinstance(f, dict):
            errors.append(f"{where}: не объект")
            continue
        if missing := FIELDS - f.keys():
            errors.append(f"{where}: нет полей {sorted(missing)}")
        if extra := f.keys() - FIELDS:
            errors.append(f"{where}: лишние поля {sorted(extra)}")
        if not ID_RE.match(str(f.get("id", ""))):
            errors.append(f"{where}: id не в формате f-001 / kz-01")
        if not isinstance(f.get("title"), str) or not f["title"].strip():
            errors.append(f"{where}: пустое title")
        if not isinstance(f.get("year"), int) or not 1888 <= f["year"] <= 2030:
            errors.append(f"{where}: year {f.get('year')!r}")
        if not isinstance(f.get("minutes"), int) or not 1 <= f["minutes"] <= 600:
            errors.append(f"{where}: minutes {f.get('minutes')!r}")
        for key in ("genres", "countries", "languages"):
            v = f.get(key)
            if not isinstance(v, list) or not v or not all(isinstance(x, str) and x.strip() for x in v):
                errors.append(f"{where}: {key} должен быть непустым списком строк")
        if isinstance(f.get("genres"), list) and (bad := set(f["genres"]) - ALLOWED_GENRES):
            errors.append(f"{where}: неизвестные жанры {sorted(bad)}")
        desc = f.get("description")
        if not isinstance(desc, str) or not desc.strip():
            errors.append(f"{where}: пустое description")
        elif not 1 <= len(re.findall(r"[.!?…](?=\s|$)", desc)) <= 2:
            errors.append(f"{where}: description должен быть 1–2 предложения")
        if not str(f.get("source", "")).startswith("https://"):
            errors.append(f"{where}: source не https-ссылка")

    kz = sum("Казахстан" in f.get("countries", []) for f in films if isinstance(f, dict))
    if kz < 5:
        errors.append(f"фильмов с «Казахстан» {kz}, нужно ≥5")
    return errors


KAZAKH_RE = re.compile(r"[әғқңөұүһі]", re.I)
NEGATION_RE = re.compile(r"(^|\s)(не|без|кроме)(\s|$|,)", re.I)


def validate_queries(queries, films):
    if not isinstance(queries, list):
        return ["корень queries.json должен быть списком"]
    errors = []
    known = {f.get("id") for f in films if isinstance(f, dict)}
    texts = [q.get("query", "") for q in queries if isinstance(q, dict)]
    expects = [q.get("expect") or {} for q in queries if isinstance(q, dict)]
    counts = {
        "запросов": (len(queries), 15),
        "no_match": (sum(e.get("no_match") is True for e in expects), 3),
        "must": (sum(bool(e.get("must")) for e in expects), 3),
        "казахских": (sum(bool(KAZAKH_RE.search(t)) for t in texts), 3),
        "с отрицанием": (sum(bool(NEGATION_RE.search(t)) for t in texts), 3),
    }
    for name, (got, need) in counts.items():
        if got < need:
            errors.append(f"{name} {got}, нужно ≥{need}")
    for n, q in enumerate(queries):
        if not isinstance(q, dict) or not isinstance(q.get("query"), str) or not q["query"].strip():
            errors.append(f"запрос #{n}: нет текста query")
            continue
        e = q.get("expect") or {}
        if extra := e.keys() - {"must", "forbid", "no_match"}:
            errors.append(f"запрос #{n}: лишние ключи expect {sorted(extra)}")
        if e.get("no_match") and (e.get("must") or e.get("forbid")):
            errors.append(f"запрос #{n}: no_match вместе с must/forbid")
        for key in ("must", "forbid"):
            if unknown := [i for i in e.get(key, []) if i not in known]:
                errors.append(f"запрос #{n}: в {key} нет в каталоге {unknown}")
        if set(e.get("must", [])) & set(e.get("forbid", [])):
            errors.append(f"запрос #{n}: один id и в must, и в forbid")
    print("queries.json: " + ", ".join(f"{k} {v[0]}" for k, v in counts.items()))
    return errors


def main():
    root = Path(__file__).parent
    path = Path(sys.argv[1] if len(sys.argv) > 1 else root / "films.json")
    films = json.loads(path.read_text(encoding="utf-8"))
    errors = validate(films)
    print(f"{path.name}: {len(films)} фильмов")
    queries_path = root / "queries.json"
    if queries_path.exists():
        errors += validate_queries(json.loads(queries_path.read_text(encoding="utf-8")), films)
    for e in errors:
        print("ОШИБКА:", e)
    print(f"ошибок {len(errors)}")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
