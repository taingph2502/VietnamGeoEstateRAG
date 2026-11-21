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
    ],
)
def test_relations(ask, query, relation, strength, km):
    result = ask(query)
    [mention] = result.mentions
    assert (mention.relation, mention.strength, mention.km) == (relation, strength, km)
    assert ("ben thanh" in result.text) == ("Bến Thành" in query and "không" not in query)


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
