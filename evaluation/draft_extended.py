"""Soạn bộ câu hỏi mở rộng `extended.json`: 200 câu quan hệ lấy ngẫu nhiên và 100 câu khó viết tay.

    uv run python evaluation/draft_extended.py

Chỉ đọc bảng tin và code tạo nhãn, không gọi code tìm kiếm. Cùng dữ liệu và hạt giống thì ra cùng
bộ câu hỏi. Quy tắc nằm trong `extended.md`.
"""

import json
import random
import re
from collections import Counter
from pathlib import Path

import psycopg

from geoestate.config import get_settings
from geoestate.domain.boundaries import distance_km
from geoestate.domain.text import fold, normalize
from geoestate.evaluation.labels import Corpus, grade
from geoestate.evaluation.questions import Question

SEED = 20261226
_REFERENCE = json.loads(Path("data/reference/hcmc_wards.json").read_text(encoding="utf-8"))
_WARDS = _REFERENCE["wards"]
_AREAS = [area["name"] for area in _REFERENCE["former_districts"]]
WARD_NAMES = {
    name.split(" ", 1)[-1]
    for ward in _WARDS
    for name in (ward["name"], *(old["ward"] for old in ward["former_wards"]))
}
MIN_ANSWERS = 3
APARTMENT, HOUSE, STREET_HOUSE = ["apartment"], ["house"], ["street_house"]
VILLA, SHOPHOUSE = ["villa"], ["shophouse"]
TOWNHOUSE = ["house", "street_house"]
ANY_HOUSE = ["house", "street_house", "villa", "shophouse"]

TYPE_WORDS = {
    "apartment": [("căn hộ", APARTMENT), ("chung cư", APARTMENT), ("căn chung cư", APARTMENT)],
    "house": [("nhà riêng", HOUSE), ("nhà", ANY_HOUSE), ("nhà", ANY_HOUSE)],
    "street_house": [("nhà mặt tiền", STREET_HOUSE), ("nhà mặt phố", STREET_HOUSE)],
    "villa": [("biệt thự", VILLA)],
    "shophouse": [("shophouse", SHOPHOUSE)],
}

NEAR = [
    "{t} gần {p}",
    "tìm {t} quanh {p}",
    "có {t} nào gần {p} không",
    "mình làm việc ở {p}, cần mua {t} gần đó",
    "{t} đi bộ được tới {p}",
    "{t} khu vực {p}",
    "muốn ở gần {p}, đang tìm {t}",
    "{t} sát {p}",
    "cho mình xem {t} xung quanh {p}",
    "{t} lân cận {p}",
    "gần {p} có {t} nào đang bán",
    "{t} tiện đi lại tới {p}",
    "{t} cạnh {p}",
    "{t} ngay {p}",
    "cần {t} không quá xa {p}",
]
TWO_PLACES = [
    "{t} gần {p} và {q}",
    "{t} gần cả {p} lẫn {q}",
    "{t} vừa gần {p} vừa gần {q}",
    "vợ làm ở {p}, chồng làm ở {q}, tìm {t} tiện cho cả hai",
    "{t} nằm giữa {p} và {q}",
    "{t} gần {p}, gần luôn {q}",
    "{t} đi {p} hay {q} đều gần",
    "tìm {t} quanh {p} với {q}",
]
DISTANCE = [
    "{t} cách {p} dưới {d}",
    "{t} trong bán kính {d} quanh {p}",
    "{t} cách {p} không quá {d}",
    "{t} cách {p} tối đa {d}",
    "{t} trong vòng {d} từ {p}",
    "{t} gần {p}, xa nhất {d} thôi",
    "từ {p} đổ lại {d} có {t} nào không",
    "{t} cách {p} khoảng {d} trở lại",
]
IN_PROJECT = [
    "{t} {p}",
    "{t} dự án {p}",
    "{t} trong khu {p}",
    "có {t} nào ở {p} đang bán không",
    "mua {t} tại {p}",
    "{p} còn {t} nào không",
    "cần tìm {t} thuộc {p}",
    "mình thích {p}, tìm giúp {t} trong đó",
]
NEAR_PROJECT = [
    "{t} gần {p}",
    "{t} gần dự án {p}",
    "{t} quanh khu {p}",
    "{t} đối diện {p}",
    "mình đang ở {p}, muốn mua thêm {t} gần đây",
    "{t} lân cận dự án {p}",
    "{t} sát bên {p}",
]
SAME_WARD = [
    "{t} cùng phường với {p}",
    "{t} cùng phường với dự án {p}",
    "{t} chung phường với {p}",
    "{t} trong phường có dự án {p}",
    "phường của {p} còn {t} nào không",
]
STREET = [
    "{t} đường {p}",
    "{t} trên đường {p}",
    "{t} ở đường {p}",
    "có {t} nào nằm trên đường {p} không",
    "{t} hẻm {p}",
    "đường {p} có {t} nào bán không",
    "{t} dọc đường {p}",
    "tìm {t}, thích đường {p}",
]

# Chỉ giữ tên mà người mua có thể nói ra: có loại địa điểm đi kèm, không phải tên ghi chú của OSM.
PLACE_NAMES = {
    "school": r"Trường (Tiểu học|Trung học cơ sở|Trung học phổ thông) ",
    "university": r"(Trường )?(Đại học|Học viện|Cao đẳng) ",
    "hospital": r"Bệnh viện ",
    "market": r"Chợ ",
    "park": r"Công viên ",
    "supermarket": r"(Siêu thị|Co\.?op\s?mart|Coopmart|LOTTE|Aeon|MM Mega|emart)",
    "mall": r"(Vincom|AEON|Aeon|Gigamall|Crescent|Saigon|LOTTE|Parkson|Station|Cantavil|Pico|Parc)",
    "metro": r"",
}
CATEGORY_SHARE = {"metro": 11, "mall": 8, "market": 9, "hospital": 8, "university": 8,
                  "school": 7, "park": 6, "supermarket": 3}  # fmt: skip


# Tên không chỉ rõ một nơi: nhiều chi nhánh, hoặc có vài trung tâm cùng được gọi như vậy.
AMBIGUOUS = {"vincom mega mall", "lotte mart", "co opmart", "coopmart"}


def is_nameable(category: str, name: str) -> bool:
    return (
        normalize(name) not in AMBIGUOUS
        and not name.isupper()
        and re.match(PLACE_NAMES[category], name, re.IGNORECASE) is not None
        and 1 <= len(name.split()) <= 9
        and not re.search(r"[(),&/]| [-–] |phường|cổng|điện máy|cơ sở \d", name, re.IGNORECASE)
    )


class Drafter:
    def __init__(self, corpus: Corpus):
        self.corpus = corpus
        self.random = random.Random(SEED)
        self.questions: list[dict] = []
        self.rejected = Counter()
        self.wordings: dict[str, list[str]] = {}
        # Mỗi đích chỉ hỏi một lần trong một loại; trừ ga (chỉ có 15), tên đã có ở bộ cũ thì bỏ.
        self.asked: set[tuple[str, str]] = set()
        old = json.loads(Path("evaluation/queries.json").read_text(encoding="utf-8"))
        self.known = {
            name
            for question in old
            for target in question.get("targets", ())
            for value in target.values()
            for name in (value if isinstance(value, list) else [value])
            if isinstance(name, str) and not name.startswith("metro:")
        }
        self.places = {
            category: sorted(n for c, n in corpus.amenities if c == category and is_nameable(c, n))
            for category in PLACE_NAMES
        }

    def points(self, category: str, name: str) -> list[str]:
        """Địa điểm cùng tên, gồm các cơ sở khác nhau của cùng một nơi."""
        core = normalize(re.sub(r"^Trường (?=Đại học|Cao đẳng)", "", name, flags=re.IGNORECASE))
        found = []
        for other_category, other in self.corpus.amenities:
            if other_category != category:
                continue
            key = normalize(re.sub(r"^Trường (?=Đại học|Cao đẳng)", "", other, flags=re.I))
            if key == core or key.startswith(f"{core} co so"):
                found.append(f"{category}:{other}")
        return sorted(found)

    def say_place(self, category: str, name: str) -> str:
        if category == "metro":
            bare = re.sub(r"^Ga ", "", name)
            return self.random.choice(["ga {}", "metro {}", "ga metro {}"]).format(bare)
        if category == "school" and self.random.random() < 0.6:
            name = name.replace("Trung học phổ thông", "THPT").replace("Trung học cơ sở", "THCS")
        if self.random.random() < 0.4:
            name = re.sub(r"^Trường (?=Đại học|Cao đẳng)", "", name)
        return name[0].lower() + name[1:] if re.match(r"Trường|Chợ|Bệnh|Công|Đại", name) else name

    def wording(self, group: str, options: list[str]) -> tuple[str, str]:
        """Xoay vòng ngẫu nhiên, để mọi cách nói được dùng số lần gần bằng nhau."""
        if not self.wordings.get(group):
            self.wordings[group] = self.random.sample(options, len(options))
        chosen = self.wordings[group].pop()
        return chosen, f"{group}:{options.index(chosen)}"

    def add(self, group: str, options: list[str], targets: list[dict], **names) -> bool:
        """Thêm một câu với điều kiện phụ lấy từ một tin đúng, để câu hỏi chắc chắn có đáp án."""
        key = (group, json.dumps([t.get("near", t) for t in targets], ensure_ascii=False))
        values = [v for target in targets for v in target.values()]
        names_used = {n for v in values for n in (v if isinstance(v, list) else [v])}
        if key in self.asked or names_used & self.known:
            return False
        base = Question("", group, "extended", "", {}, targets=tuple(targets))
        grades = grade(base, self.corpus)
        good = sorted(i for i, g in grades.items() if g >= 2)
        if len(good) < MIN_ANSWERS:
            self.rejected[group] += 1
            return False
        for _ in range(20):
            row = self.corpus.listings[self.random.choice(good)]
            words, types = self.random.choice(TYPE_WORDS[row["property_type"]])
            required: dict = {"property_type": types}
            extras = []
            if self.random.random() < 0.45 and row["price"]:
                limit = max(1, round(row["price"] * self.random.uniform(1.1, 1.6)))
                if limit > 20:
                    limit = 5 * round(limit / 5)
                required["price"] = [None, limit]
                extras.append(
                    self.random.choice(
                        ["dưới {} tỷ", "tối đa {} tỷ", "không quá {} tỷ", "{} tỷ trở xuống"]
                    ).format(limit)
                )
            if self.random.random() < 0.3 and row["bedrooms"] and row["bedrooms"] <= 5:
                required["bedrooms"] = [row["bedrooms"]] * 2
                words += self.random.choice([" {} phòng ngủ", " {}PN", " {} pn"]).format(
                    row["bedrooms"]
                )
            draft = Question("", group, "extended", "", required, targets=tuple(targets))
            if len(grade(draft, self.corpus)) >= MIN_ANSWERS:
                break
        else:
            self.rejected[group] += 1
            return False
        self.asked.add(key)
        pattern, wording = self.wording(group, options)
        if types == STREET_HOUSE:  # Nhà mặt tiền thì không nằm trong hẻm.
            pattern = pattern.replace("hẻm", "đường")
        query = ", ".join([pattern.format(t=words, **names), *extras])
        style = self.random.random()
        if style < 0.15:
            query = fold(query)
        elif style < 0.35:
            query = query.lower()
        self.questions.append(
            {
                "group": group,
                "query": query,
                "required": required,
                "targets": targets,
                "wording": wording,
            }  # fmt: skip
        )
        return True

    def fill(self, group: str, count: int, attempt) -> None:
        start = len(self.questions)
        while len(self.questions) - start < count:
            attempt(group)

    def near(self, group: str, category: str) -> None:
        name = self.random.choice(self.places[category])
        target = {"near": self.points(category, name)}
        self.add(group, NEAR, [target], p=self.say_place(category, name))

    def two(self, group: str) -> None:
        first, second = self.random.sample(
            [c for c in CATEGORY_SHARE if c not in ("school", "supermarket")], 2
        )
        a, b = (self.random.choice(self.places[c]) for c in (first, second))
        here, there = self.corpus.amenities[first, a], self.corpus.amenities[second, b]
        if min(distance_km(x, y) for x in here for y in there) > 4:
            return
        targets = [{"near": self.points(first, a)}, {"near": self.points(second, b)}]
        self.add(
            group, TWO_PLACES, targets, p=self.say_place(first, a), q=self.say_place(second, b)
        )

    def distance(self, group: str) -> None:
        category = self.random.choice(["metro", "mall", "market", "hospital", "university", "park"])
        name = self.random.choice(self.places[category])
        km, words = self.random.choice(
            [(0.5, "500m"), (1, "1km"), (1, "1 cây số"), (1.5, "1,5 km"), (2, "2 km"), (3, "3km")]
        )
        target = {"near": self.points(category, name), "max_km": km}
        self.add(group, DISTANCE, [target], p=self.say_place(category, name), d=words)

    def project(self, group: str, options: list[str], key: str) -> None:
        sizes = Counter(row["project"] for row in self.corpus.listings.values() if row["project"])
        name = self.random.choice(sorted(p for p, n in sizes.items() if n >= MIN_ANSWERS))
        # Phân khu "X - <dự án>": người mua gọi tên phân khu.
        spoken = re.sub(r"^(Khu đô thị( mới)?|Căn hộ) ", "", name.split(" - ")[0])
        if spoken in WARD_NAMES:  # "An Phú - An Khánh": nói "An Phú" là nói về phường.
            return
        if key != "project" and not any(
            r["latitude"] is not None for r in self.corpus.in_project(name)
        ):
            return
        self.add(group, options, [{key: name}], p=spoken)

    def street(self, group: str) -> None:
        sizes = Counter(row["street"] for row in self.corpus.listings.values() if row["street"])
        name = self.random.choice(sorted(s for s, n in sizes.items() if n >= MIN_ANSWERS))
        self.add(group, STREET, [{"street": name}], p=name)

    def draft(self) -> None:
        for category, count in CATEGORY_SHARE.items():
            self.fill("near_place", count, lambda g, c=category: self.near(g, c))
        self.fill("two_places", 25, self.two)
        self.fill("distance", 25, self.distance)
        self.fill("in_project", 25, lambda g: self.project(g, IN_PROJECT, "project"))
        self.fill("near_project", 25, lambda g: self.project(g, NEAR_PROJECT, "near_project"))
        self.fill("same_ward", 15, lambda g: self.project(g, SAME_WARD, "same_ward_as"))
        self.fill("street", 25, self.street)


def place(*names: str) -> list[str]:
    """Phường/xã mới và quận/huyện cũ mang tên này; "Quận 7" chỉ là chính nó."""
    found = set()
    for name in names:
        found |= {w["name"] for w in _WARDS} & {f"{kind} {name}" for kind in ("Phường", "Xã")}
        found |= {
            area
            for area in _AREAS
            if name in (area, re.sub(r"^(Quận|Huyện|Thành phố|Thị xã) ", "", area))
        }
    if not found:
        raise ValueError(f"Không có nơi nào tên {names}")
    return sorted(found)


def old_ward(name: str) -> list[str]:
    """Các phường mới hình thành từ phường/xã cũ này."""
    found = {w["name"] for w in _WARDS for o in w["former_wards"]
             if re.sub(r"^\S+( trấn)? ", "", o["ward"]) == name}  # fmt: skip
    if not found:
        raise ValueError(f"Không có phường cũ {name}")
    return sorted(found)


def ask(query, types=None, *, price=None, about=None, area=None, bed=None, bath=None, at=None,
        near=(), features=(), legal=None, furnished=False, no_types=None, no_near=(), no_at=None,
        no_projects=None) -> dict:  # fmt: skip
    """Một câu viết tay cùng điều kiện mà người đọc bình thường hiểu từ nó."""
    km = {"school": 2, "university": 3, "hospital": 3, "market": 1.5, "park": 1.5, "mall": 3,
          "supermarket": 1.5, "metro": 1.5, "bus_stop": 0.5}  # fmt: skip
    if about:
        price = [round(about * 0.7, 3), round(about * 1.3, 3)]
    required = {"property_type": types, "price": price, "area": area, "places": at,
                "bedrooms": [bed, bed] if isinstance(bed, int) else bed, "bathrooms": bath}  # fmt: skip  # noqa: E501
    preferred = {"near": {c: km[c] for c in near}, "features": list(features),
                 "price_target": about, "legal_status": legal,
                 "furnishing": ["full", "premium"] if furnished else None}  # fmt: skip
    excluded = {"property_type": no_types, "near": {c: km[c] for c in no_near}, "places": no_at,
                "projects": no_projects}  # fmt: skip
    parts = {"required": required, "preferred": preferred, "excluded": excluded}
    kept = {name: {k: v for k, v in part.items() if v} for name, part in parts.items()}
    return {"query": query, **{k: v for k, v in kept.items() if v or k == "required"}}


A, H, S, V, F, N = APARTMENT, HOUSE, STREET_HOUSE, VILLA, SHOPHOUSE, ANY_HOUSE
HANDWRITTEN = {
    "hard_number": [
        ask("căn hộ 2pn tầm 4 tỏi", A, about=4, bed=2),
        ask("nhà riêng 5 tỷ rưỡi đổ lại", H, price=[None, 5.5]),
        ask("chung cư 3 tỷ 2 trở xuống, 2 ngủ", A, price=[None, 3.2], bed=2),
        ask("can ho 3pn duoi 6ty5", A, price=[None, 6.5], bed=3),
        ask("nhà riêng từ 4 tỷ tới 4 tỷ 8", H, price=[4, 4.8]),
        ask("căn hộ ngân sách 3500 triệu", A, price=[None, 3.5]),
        ask("mình có 6 tỷ, muốn mua nhà riêng 3 phòng ngủ", H, price=[None, 6], bed=3),
        ask("vợ chồng mình có 2 tỷ rưỡi, tìm căn chung cư", A, price=[None, 2.5]),
        ask("chung cư hai phòng ngủ hai toilet dưới bốn tỷ", A,
            price=[None, 4], bed=2, bath=[2, None]),
        ask("nhà riêng hơn 100 mét vuông, không quá mười tỷ", H,
            price=[None, 10], area=[100, None]),
        ask("căn hộ 70-80m, 2pn", A, area=[70, 80], bed=2),
        ask("biệt thự 200m2 trở lên dưới 30 tỷ", V, price=[None, 30], area=[200, None]),
        ask("nhà riêng loanh quanh 7 tỷ", H, about=7),
        ask("chung cư cỡ 3 tỷ", A, about=3),
        ask("căn hộ chừng 5 tỷ, 2 phòng ngủ", A, about=5, bed=2),
        ask("nhà mặt tiền hai chục tới ba chục tỷ", S, price=[20, 30]),
        ask("căn hộ một phòng ngủ dưới 2 tỷ rưỡi", A, price=[None, 2.5], bed=1),
        ask("nhà riêng 3pn trở lên, max 8 tỷ", H, price=[None, 8], bed=[3, None]),
        ask("căn hộ tối thiểu 3 phòng ngủ, 100m2 trở lên", A, area=[100, None], bed=[3, None]),
        ask("nhà riêng giá trên 5 tỷ nhưng dưới 7 tỷ", H, price=[5, 7]),
        ask("chung cư 2 đến 3 phòng ngủ dưới 5 tỷ", A, price=[None, 5], bed=[2, 3]),
        ask("nhà riêng <8 tỷ, >60m2", H, price=[None, 8], area=[60, None]),
        ask("căn hộ 2,8 - 3,5 tỷ", A, price=[2.8, 3.5]),
        ask("căn hộ 2PN+1 dưới 5 tỷ", A, price=[None, 5], bed=2),
        ask("nhà riêng có 4 đến 5 phòng ngủ, giá 10 tỷ trở lại", H, price=[None, 10], bed=[4, 5]),
        ask("căn hộ dưới 50 mét vuông", A, area=[None, 50]),
        ask("nhà riêng 3 phòng ngủ trở xuống, dưới 5 tỷ", H, price=[None, 5], bed=[None, 3]),
        ask("shophouse dưới 15 tỷ, trên 80 mét", F, price=[None, 15], area=[80, None]),
        ask("nhà riêng tầm giá 6-7 tỷ", H, price=[6, 7]),
        ask("chung cư 90 mét đổ lên, 3 phòng ngủ", A, area=[90, None], bed=3),
    ],
    "hard_place": [
        ask("chung cư Q.7 dưới 5 tỷ", A, price=[None, 5], at=place("Quận 7")),
        ask("nhà riêng q Bình Tân", H, at=["Quận Bình Tân"]),
        ask("nhà P. Thạnh Mỹ Tây", N, at=place("Thạnh Mỹ Tây")),
        ask("căn hộ quận Bảy", A, at=place("Quận 7")),
        ask("nha rieng go vap duoi 8 ty", H, price=[None, 8], at=place("Gò Vấp")),
        ask("nhà riêng ở Quận 3 hoặc Quận 10", H, at=place("Quận 3", "Quận 10")),
        ask("căn hộ Bình Thạnh, Phú Nhuận hay Gò Vấp đều được, dưới 6 tỷ", A,
            price=[None, 6], at=place("Bình Thạnh", "Phú Nhuận", "Gò Vấp")),
        ask("mình đang thuê ở Dĩ An, tìm mua căn hộ quanh khu này dưới 2 tỷ", A,
            price=[None, 2], at=place("Dĩ An")),
        ask("chung cư tp Thuận An dưới 2 tỷ rưỡi", A,
            price=[None, 2.5], at=["Thành phố Thuận An"]),
        ask("nhà riêng huyện Nhà Bè", H, at=["Huyện Nhà Bè"]),
        ask("nhà riêng bên quận 8 dưới 6 tỷ", H, price=[None, 6], at=place("Quận 8")),
        ask("nhà riêng Vũng Tàu dưới 8 tỷ", H, price=[None, 8], at=place("Vũng Tàu")),
        ask("nhà riêng Q12 3pn", H, bed=3, at=place("Quận 12")),
        ask("nhà TP Thủ Dầu Một", N, at=["Thành phố Thủ Dầu Một"]),
        ask("căn hộ khu Đông Hòa dưới 3 tỷ", A, price=[None, 3], at=place("Đông Hòa")),
        ask("nhà riêng Hiệp Bình Chánh", H, at=old_ward("Hiệp Bình Chánh")),
        ask("nhà ở Phước Kiển dưới 10 tỷ", N, price=[None, 10], at=old_ward("Phước Kiển")),
        ask("nhà riêng Tân Sơn Nhì", H, at=place("Tân Sơn Nhì")),
        ask("chung cư quận 4, quận 5", A, at=place("Quận 4", "Quận 5")),
        ask("nhà riêng quận nhất", H, at=place("Quận 1")),
        ask("nhà phường Cát Lái quận 2", N, at=place("Cát Lái")),
        ask("nhà riêng Hóc Môn dưới 5 tỷ", H, price=[None, 5], at=place("Hóc Môn")),
        ask("nhà Bình Trị Đông dưới 7 tỷ", N, price=[None, 7], at=place("Bình Trị Đông")),
        ask("chung cư Tân Phú 2pn", A, bed=2, at=place("Tân Phú")),
        ask("nhà riêng Bình Chánh dưới 5 tỷ", H, price=[None, 5], at=place("Bình Chánh")),
    ],
    "hard_negation": [
        ask("căn hộ quận 7 không cần gần trường học", A, at=place("Quận 7")),
        ask("nhà riêng dưới 8 tỷ, chê gần chợ", H, price=[None, 8], no_near=["market"]),
        ask("căn hộ dưới 4 tỷ, miễn không phải quận 9", A,
            price=[None, 4], no_at=place("Quận 9")),
        ask("nhà riêng quận 12 dưới 9 tỷ, xa trạm xe buýt ra", H,
            price=[None, 9], at=place("Quận 12"), no_near=["bus_stop"]),
        ask("nhà Quận 12 ngoại trừ biệt thự", N, at=place("Quận 12"), no_types=V),
        ask("không thích chung cư, chỉ mua nhà dưới 6 tỷ", N, price=[None, 6], no_types=A),
        ask("căn hộ Bình Thạnh gần công viên nhưng đừng gần chợ", A,
            at=place("Bình Thạnh"), near=["park"], no_near=["market"]),
        ask("nhà riêng quận 7, không gần chợ cũng không gần trạm xe buýt", H,
            at=place("Quận 7"), no_near=["market", "bus_stop"]),
        ask("căn hộ dưới 3 tỷ, có hồ bơi hay không cũng được", A, price=[None, 3]),
        ask("nhà riêng dưới 7 tỷ, ở đâu cũng được trừ quận 12", H,
            price=[None, 7], no_at=place("Quận 12")),
        ask("căn hộ dưới 5 tỷ không nằm trong Vinhomes Grand Park", A,
            price=[None, 5], no_projects=["Vinhomes Grand Park"]),
        ask("nhà Tân Bình dưới 12 tỷ, loại nhà mặt phố ra", N,
            price=[None, 12], at=place("Tân Bình"), no_types=S),
        ask("tìm nhà quận 2, biệt thự thì thôi", N, at=place("Quận 2"), no_types=V),
        ask("căn hộ cách xa chợ, quận 7", A, at=place("Quận 7"), no_near=["market"]),
        ask("căn hộ quận 2 dưới 8 tỷ, không gần metro", A,
            price=[None, 8], at=place("Quận 2"), no_near=["metro"]),
        ask("nhà riêng Bình Tân, né chợ ra giùm", H, at=place("Bình Tân"), no_near=["market"]),
        ask("căn hộ dưới 3 tỷ, không phải Dĩ An hay Thuận An", A,
            price=[None, 3], no_at=place("Dĩ An", "Thuận An")),
        ask("nhà ở quận 10 dưới 10 tỷ, không phải nhà mặt tiền", N,
            price=[None, 10], at=place("Quận 10"), no_types=S),
        ask("chung cư quận 8 chứ không phải quận 7", A,
            at=place("Quận 8"), no_at=place("Quận 7")),
        ask("nhà quận 9 dưới 8 tỷ, khỏi giới thiệu shophouse", N,
            price=[None, 8], at=place("Quận 9"), no_types=F),
    ],
    "hard_combo": [
        ask("nhà mình 4 người, cần căn hộ 3 phòng ngủ quận 7 dưới 7 tỷ, gần trường cho con đi học",
            A, price=[None, 7], bed=3, at=place("Quận 7"), near=["school"]),
        ask("mua chung cư cho ba mẹ lớn tuổi, gần bệnh viện, có thang máy, dưới 4 tỷ", A,
            price=[None, 4], near=["hospital"], features=["elevator"]),
        ask("căn hộ có hồ bơi và phòng gym ở Bình Thạnh dưới 6 tỷ", A,
            price=[None, 6], at=place("Bình Thạnh"), features=["pool", "gym"]),
        ask("nhà riêng có gara ở quận 12 dưới 9 tỷ", H,
            price=[None, 9], at=place("Quận 12"), features=["garage"]),
        ask("căn hộ view sông quận 2, 2pn", A,
            bed=2, at=place("Quận 2"), features=["river_view"]),
        ask("căn hộ full nội thất quận 4 dưới 5 tỷ", A,
            price=[None, 5], at=place("Quận 4"), furnished=True),
        ask("nhà riêng đã có sổ hồng ở Tân Phú dưới 8 tỷ", H,
            price=[None, 8], at=place("Tân Phú"), legal=["deed"]),
        ask("biệt thự có sân vườn Quận 9", V, at=place("Quận 9"), features=["garden"]),
        ask("nhà có sân thượng, 4 phòng ngủ, Gò Vấp dưới 12 tỷ", N,
            price=[None, 12], bed=4, at=place("Gò Vấp"), features=["terrace"]),
        ask("căn hộ gần siêu thị với công viên, Tân Phú, dưới 4 tỷ", A,
            price=[None, 4], at=place("Tân Phú"), near=["supermarket", "park"]),
        ask("chung cư an ninh, có chỗ cho trẻ em chơi, quận 7", A,
            at=place("Quận 7"), features=["security", "playground"]),
        ask("nhà riêng Quận 10 gần đại học dưới 15 tỷ", H,
            price=[None, 15], at=place("Quận 10"), near=["university"]),
        ask("căn hộ có ban công, view thành phố, quận 2, 2 phòng ngủ", A,
            bed=2, at=place("Quận 2"), features=["balcony", "city_view"]),
        ask("shophouse quận 2 hoặc quận 9 trên 100m2", F,
            area=[100, None], at=place("Quận 2", "Quận 9")),
        ask("căn hộ khoảng 4 tỷ quận 7 gần trung tâm thương mại, 2pn", A,
            about=4, bed=2, at=place("Quận 7"), near=["mall"]),
        ask("nhà phố Bình Tân khoảng 8 tỷ gần chợ", TOWNHOUSE,
            about=8, at=place("Bình Tân"), near=["market"]),
        ask("cần mua gấp căn hộ dưới 2 tỷ ở Dĩ An gần trường đại học", A,
            price=[None, 2], at=place("Dĩ An"), near=["university"]),
        ask("nhà riêng quận 7 có gara, 4pn trở lên", H,
            bed=[4, None], at=place("Quận 7"), features=["garage"]),
        ask("căn hộ quận 9 2pn 2wc dưới 3 tỷ rưỡi có hồ bơi", A,
            price=[None, 3.5], bed=2, bath=[2, None], at=place("Quận 9"), features=["pool"]),
        ask("chung cư Phú Nhuận gần công viên, 2 phòng ngủ, tối đa 7 tỷ", A,
            price=[None, 7], bed=2, at=place("Phú Nhuận"), near=["park"]),
        ask("nhà mặt phố quận 3 trên 20 tỷ, diện tích từ 60m2", S,
            price=[20, None], area=[60, None], at=place("Quận 3")),
        ask("can ho quan 8 gan truong hoc duoi 3 ty co ho boi", A,
            price=[None, 3], at=place("Quận 8"), near=["school"], features=["pool"]),
        ask("vợ chồng trẻ mua căn hộ đầu tiên, 2pn, dưới 3 tỷ, gần trường học và siêu thị", A,
            price=[None, 3], bed=2, near=["school", "supermarket"]),
        ask("căn hộ view công viên quận 2 dưới 9 tỷ", A,
            price=[None, 9], at=place("Quận 2"), features=["park_view"]),
        ask("nhà riêng sổ hồng riêng Bình Thạnh 3 phòng ngủ khoảng 8 tỷ", H,
            about=8, bed=3, at=place("Bình Thạnh"), legal=["deed"]),
    ],
}  # fmt: skip


def main() -> None:
    with psycopg.connect(get_settings().postgres_dsn) as connection:
        corpus = Corpus.load(connection)
    drafter = Drafter(corpus)
    drafter.draft()
    questions = drafter.questions + [
        {"group": group, **item, "wording": f"{group}:{number}"}
        for group, items in HANDWRITTEN.items()
        for number, item in enumerate(items)
    ]
    print(dict(Counter(q["group"] for q in questions)))
    lines, counts = [], []
    for number, item in enumerate(questions, start=1):
        item = {"id": f"E{number:03}", "group": item.pop("group"), "split": "extended", **item}
        found = grade(Question(**item), corpus)
        counts.append(len(found))
        if not found:
            print("Không có tin đúng:", item["id"], item["query"])
        lines.append("  " + json.dumps(item, ensure_ascii=False))
    Path("evaluation/extended.json").write_text(
        "[\n" + ",\n".join(lines) + "\n]\n", encoding="utf-8", newline="\n"
    )
    print(len(lines), "câu; số tin đúng ít nhất", min(counts), "; bị loại", dict(drafter.rejected))


if __name__ == "__main__":
    main()
