import pytest

from geoestate.domain.catalog import (
    AMENITY_CATEGORIES,
    DIRECTIONS,
    FEATURES,
    FURNISHINGS,
    LEGAL_STATUSES,
    PROPERTY_TYPES,
    Catalog,
    Option,
)


def code(option):
    return option and option.code


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("Căn hộ chung cư", "apartment"),
        ("Nhà riêng", "house"),
        ("Nhà mặt phố", "street_house"),
        ("Nhà biệt thự, liền kề", "villa"),
        ("Shophouse, nhà phố thương mại", "shophouse"),
        ("Đất nền", None),
    ],
)
def test_property_type_from_source(source, expected):
    assert code(PROPERTY_TYPES.from_source(source)) == expected


def test_near_thresholds_follow_the_spec():
    assert {c.code: c.near_km for c in AMENITY_CATEGORIES} == {
        "metro": 1.5,
        "bus_stop": 0.5,
        "school": 2,
        "university": 3,
        "hospital": 3,
        "mall": 3,
        "supermarket": 1.5,
        "market": 1.5,
        "park": 1.5,
    }


def test_amenity_source_name_is_mapped_once():
    assert code(AMENITY_CATEGORIES.from_source("college_university")) == "university"
    assert code(AMENITY_CATEGORIES.from_source("bus_stop")) == "bus_stop"
    assert AMENITY_CATEGORIES.from_source("bus") is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("chung cư gần chợ và bệnh viện", ["market", "hospital"]),
        ("can ho gan truong hoc, gan cho", ["school", "market"]),
        ("gần trường đại học", ["university"]),
        ("mua để cho thuê", []),
        ("mua de cho thue", []),
    ],
)
def test_amenities_mentioned_in_text(text, expected):
    assert [hit.value for hit in AMENITY_CATEGORIES.find(text)] == expected


def test_features_mentioned_in_text():
    hits = FEATURES.find("Có hồ bơi, thang máy, bảo vệ 24/7 và phòng gym")
    assert [hit.value for hit in hits] == ["pool", "elevator", "security", "gym"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Sổ đỏ/ Sổ hồng.", "deed"),
        ("Sổ đỏ/ Sổ hồng ( sử dụng chung)", "shared"),
        ("Đang chờ sổ, HĐMB", "pending"),
        ("HĐMb", "contract"),
        ("HDMB", "contract"),
        ("Có sổ.", "deed"),
        ("Liên hệ", None),
    ],
)
def test_legal_status(text, expected):
    assert code(LEGAL_STATUSES.classify(text)) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Full nội thất cao cấp.", "premium"),
        ("Không nội thất.", "none"),
        ("Nhà thô.", "none"),
        ("Nội thất full cơ bản.", "basic"),
        ("NTCB", "basic"),
        ("Đầy đủ.", "full"),
        ("Liên hệ", None),
    ],
)
def test_furnishing(text, expected):
    assert code(FURNISHINGS.classify(text)) == expected


def test_directions():
    assert code(DIRECTIONS.from_source("Đông - Nam")) == "southeast"
    assert code(DIRECTIONS.classify("nhà hướng tây bắc")) == "northwest"


def test_catalog_rejects_duplicates():
    with pytest.raises(ValueError, match="trùng"):
        Catalog(Option("a", "Một"), Option("a", "Hai"))
