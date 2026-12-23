import pytest

from geoestate.domain.places import PlaceDirectory
from geoestate.search.conditions import (
    BelongsTo,
    HasFeature,
    InPlaces,
    InRange,
    Near,
    OneOf,
    Strength,
)
from geoestate.search.entities import EntityIndex, EntityKind, Relation
from geoestate.search.understand import understand

HOUSES = {"house", "street_house", "villa", "shophouse"}


@pytest.fixture(scope="module")
def directory(reference):
    return PlaceDirectory.load(reference / "hcmc_wards.json")


@pytest.fixture(scope="module")
def ask(directory):
    index = EntityIndex(
        projects=[(1, "The Origami - Vinhomes Grand Park"), (2, "Masteri An Phú")],
        streets=[(1, "Nguyễn Hữu Cảnh"), (2, "Số 8"), (3, "Tân Sơn Nhì"), (4, "20")],
        amenities=[
            ("d", "mall", "Phố Thương Mại"),
            ("a", "market", "Chợ Bến Thành"),
            ("b", "metro", "Thảo Điền"),
            ("c", "school", "Trường tiểu học"),
            ("e", "mall", "Gigamall"),
            ("f", "park", "Cây xanh"),
        ],
        directory=directory,
    )
    return lambda query: understand(query, directory, index)


def find(understanding, kind, **fields):
    return [
        c
        for c in understanding.conditions
        if isinstance(c, kind) and all(getattr(c, k) == v for k, v in fields.items())
    ]


@pytest.mark.parametrize(
    ("query", "low", "high"),
    [
        ("căn hộ dưới 4 tỷ", None, 4),
        ("căn hộ không quá 4,5 tỷ", None, 4.5),
        ("nhà từ 6 đến 10 tỷ", 6, 10),
        ("nhà 6-10 tỷ", 6, 10),
        ("nhà trên 12 tỷ", 12, None),
        ("nhà không dưới 12 tỷ", 12, None),
        ("nhà 3 tỷ rưỡi trở lại", None, 3.5),
        ("nhà dưới 5 tỷ 200 triệu", None, 5.2),
        ("nhà từ 800 triệu đến 1,2 tỷ", 0.8, 1.2),
        ("nhà trên 3 tỷ và dưới 5 tỷ", 3, 5),
        ("can ho duoi 4 ty", None, 4),
        ("nhà dưới 5ty5", None, 5.5),
        ("nhà dưới 1 tỷ 8 quận 8", None, 1.8),
        ("nhà dưới bốn tỷ", None, 4),
        ("nhà từ 4 tỷ tới 4 tỷ 8", 4, 4.8),
        ("nhà 2 tỷ 8 - 3 tỷ 5", 2.8, 3.5),
        ("nhà hai chục tới ba chục tỷ", 20, 30),
        ("nhà mười lăm tỷ trở lại", None, 15),
        ("nhà dưới 4 tỏi", None, 4),
        ("nhà hơn tỷ rưỡi", 1.5, None),
        ("mình có 6 tỷ, muốn mua nhà", None, 6),
        ("ngân sách 3500 triệu", None, 3.5),
    ],
)
def test_price(ask, query, low, high):
    [price] = find(ask(query), InRange, field="price_billion")
    assert (price.low, price.high, price.target) == (low, high, None)


def test_about_price_filters_30_percent_and_scores_closeness(ask):
    [price] = find(ask("khoảng 5 tỷ 2 phòng ngủ"), InRange, field="price_billion")
    assert (price.low, price.high, price.target) == (3.5, 6.5, 5)
    assert price.strength is Strength.REQUIRED


@pytest.mark.parametrize(
    ("query", "field", "low", "high"),
    [
        ("căn hộ 2 phòng ngủ", "bedrooms", 2, 2),
        ("căn hộ 2PN 2WC", "bathrooms", 2, None),
        ("nhà ba phòng ngủ", "bedrooms", 3, 3),
        ("ít nhất 3 phòng ngủ và 2 phòng tắm", "bedrooms", 3, None),
        ("căn hộ 2-3 phòng ngủ", "bedrooms", 2, 3),
        ("từ 70m2 trở lên", "area_m2", 70, None),
        ("diện tích từ 55m2 đến 75m2", "area_m2", 55, 75),
        ("căn hộ 70-80m", "area_m2", 70, 80),
        ("nhà trên 80 mét", "area_m2", 80, None),
        ("nhà trăm mét vuông trở lên", "area_m2", 100, None),
        ("căn hộ 2 ngủ", "bedrooms", 2, 2),
        ("căn hộ một hoặc hai phòng ngủ", "bedrooms", 1, 2),
    ],
)
def test_rooms_and_area(ask, query, field, low, high):
    [condition] = find(ask(query), InRange, field=field)
    assert (condition.low, condition.high) == (low, high)


@pytest.mark.parametrize(
    ("query", "names"),
    [
        ("chung cư ở Bình Thạnh", ("Phường Bình Thạnh", "Quận Bình Thạnh cũ")),
        ("chung cu binh thanh", ("Phường Bình Thạnh", "Quận Bình Thạnh cũ")),
        ("q7 căn hộ", ("Quận 7 cũ",)),
        ("quận 1, 3 hoặc 5 trên 20 tỷ", ("Quận 1 cũ", "Quận 3 cũ", "Quận 5 cũ")),
        ("căn hộ An Phú Quận 2", ("Phường An Phú cũ (Thành phố Thủ Đức)",)),
        ("nhà đất Phường Tân Sơn Nhì", ("Phường Tân Sơn Nhì",)),
        ("căn hộ khu Phú Mỹ Hưng", ("Phú Mỹ Hưng",)),
        ("căn hộ quận Bảy", ("Quận 7 cũ",)),
        ("nhà quận nhất", ("Quận 1 cũ",)),
        ("nhà phố Bình Tân", ("Phường Bình Tân", "Quận Bình Tân cũ")),
        ("gần công viên, Tân Phú", ("Phường Tân Phú", "Quận Tân Phú cũ")),
    ],
)
def test_places(ask, query, names):
    [places] = find(ask(query), InPlaces)
    assert (places.names, places.strength) == (names, Strength.REQUIRED)


@pytest.mark.parametrize(
    "query",
    [
        "gia đình hòa bình an lạc",  # Tên dễ nhầm không có từ chỉ vị trí
        "căn hộ gần ga Thảo Điền",  # Tên ga
        "Masteri An Phú",  # Nằm trong tên dự án
        "căn hộ ở Sài Gòn",  # Cả thành phố
        "nhà đường Nguyễn Hữu Cảnh",
    ],
)
def test_not_a_place(ask, query):
    assert not find(ask(query), InPlaces)


def test_property_types(ask):
    def codes(query):
        return {code for c in find(ask(query), OneOf, field="property_type") for code in c.codes}

    assert codes("chung cư 2PN") == {"apartment"}
    assert codes("nhà dưới 5 tỷ") == HOUSES
    assert codes("nhà riêng dưới 5 tỷ") == {"house"}
    assert codes("nhà phố dưới 5 tỷ") == {"house", "street_house"}
    assert codes("căn hộ cho nhà đầu tư") == {"apartment"}
    assert codes("2 nhà vệ sinh") == set()


def test_near_is_preferred_and_a_distance_is_required(ask):
    [near] = find(ask("nhà gần trường học"), Near)
    assert (near.category, near.km, near.strength) == ("school", 2, Strength.PREFERRED)
    for query in ("nhà cách metro dưới 1 km", "nhà trong bán kính 1000m quanh metro"):
        [near] = find(ask(query), Near)
        assert (near.category, near.km, near.strength) == ("metro", 1, Strength.REQUIRED)
    [far] = find(ask("nhà cách chợ trên 1 km"), Near)
    assert (far.km, far.strength) == (1, Strength.EXCLUDED)


def test_negation(ask):
    result = ask("không lấy chung cư, ở Quận 7")
    assert find(result, OneOf)[0].strength is Strength.EXCLUDED
    assert find(result, InPlaces)[0].strength is Strength.REQUIRED

    both = ask("nhà không gần chợ và bệnh viện")
    assert {(n.category, n.strength) for n in find(both, Near)} == {
        ("market", Strength.EXCLUDED),
        ("hospital", Strength.EXCLUDED),
    }
    mixed = ask("nhà không gần chợ, gần trường học")
    assert {(n.category, n.strength) for n in find(mixed, Near)} == {
        ("market", Strength.EXCLUDED),
        ("school", Strength.PREFERRED),
    }
    [places] = find(ask("nhà đất trừ Quận 12 và Bình Tân"), InPlaces)
    assert places.strength is Strength.EXCLUDED
    assert find(ask("nhà ngoài Quận 12"), InPlaces)[0].strength is Strength.EXCLUDED
    assert "Quận 12 cũ" in places.names
    assert "Quận Bình Tân cũ" in places.names


@pytest.mark.parametrize(
    "query",
    [
        "nhà chê gần chợ",
        "nhà né chợ ra giùm",
        "nhà cách xa chợ",
        "nhà xa chợ",
        "nha ne cho ra",
        "nhà sợ gần chợ",
    ],
)
def test_ways_to_avoid_a_place(ask, query):
    [near] = find(ask(query), Near)
    assert (near.category, near.strength) == ("market", Strength.EXCLUDED)


@pytest.mark.parametrize(
    "query", ["nhà không quá xa chợ", "nhà không ngại gần chợ", "nhà miễn là gần chợ"]
)
def test_not_far_means_near(ask, query):
    assert find(ask(query), Near)[0].strength is Strength.PREFERRED


@pytest.mark.parametrize(
    ("query", "code"),
    [
        ("tìm nhà quận 2, biệt thự thì thôi", "villa"),
        ("nhà quận 9, khỏi giới thiệu shophouse", "shophouse"),
        ("nhà Tân Bình, loại nhà mặt phố ra", "street_house"),
        ("nhà quận 3, đừng mặt tiền", "street_house"),
        ("nhà quận 3, chung cư không lấy", "apartment"),
    ],
)
def test_ways_to_refuse_a_type(ask, query, code):
    types = find(ask(query), OneOf, field="property_type")
    assert [c.codes for c in types if c.strength is Strength.EXCLUDED] == [(code,)]
    assert {x for c in types if c.strength is Strength.REQUIRED for x in c.codes} == HOUSES


@pytest.mark.parametrize(
    "refusal",
    [
        "chung cư thì mình không xem",
        "chung cư thì vợ chồng mình không thích đâu",
        "chung cư thì không cần",
        "chung cư em xin miễn",
        "chung cư mình bỏ qua",
        "nói không với chung cư",
        "mình không có nhu cầu mua chung cư",
        "đừng đưa mình chung cư",
        "chung cư mình không thích nhưng gần chợ thì tốt",
    ],
)
def test_ways_to_refuse_a_type_with_a_subject(ask, refusal):
    result = ask(f"mua nhà quận 7, {refusal}")
    types = find(result, OneOf, field="property_type")
    assert [c.codes for c in types if c.strength is Strength.EXCLUDED] == [("apartment",)]
    assert find(result, InPlaces)[0].strength is Strength.REQUIRED
    assert all(n.strength is Strength.PREFERRED for n in find(result, Near))


@pytest.mark.parametrize(
    "refusal",
    [
        "gần chợ quá thì thôi",
        "gần chợ thì mình không lấy",
        "gần chợ là mình bỏ qua",
        "gần chợ ồn lắm mình không chịu được",
        "không quá gần chợ",
        "gan cho qua thi thoi",
    ],
)
def test_ways_to_refuse_a_place_nearby(ask, refusal):
    [near] = find(ask(f"nhà quận 7, {refusal}" if not refusal.isascii() else refusal), Near)
    assert (near.category, near.strength) == ("market", Strength.EXCLUDED)


def test_one_refusal_covers_joined_things(ask):
    result = ask("nhà quận 7, gần chợ hay bệnh viện thì thôi")
    assert {(n.category, n.strength) for n in find(result, Near)} == {
        ("market", Strength.EXCLUDED),
        ("hospital", Strength.EXCLUDED),
    }
    [places] = find(ask("căn hộ, quận 9 với quận 12 thì mình không ở"), InPlaces)
    assert places.strength is Strength.EXCLUDED
    assert {"Quận 9 cũ", "Quận 12 cũ"} <= set(places.names)


@pytest.mark.parametrize(
    "query",
    [
        "nhà gần chợ, xa quá thì thôi",
        "nhà gần chợ, không lấy biệt thự",
        "nhà gần chợ mình không thích biệt thự",
        "nhà gần chợ là mình lấy liền",
        "nhà gần chợ, không được thì gần trường học",
        "có nhà gần chợ không",
    ],
)
def test_refusing_something_else_keeps_the_wish(ask, query):
    markets = [n for n in find(ask(query), Near) if n.category == "market"]
    assert [n.strength for n in markets] == [Strength.PREFERRED]


@pytest.mark.parametrize(
    ("query", "words"),
    [
        ("nhà quận 7, chung cư không nằm trong lựa chọn của mình", ("chung cư",)),
        ("nhà quận 7, đừng gửi chung cư cho mình", ("chung cư",)),
        ("nhà quận 7, mình không thích sống gần chợ", ("gần chợ",)),
        ("nhà quận 7, gần chợ ồn lắm, thôi khỏi", ("gần chợ",)),
        ("nhà quận 7, biệt thự và shophouse xa lạ quá nên thôi", ("biệt thự", "shophouse")),
        ("nhà quận 7, chợ Bến Thành ồn nên mình không lấy", ("gần chợ Bến Thành",)),
        ("nhà quận 7, không có gara cũng được", ("gara",)),
    ],
)
def test_unclear_refusals_are_neither_wanted_nor_excluded(ask, query, words):
    result = ask(query)
    assert result.unsure == words
    assert [c.names for c in find(result, InPlaces)] == [("Quận 7 cũ",)]
    assert {x for c in find(result, OneOf) for x in c.codes} == HOUSES
    assert not find(result, Near) and not find(result, HasFeature) and not result.mentions


@pytest.mark.parametrize(
    "query",
    [
        "có nhà nào gần chợ không",
        "nhà gần chợ không quá 4 tỷ",
        "nhà gần chợ, không ngập nước",
        "nhà gần chợ không ngập nước",
        "nhà gần chợ vì mẹ mình không đi xa được",
        "không biết có nhà nào gần chợ",
        "mình ngại đi xa nên muốn nhà gần chợ",
        "nhà gần chợ, không gần bệnh viện",
        "nhà gần chợ, mắc quá thì thôi",
    ],
)
def test_a_negation_about_something_else_raises_no_doubt(ask, query):
    result = ask(query)
    assert result.unsure == ()
    markets = [n for n in find(result, Near) if n.category == "market"]
    assert [n.strength for n in markets] == [Strength.PREFERRED]


@pytest.mark.parametrize(
    "words", ["gần chợ", "gần bệnh viện", "chung cư", "quận 9", "gara", "gần chợ Bến Thành"]
)
def test_the_suggested_wording_is_understood(ask, words):
    wanted, refused = ask(f"tìm nhà, muốn {words}"), ask(f"tìm nhà, không {words}")
    assert wanted.unsure == refused.unsure == ()
    asked = [c for c in wanted.conditions if set(getattr(c, "codes", ())) != HOUSES]
    assert any(c.strength is not Strength.EXCLUDED for c in asked) or wanted.mentions
    exclusions = [c for c in refused.conditions if c.strength is Strength.EXCLUDED]
    assert exclusions or refused.mentions[0].strength is Strength.EXCLUDED


def test_price_limits_are_not_refusals(ask):
    for query in ("nhà gần chợ, đừng cao hơn 8 tỷ", "nhà gần chợ đừng cao hơn 8 tỷ"):
        result = ask(query)
        assert find(result, InRange)[0].high == 8
        assert find(result, Near)[0].strength is Strength.PREFERRED


def test_indifference_is_not_a_wish(ask):
    assert not find(ask("căn hộ có hồ bơi hay không cũng được"), HasFeature)


@pytest.mark.parametrize("query", ["nhà hẻm 6m", "nhà ngang 20m", "nhà cách trung tâm 500m"])
def test_lengths_are_not_areas(ask, query):
    assert not find(ask(query), InRange, field="area_m2")


def test_excluded_project_is_not_searched_for(ask):
    result = ask("căn hộ Quận 9 không thuộc Vinhomes Grand Park")
    [project] = find(result, BelongsTo)
    assert (project.ids, project.strength) == ((1,), Strength.EXCLUDED)
    assert "vinhomes" not in result.text
    assert result.mentions[0].strength is Strength.EXCLUDED


def test_must_and_prefer(ask):
    result = ask("căn hộ phải có hồ bơi, ưu tiên gần công viên")
    [pool] = find(result, HasFeature)
    assert (pool.code, pool.strength, pool.locked) == ("pool", Strength.REQUIRED, True)
    assert find(result, Near)[0].strength is Strength.PREFERRED
    [price] = find(ask("giá bắt buộc dưới 5 tỷ"), InRange)
    assert price.locked
    [place] = find(ask("ưu tiên Quận 7, căn hộ"), InPlaces)
    assert place.strength is Strength.PREFERRED


def test_unneeded_feature_is_dropped(ask):
    result = ask("không cần thang máy, có gara")
    assert [c.code for c in find(result, HasFeature)] == ["garage"]
    assert "thang" not in result.text


def test_entities(ask):
    def names(query):
        return [(m.entity.kind, m.entity.name) for m in ask(query).mentions]

    assert names("căn hộ Vinhomes Grand Park") == [(EntityKind.PROJECT, "Vinhomes Grand Park")]
    assert names("nhà gần chợ Bến Thành") == [(EntityKind.AMENITY, "Chợ Bến Thành")]
    assert names("nhà gần ga Thảo Điền") == [(EntityKind.AMENITY, "Thảo Điền")]
    assert names("nhà phố thương mại quận 9") == []
    assert names("nhà gần Gigamall") == [(EntityKind.AMENITY, "Gigamall")]
    assert names("nhà gần nhiều cây xanh") == []
    assert names("nhà đường Số 8") == [(EntityKind.STREET, "Số 8")]
    assert names("nhà Thảo Điền trên 20 tỷ gần trường tiểu học") == []


@pytest.mark.parametrize(
    ("query", "rental"),
    [
        ("cho thuê căn hộ quận 7", True),
        ("thuê nhà nguyên căn 20 triệu/tháng", True),
        ("tôi muốn thuê chung cư", True),
        ("mua để cho thuê căn hộ 1PN", False),
        ("nhà mặt tiền kinh doanh hoặc cho thuê dòng tiền ổn định", False),
        ("căn hộ dễ cho chuyên gia nước ngoài thuê", False),
    ],
)
def test_rental(ask, query, rental):
    assert ask(query).is_rental is rental


def test_remaining_text(ask):
    assert ask("chung cư ở Bình Thạnh dưới 5 tỷ").text == ""
    assert ask("biệt thự yên tĩnh thoáng mát Quận 7").text == "yen tinh thoang mat"
    assert ask("căn hộ có hồ bơi").text == "ho boi"


@pytest.mark.parametrize(
    ("query", "relation", "strength", "km"),
    [
        ("căn hộ Vinhomes Grand Park", Relation.IN, Strength.PREFERRED, None),
        ("nhà gần Vinhomes Grand Park", Relation.NEAR, Strength.PREFERRED, None),
        ("nhà gần dự án Vinhomes Grand Park", Relation.NEAR, Strength.PREFERRED, None),
        ("cùng phường với dự án Masteri An Phú", Relation.SAME_WARD, Strength.REQUIRED, None),
        ("nhà gần chợ Bến Thành", Relation.NEAR, Strength.PREFERRED, None),
        ("nhà cách chợ Bến Thành dưới 2 km", Relation.NEAR, Strength.REQUIRED, 2),
        ("nhà trong bán kính 500m quanh chợ Bến Thành", Relation.NEAR, Strength.REQUIRED, 0.5),
        ("nhà không gần ga Thảo Điền", Relation.NEAR, Strength.EXCLUDED, None),
        ("nhà không gần chợ Bến Thành", Relation.NEAR, Strength.EXCLUDED, None),
        ("nhà ngay chợ Bến Thành", Relation.NEAR, Strength.PREFERRED, None),
        ("mình làm việc ở chợ Bến Thành", Relation.NEAR, Strength.PREFERRED, None),
        ("nhà gần chợ Bến Thành, xa nhất 1 cây số", Relation.NEAR, Strength.REQUIRED, 1),
        ("từ chợ Bến Thành đổ lại 1km", Relation.NEAR, Strength.REQUIRED, 1),
        ("nhà quanh khu Vinhomes Grand Park", Relation.NEAR, Strength.PREFERRED, None),
        ("nhà lân cận dự án Masteri An Phú", Relation.NEAR, Strength.PREFERRED, None),
        ("đang ở Masteri An Phú, mua thêm gần đây", Relation.NEAR, Strength.PREFERRED, None),
        ("nhà chung phường với Masteri An Phú", Relation.SAME_WARD, Strength.REQUIRED, None),
        ("phường của Masteri An Phú còn nhà không", Relation.SAME_WARD, Strength.REQUIRED, None),
    ],
)
def test_relations(ask, query, relation, strength, km):
    result = ask(query)
    [mention] = result.mentions
    assert (mention.relation, mention.strength, mention.km) == (relation, strength, km)
    assert ("ben thanh" in result.text) == ("Bến Thành" in query and "không" not in query)


def test_longer_name_wins_over_a_project_inside_it(directory):
    index = EntityIndex(
        projects=[(1, "Khu đô thị Nam Long")],
        streets=[(1, "Nguyễn Tri Phương"), (2, "4")],
        amenities=[
            ("a", "mall", "Vincom Plus Nam Long Quận 7"),
            ("b", "hospital", "Bệnh viện Nguyễn Tri Phương"),
            ("c", "university", "Trường Đại học Luật Thành phố Hồ Chí Minh"),
            ("d", "hospital", "Trạm y tế"),
            ("e", "park", "Công viên 2"),
        ],
        directory=directory,
    )

    def ids(text):
        return [hit.entity.ids for hit in index.find(text)]

    assert ids("nhà ngay Vincom Plus Nam Long Quận 7") == [("a",)]
    assert ids("nhà 3km từ bệnh viện Nguyễn Tri Phương") == [("b",)]
    assert ids("nhà gần ĐH Luật") == ids("nhà gần đại học Luật") == [("c",)]
    assert ids("nhà gần trạm y tế") == []
    assert ids("nhà gần công viên 2 phòng ngủ") == ids("nhà mặt phố 4 pn") == []


def test_place_names_have_short_forms(directory):
    index = EntityIndex(
        projects=[(1, "The Landmark 81 - Vinhomes Central Park")],
        amenities=[
            ("a", "university", "Trường Đại học Văn Lang - Cơ sở 2"),
            ("b", "university", "Đại học Văn Lang"),
        ],
        directory=directory,
    )
    [hit] = index.find("gần đại học Văn Lang")
    assert set(hit.entity.ids) == {"a", "b"}
    assert index.find("căn hộ Landmark 81")[0].entity.ids == (1,)
