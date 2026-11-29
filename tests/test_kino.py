import json
import re
from types import SimpleNamespace

import httpx2 as httpx  # транспорт openai 3.x, уже стоит как его зависимость
import openai
import pydantic
import pytest
from openai.types import CompletionUsage

import kino

MODEL = "gpt-6-luna"
FILMS = [
    {"id": "f-001", "title": "Начало", "year": 2010, "minutes": 148, "genres": ["фантастика"],
     "countries": ["США"], "languages": ["английский"],
     "description": "Вор крадёт секреты из снов.", "source": "https://www.wikidata.org/wiki/Q25188"},
    {"id": "f-002", "title": "Престиж", "year": 2006, "minutes": 130, "genres": ["драма"],
     "countries": ["США"], "languages": ["английский"],
     "description": "Два фокусника соперничают всю жизнь.", "source": "https://www.wikidata.org/wiki/Q190525"},
    {"id": "f-003", "title": "Тюльпан", "year": 2008, "minutes": 100, "genres": ["драма"],
     "countries": ["Казахстан"], "languages": ["казахский"],
     "description": "Моряк возвращается в степь и хочет стать чабаном.", "source": "https://www.wikidata.org/wiki/Q1"},
    {"id": "f-004", "title": "Матрица", "year": 1999, "minutes": 136, "genres": ["фантастика", "боевик"],
     "countries": ["США"], "languages": ["английский"],
     "description": "Хакер узнаёт, что мир — симуляция.", "source": "https://www.wikidata.org/wiki/Q83495"},
    {"id": "f-005", "title": "Шрек", "year": 2001, "minutes": 90, "genres": ["мультфильм", "комедия"],
     "countries": ["США"], "languages": ["английский"],
     "description": "Огр спасает принцессу ради своего болота.", "source": "https://www.wikidata.org/wiki/Q483815"},
]
REQUEST = httpx.Request("POST", "http://test/v1/chat/completions")


def answer(status="ok", picks=(), refusal=None):
    """Готовый ответ parse(): parsed с полями схемы выбора, без привязки к именам классов в kino."""
    parsed = None if refusal else SimpleNamespace(
        status=status, reason="",
        picks=[SimpleNamespace(film_id=fid, why=f"потому что {fid}") for fid in picks])
    message = SimpleNamespace(parsed=parsed, refusal=refusal, content=None)
    return SimpleNamespace(
        id="chatcmpl-test",
        choices=[SimpleNamespace(message=message, finish_reason="stop")],
        usage=CompletionUsage(prompt_tokens=100, completion_tokens=20, total_tokens=120),
    )


class StubClient:
    """client.chat.completions.parse(**kwargs) возвращает заданный ответ или бросает исключение."""

    def __init__(self, result):
        self.result = result
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(parse=self._parse))

    def _parse(self, **kwargs):
        self.calls.append(kwargs)
        if isinstance(self.result, BaseException):
            raise self.result
        if callable(self.result):  # код, который выполняется внутри parse (например, валидация ответа)
            return self.result()
        return self.result


@pytest.fixture
def log_path(tmp_path, monkeypatch):
    path = tmp_path / "calls.jsonl"
    monkeypatch.setattr(kino, "LOG", path)
    return path


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_ok_returns_ids_and_prints_from_catalog(log_path, capsys):
    outcome, ids = kino.pick(StubClient(answer(picks=["f-001", "f-003"])), MODEL, "что-то про сны", FILMS)
    assert (outcome, ids) == ("ok", ["f-001", "f-003"])
    out = capsys.readouterr().out
    for f in (FILMS[0], FILMS[2]):
        assert f["title"] in out and str(f["year"]) in out and f["description"] in out
    row = rows(log_path)[-1]
    assert row["outcome"] == "ok" and row["model"] == MODEL
    assert "что-то про сны" in json.dumps(row["request"], ensure_ascii=False)


def test_foreign_id_is_invalid_and_logged(log_path, capsys):
    outcome, ids = kino.pick(StubClient(answer(picks=["f-001", "f-999"])), MODEL, "запрос", FILMS)
    assert (outcome, ids) == ("invalid", [])
    assert FILMS[0]["title"] not in capsys.readouterr().out
    row = rows(log_path)[-1]
    assert row["outcome"] == "invalid" and row["rejected"] == ["f-999"]


def test_duplicate_id_shown_once(log_path, capsys):
    outcome, ids = kino.pick(StubClient(answer(picks=["f-002", "f-002"])), MODEL, "фокусники", FILMS)
    assert (outcome, ids) == ("ok", ["f-002"])
    assert capsys.readouterr().out.count(FILMS[1]["title"]) == 1


def test_more_than_three_trimmed(log_path, capsys):
    outcome, ids = kino.pick(StubClient(answer(picks=["f-001", "f-002", "f-004", "f-005"])), MODEL, "любое", FILMS)
    assert outcome == "ok"
    assert ids == ["f-001", "f-002", "f-004"]
    assert FILMS[4]["title"] not in capsys.readouterr().out


def test_dedupe_keeps_order_before_trim(log_path):
    picks = ["f-001", "f-002", "f-003", "f-004", "f-001"]
    assert kino.pick(StubClient(answer(picks=picks)), MODEL, "любое", FILMS) == ("ok", ["f-001", "f-002", "f-003"])


def test_no_match_gives_empty_ids(log_path):
    assert kino.pick(StubClient(answer(status="no_match")), MODEL, "мультфильм 2031 года", FILMS) == ("no_match", [])
    assert rows(log_path)[-1]["outcome"] == "no_match"


class RecipeLike(pydantic.BaseModel):
    status: str
    picks: list[str]


@pytest.mark.parametrize("result, expected", [
    (answer(refusal="Не могу помочь"), "refusal"),
    (openai.LengthFinishReasonError(completion=answer()), "length"),
    (lambda: RecipeLike.model_validate({}), "invalid"),  # ValidationError бросается внутри parse
    (openai.APIConnectionError(request=REQUEST), "no_connection"),
    (openai.APIStatusError("down", response=httpx.Response(503, request=REQUEST), body=None), "error_503"),
])
def test_errors_map_to_outcome(log_path, result, expected):
    assert kino.pick(StubClient(result), MODEL, "запрос", FILMS) == (expected, [])
    assert rows(log_path)[-1]["outcome"] == expected


def test_prompt_has_catalog_and_query_tags(log_path):
    client = StubClient(answer(picks=["f-001"]))
    query = "фильм как Интерстеллар, но не про космос"
    kino.pick(client, MODEL, query, FILMS)
    call = client.calls[-1]
    prompt = "\n".join(m["content"] for m in call["messages"])
    assert "<каталог>" in prompt and "</каталог>" in prompt
    assert "Тюльпан" in prompt  # каталог через ensure_ascii=False, не \u-escape
    found = re.search(r"<запрос>(.*?)</запрос>", prompt, re.S)
    assert found and found.group(1).strip() == query
    assert call["model"] == MODEL
