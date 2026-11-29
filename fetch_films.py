"""Собирает films.json из data/titles.txt через Wikidata и data/films_kz_example.json.

Запуск: uv run fetch_films.py
"""

import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).parent
TITLES = ROOT / "data" / "titles.txt"
KZ_EXAMPLE = ROOT / "data" / "films_kz_example.json"
OUT = ROOT / "films.json"

API = "https://www.wikidata.org/w/api.php"
UA = "kinomanyak-fetch/0.1 (catalog builder)"

# Порядок важен только для стабильного вывода; ключ — регэксп по английскому label жанра.
GENRE_RULES = [
    (r"\bdrama", "драма"),
    (r"\bcomedy|\bcomedic", "комедия"),
    (r"\baction\b", "боевик"),
    (r"\bthriller", "триллер"),
    (r"\bscience fiction|\bsci-fi|\bfantasy|\bcyberpunk|\bdystopian", "фантастика"),
    (r"\bhorror", "ужасы"),
    (r"\banimat|\banime\b|\bcartoon", "мультфильм"),
    (r"\bfamily|\bchildren", "семейный"),
    (r"\bcrime|\bgangster|\bheist", "криминал"),
    (r"\badventure", "приключения"),
    (r"\bromance|\bromantic|\bmelodrama", "мелодрама"),
    (r"\bwestern|\bspaghetti western", "вестерн"),
    (r"\bhistorical|\bhistory|\bperiod\b|\bepic\b", "исторический"),
    (r"\bwar\b", "военный"),
    (r"\bmystery|\bdetective|\bwhodunit", "детектив"),
    (r"\bmusical", "мюзикл"),
]
ALLOWED_GENRES = {g for _, g in GENRE_RULES}

# Единицы длительности в Wikidata -> множитель к минутам.
UNIT_TO_MIN = {
    "http://www.wikidata.org/entity/Q7727": 1,  # minute
    "http://www.wikidata.org/entity/Q25235": 60,  # hour
    "http://www.wikidata.org/entity/Q11574": 1 / 60,  # second
}

# Описания сюжета написаны вручную (Wikidata их не содержит).
DESCRIPTIONS = {
    "Inception": "Вор Кобб крадёт секреты из снов, а теперь должен сделать обратное — внедрить идею в подсознание наследника корпорации. Чем глубже уровень сна, тем труднее отличить его от реальности.",
    "The Prestige": "Два фокусника в викторианском Лондоне превращают соперничество в одержимость. Каждый готов пожертвовать всем ради трюка, который невозможно разгадать.",
    "Shutter Island": "Пятидесятые, маршал Тедди Дэниелс приезжает на остров с больницей для душевнобольных преступников искать пропавшую пациентку. Чем дольше длится расследование, тем меньше он доверяет себе.",
    "Arrival": "Над Землёй зависают двенадцать инопланетных кораблей, и лингвиста Луизу зовут найти способ с ними говорить. Изучая чужой язык, она начинает иначе воспринимать время.",
    "Forrest Gump": "Простодушный Форрест из Алабамы случайно оказывается в центре главных событий американской истории второй половины XX века. Всё это время он любит одну девушку — Дженни.",
    "The Shawshank Redemption": "Банкира Энди приговаривают к пожизненному за убийство, которого он не совершал. За двадцать лет в тюрьме Шоушенк он находит друга и не теряет надежды.",
    "The Intouchables": "Богатый аристократ, парализованный после несчастного случая, берёт в сиделки парня из пригорода без опыта и манер. Из неловкого союза вырастает настоящая дружба.",
    "Spirited Away": "Десятилетняя Тихиро попадает в мир духов, где её родители превращаются в свиней. Чтобы спасти их, ей приходится работать в волшебной бане колдуньи Юбабы.",
    "My Neighbor Totoro": "Две сестры переезжают с отцом в деревню и встречают в лесу добрых духов, среди которых огромный пушистый Тоторо. Тёплая сказка о детстве и ожидании выздоровления мамы.",
    "Coco": "Мальчик Мигель мечтает стать музыкантом, хотя в его семье музыка под запретом. В День мёртвых он попадает в страну умерших предков и узнаёт тайну своей семьи.",
    "Up": "Старик Карл привязывает к дому тысячи воздушных шаров и улетает в Южную Америку, исполняя мечту покойной жены. Незваным попутчиком оказывается юный скаут Рассел.",
    "WALL-E": "Маленький робот-уборщик веками в одиночку разгребает мусор на опустевшей Земле. Встреча с роботом-разведчицей Евой уводит его в космос, где живут остатки человечества.",
    "Shrek": "Огр Шрек хочет вернуть покой своему болоту и соглашается спасти принцессу Фиону для лорда Фаркуада. В пути его сопровождает болтливый Осёл.",
    "The Lion King": "Львёнок Симба, наследник Короля Лев, бежит из дома после гибели отца, подстроенной коварным дядей Шрамом. Повзрослев, он должен вернуться и занять своё место.",
    "Parasite": "Бедная семья Ким по одному устраивается на работу в дом богатых Пак, выдавая себя за чужих людей. Хрупкая схема рушится, когда в доме обнаруживается чужая тайна.",
    "Knives Out": "Знаменитого автора детективов находят мёртвым после его 85-летия. Частный сыщик Бенуа Бланк подозревает каждого члена алчной семьи.",
    "The Grand Budapest Hotel": "Консьерж легендарного отеля месье Густав и юный коридорный Зеро оказываются втянуты в историю с украденной картиной и огромным наследством. Эксцентричная комедия на фоне Европы между войнами.",
    "La La Land": "Джазовый пианист и начинающая актриса влюбляются друг в друга в Лос-Анджелесе. Им приходится выбирать между мечтами и отношениями.",
    "Catch Me If You Can": "Юный Фрэнк Абигнейл выдаёт себя за пилота, врача и юриста и подделывает чеки на миллионы долларов. За ним по пятам идёт упорный агент ФБР.",
    "The Terminal": "Пока Виктор Наворски летел в Нью-Йорк, на его родине случился переворот, и его паспорт стал недействительным. Он поселяется в аэропорту и месяцами живёт в терминале.",
    "Leon: The Professional": "Нью-йоркский киллер Леон неохотно приютил двенадцатилетнюю Матильду, чью семью убил продажный полицейский. Девочка просит научить её своему ремеслу.",
    "The Matrix": "Хакер Нео узнаёт, что привычный мир — компьютерная симуляция, созданная машинами. Он присоединяется к повстанцам Морфеуса, чтобы освободить человечество.",
    "Gladiator": "Римский генерал Максимус, преданный новым императором Коммодом, теряет семью и становится рабом. На арене гладиатором он ищет путь к мести.",
    "The Good, the Bad and the Ugly": "Во время Гражданской войны в США трое бандитов охотятся за спрятанным кладом золота. Союзы между ними держатся ровно до тех пор, пока это выгодно.",
    "The Shining": "Писатель Джек с женой и сыном нанимается на зиму смотрителем пустого отеля в горах. Изоляция и тёмное прошлое отеля медленно сводят его с ума.",
    "Brother": "Вернувшийся из армии Данила приезжает в Петербург к старшему брату, который оказывается наёмным убийцей. Данила быстро осваивается в бандитском мире девяностых.",
    "Moscow Does Not Believe in Tears": "Три подруги приезжают покорять Москву в конце пятидесятых. Двадцать лет спустя одна из них — директор комбината, но личное счастье даётся ей труднее карьеры.",
    "Ivan Vasilievich: Back to the Future": "Изобретатель Шурик собирает машину времени, и царь Иван Грозный оказывается в советской квартире, а управдом Бунша с вором Жоржем — в царских палатах. Комедия по пьесе Булгакова.",
    "The Diamond Arm": "Скромный экономист Семён Горбунков в заграничном круизе по ошибке получает гипс, начинённый контрабандными бриллиантами. За ним начинают охоту незадачливые контрабандисты.",
    "Gentlemen of Fortune": "Добродушный заведующий детсадом как две капли воды похож на опасного вора Доцента. Милиция отправляет его в тюрьму под видом преступника, чтобы найти украденный шлем Александра Македонского.",
    "Amélie": "Застенчивая парижская официантка Амели решает тайком делать счастливыми людей вокруг. Устраивая чужую жизнь, она едва не упускает собственную любовь.",
    "The Chorus": "1949 год, безработный музыкант становится воспитателем в интернате для трудных подростков. Он собирает из мальчишек хор и меняет их жизнь.",
    "Nomad": "XVIII век, казахские земли под угрозой джунгарского нашествия. Юный Мансур, будущий хан Абылай, учится быть воином, чтобы объединить разрозненные роды.",
    "Tulpan": "Демобилизованный моряк Аса возвращается в казахскую степь и мечтает стать чабаном. Для этого ему нужно жениться, но единственная невеста в округе, Тюльпан, не хочет за него замуж.",
    "The Gift to Stalin": "1949 год, еврейского мальчика Сашу, потерявшего семью при депортации, спасает в казахской степи старик Касым. Вокруг них — ссыльные, ядерный полигон и подготовка подарка к юбилею Сталина.",
    "Ulzhan": "Француз Шарль едет на машине через казахскую степь к неизвестной цели. Попутчики — учительница Улжан и странник Шакуни — помогают ему найти то, что он ищет.",
}


def http_json(url, params, tries=6):
    full = url + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(full, headers={"User-Agent": UA, "Accept": "application/json"})
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as e:
            if attempt == tries - 1:
                raise
            retry_after = getattr(e, "headers", None) and e.headers.get("Retry-After")
            wait = int(retry_after) if retry_after and retry_after.isdigit() else 5 * (attempt + 1)
            print(f"  повтор через {wait} с после ошибки: {e}", file=sys.stderr)
            time.sleep(wait)


def search_candidates(title):
    data = http_json(API, {"action": "wbsearchentities", "search": title, "language": "en",
                           "type": "item", "limit": 50, "format": "json"})
    return [hit["id"] for hit in data.get("search", [])]


_entities = {}


def get_entities(qids):
    """wbgetentities с кэшем, пачками по 50 (SPARQL-сервис Wikidata бывает перегружен, Action API стабильнее)."""
    need = [q for q in dict.fromkeys(qids) if q not in _entities]
    for i in range(0, len(need), 50):
        data = http_json(API, {"action": "wbgetentities", "ids": "|".join(need[i:i + 50]),
                               "props": "labels|claims", "languages": "ru|en", "format": "json"})
        _entities.update(data.get("entities", {}))
    return {q: _entities[q] for q in qids if q in _entities}


def claim_values(entity, prop):
    """Значения свойства без устаревших (deprecated) утверждений."""
    return [c["mainsnak"]["datavalue"]["value"] for c in entity.get("claims", {}).get(prop, [])
            if c.get("rank") != "deprecated" and c["mainsnak"].get("snaktype") == "value"]


def item_ids(entity, prop):
    return [v["id"] for v in claim_values(entity, prop)]


def label(entity, lang):
    return entity.get("labels", {}).get(lang, {}).get("value")


def is_film(entity, max_depth=5):
    """P31 ведёт к фильму (Q11424) через цепочку P279; обход по уровням, каждый уровень — один запрос."""
    frontier, seen = set(item_ids(entity, "P31")), set()
    for _ in range(max_depth + 1):
        if "Q11424" in frontier:
            return True
        if not frontier:
            return False
        seen |= frontier
        ents = get_entities(list(frontier))
        frontier = {p for c in frontier for p in item_ids(ents.get(c, {}), "P279")} - seen
    return False


def film_facts(qids, year):
    """Для кандидатов-фильмов с годом ±1: ru-название, самый ранний год, длительность, страны, языки, жанры."""
    facts = {}
    for qid, e in get_entities(qids).items():
        years = [int(v["time"][1:5]) for v in claim_values(e, "P577") if v["time"][0] == "+"]
        if not years or abs(min(years) - year) > 1 or not is_film(e):
            continue
        minutes = None
        for v in claim_values(e, "P2047"):
            if v["unit"] in UNIT_TO_MIN:
                minutes = round(float(v["amount"]) * UNIT_TO_MIN[v["unit"]])
                break
        countries, langs, genres = item_ids(e, "P495"), item_ids(e, "P364"), item_ids(e, "P136")
        labels = get_entities(countries + langs + genres)
        ru = lambda ids: sorted({label(labels[i], "ru") for i in ids if i in labels and label(labels[i], "ru")})
        facts[qid] = {
            "title": label(e, "ru"),
            "year": min(years) if years else None,
            "minutes": minutes,
            "countries": ru(countries),
            "languages": sorted({re.sub(r"\s+язык$", "", x) for x in ru(langs)}),
            "genres": map_genres([label(labels[g], "en") or "" for g in genres if g in labels]),
        }
    return facts


def map_genres(en_labels):
    out = []
    for pattern, ru in GENRE_RULES:
        if any(re.search(pattern, lbl, re.I) for lbl in en_labels) and ru not in out:
            out.append(ru)
    return out


def find_film(title, year):
    qids = search_candidates(title)
    if not qids:
        return None, None
    facts = film_facts(qids, year)
    if not facts:
        return None, None
    # Сначала точный год, потом ранг в поиске.
    qid = min(facts, key=lambda q: (abs(facts[q]["year"] - year), qids.index(q)))
    return qid, facts[qid]


def main():
    lines = [ln for ln in TITLES.read_text(encoding="utf-8").splitlines() if ln.strip()]
    films, skipped = [], []
    for line in lines:
        title, year = (s.strip() for s in line.split("|"))
        print(f"→ {title} ({year})", file=sys.stderr)
        qid, f = find_film(title, int(year))
        time.sleep(0.3)  # вежливость к публичному API
        missing = [] if f else ["фильма с годом P577 ±1 в Wikidata"]
        if f:
            missing = [k for k in ("title", "year", "minutes") if not f[k]]
            missing += [k for k in ("countries", "languages", "genres") if not f[k]]
        if missing:
            skipped.append(f"{title} ({year}) {qid or ''}: нет {', '.join(missing)}")
            continue
        films.append({
            "id": f"f-{len(films) + 1:03d}",
            "title": f["title"],
            "year": f["year"],
            "minutes": f["minutes"],
            "genres": f["genres"],
            "countries": f["countries"],
            "languages": f["languages"],
            "description": DESCRIPTIONS[title],
            "source": f"https://www.wikidata.org/wiki/{qid}",
        })

    films += json.loads(KZ_EXAMPLE.read_text(encoding="utf-8"))
    OUT.write_text(json.dumps(films, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"{'id':<6} | {'title':<40} | year | min | {'countries':<35} | source")
    for f in films:
        print(f"{f['id']:<6} | {f['title'][:40]:<40} | {f['year']} | {f['minutes']:>3} | "
              f"{', '.join(f['countries'])[:35]:<35} | {f['source']}")
    print(f"\nВсего: {len(films)}, пропущено: {len(skipped)}")
    for s in skipped:
        print(f"ПРОПУЩЕН: {s}", file=sys.stderr)


if __name__ == "__main__":
    main()
