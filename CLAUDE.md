# Киноманьяк

- Python 3.12, uv. Запуск: uv run kino.py "запрос". Тесты: uv run pytest -q
- Модель: gpt-6-luna через OpenAI SDK, client.chat.completions.parse, ключ в .env
- Каркас ошибок и журнала: как в chef.py (лежит в docs/chef.py)
- pick(client, model, query, films) -> (outcome, ids) — контракт в SPEC.md, не менять
- Тесты только с заглушкой клиента, без сети. Журнал в тестах через monkeypatch в tmp_path
- Не коммитить .env. Не читать films.json внутри pick.
