import json

import pytest

from geoestate.pipeline.clean import (
    check_price,
    clean,
    find_features,
    parse_number,
    parse_price,
    parse_unit_price,
    remove_phones,
)
from geoestate.pipeline.models import Flag, PipelineError


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("79,9 m²", 79.9),
        ("9.5 m²", 9.5),
        ("1.400 m²", 1400),
        ("1.234,5 m²", 1234.5),
        ("4 phòng", 4),
        ("Thỏa thuận", None),
        ("", None),
        (None, None),
    ],
)
def test_parse_number(text, expected):
    assert parse_number(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("8,2 tỷ", 8.2),
        ("5 Tỷ", 5),
        ("980 triệu", 0.98),
        ("49 triệu/m²", 3.332),
        ("Thỏa thuận", None),
        ("40 Đ", None),
    ],
)
def test_parse_price(text, expected):
    assert parse_price(text, 68) == expected


def test_unit_price_in_billions():
    assert parse_unit_price("1,05 tỷ/m²") == 1050


def test_low_price_needs_confirmation():
    assert check_price(3.2, 617, 5.19)
    assert not check_price(0.98, 130, 138.46)
    assert not check_price(0.98, 130, None)
    assert check_price(5, 50, None)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Bán nhà, LH 0901 234 ***", "Bán nhà"),
        ("Gọi 0901.234.567 ngay", "Gọi ngay"),
        ("Zalo: 0901234567", ""),
        ("+84 901 234 567 gặp Lan", "gặp Lan"),
        ("Giá 9.500.000.000 đồng", "Giá 9.500.000.000 đồng"),
        ("Mua từ CĐT", "Mua từ CĐT"),
        ("Diện tích 80 m2, đường 12m", "Diện tích 80 m2, đường 12m"),
    ],
)
def test_remove_phones(text, expected):
    assert remove_phones(text) == expected


def test_negated_features_are_ignored():
    assert find_features("Có hồ bơi, không có thang máy") == ["pool"]


def listing(sample, number):
    return next(item for item in sample.listings if item.id == 90000000 + number)


def test_details_table_wins_over_the_misread_card_price(sample):
    assert listing(sample, 5).price_billion == 32


def test_suspicious_price_is_cleared_but_a_confirmed_low_one_is_kept(sample):
    wrong, low = listing(sample, 19), listing(sample, 20)
    assert (wrong.price_billion, wrong.flags) == (None, [Flag.PRICE_SUSPICIOUS])
    assert (low.price_billion, low.area_m2, low.flags) == (9.8, 1400, [])


def test_missing_values_stay_missing(sample):
    assert listing(sample, 12).price_billion is None
    assert listing(sample, 12).flags == []
    assert listing(sample, 6).bedrooms is None


def test_repost_points_to_the_newest_listing(sample):
    reposts = {i.id: i.duplicate_of for i in sample.listings if i.duplicate_of}
    assert reposts == {90000009: 90000010}


def test_listing_codes_are_unique_and_sorted(sample):
    ids = [item.id for item in sample.listings]
    assert ids == sorted(set(ids))
    assert len(ids) == 24


def test_phone_numbers_are_gone(sample):
    assert not [i.id for i in sample.listings if "0900" in i.title + i.description]


def test_only_web_and_bundled_images_are_kept(sample_dir, tmp_path):
    line = (sample_dir / "listings.jsonl").read_text(encoding="utf-8").splitlines()[0]
    kept = ["https://example.com/a.jpg", "/mau/bep.webp"]
    dropped = ["//example.com/a.jpg", "/mau/../tu-van", "/da-luu", "data:image/png,x"]
    raw = json.loads(line) | {"image_urls": json.dumps(kept + dropped + kept)}
    path = tmp_path / "listings.jsonl"
    path.write_text(json.dumps(raw), encoding="utf-8")
    assert clean(path)[0].image_urls == kept


def test_sample_images_are_bundled_and_credited(sample, sample_dir):
    used = {url for item in sample.listings for url in item.image_urls}
    public = sample_dir.parents[1] / "web" / "public"
    bundled = {f"/mau/{path.name}" for path in (public / "mau").iterdir()}
    credits = (sample_dir.parent / "LICENSE.md").read_text(encoding="utf-8")
    assert used == bundled
    assert not [url for url in bundled if f"`{url.removeprefix('/mau/')}`" not in credits]


def test_unknown_property_type_stops_the_pipeline(sample_dir, tmp_path):
    line = (sample_dir / "listings.jsonl").read_text(encoding="utf-8").splitlines()[0]
    raw = json.loads(line) | {"real_estate_type": "Đất nền"}
    path = tmp_path / "listings.jsonl"
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(PipelineError, match="loại nhà"):
        clean(path)
