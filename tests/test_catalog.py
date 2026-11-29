from fetch_films import map_genres
from validate_catalog import validate


def film(i, **kw):
    base = {"id": f"f-{i:03d}", "title": "Фильм", "year": 2000, "minutes": 100, "genres": ["драма"],
            "countries": ["Казахстан"], "languages": ["казахский"], "description": "Сюжет.",
            "source": "https://www.wikidata.org/wiki/Q1"}
    return base | kw


def test_map_genres_keeps_only_known():
    assert map_genres(["comedy-drama", "science fiction film", "neo-noir"]) == ["драма", "комедия", "фантастика"]
    assert map_genres(["war film", "software"]) == ["военный"]


def test_valid_catalog_passes():
    assert validate([film(i) for i in range(1, 41)]) == []


def test_catches_duplicates_missing_fields_and_count():
    films = [film(1), film(1, year=None)] + [film(i, countries=["США"]) for i in range(2, 10)]
    errors = " | ".join(validate(films))
    assert "фильмов 10" in errors
    assert "повторяются id" in errors
    assert "year None" in errors
    assert "«Казахстан» 2" in errors
