from pathlib import Path

import pytest

from geoestate.domain.places import PlaceDirectory, PlaceKind

REFERENCE = Path(__file__).parents[2] / "data" / "reference" / "hcmc_wards.json"


@pytest.fixture(scope="module")
def directory():
    return PlaceDirectory.load(REFERENCE)


def names(directory, text):
    return [place.name for place in directory.lookup(text)]


def test_reference_is_complete(directory):
    wards = [place for place in directory.places if place.kind is PlaceKind.WARD]
    ids = [(place.kind, place.id) for place in directory.places]
    assert len(wards) == 168
    assert len(ids) == len(set(ids))


def test_every_place_is_found_by_its_official_name(directory):
    missing = [p.name for p in directory.places if p not in directory.lookup(p.name)]
    assert missing == []


@pytest.mark.parametrize("text", ["Bình Thạnh", "binh thanh", "BÌNH THẠNH"])
def test_name_without_a_level_returns_both_the_ward_and_the_former_district(directory, text):
    assert names(directory, text) == ["Phường Bình Thạnh", "Quận Bình Thạnh"]


def test_level_word_selects_the_kind(directory):
    assert names(directory, "phường Bình Thạnh") == ["Phường Bình Thạnh"]
    assert names(directory, "Q. Bình Thạnh") == ["Quận Bình Thạnh"]


@pytest.mark.parametrize("text", ["Quận 7", "quan 7", "Q7", "q.7", "Quận 07"])
def test_numbered_district_spellings(directory, text):
    assert names(directory, text) == ["Quận 7"]


def test_bare_number_is_not_a_place(directory):
    assert names(directory, "3") == []


def test_district_number_never_becomes_a_former_ward(directory):
    assert names(directory, "Quận 14") == []
    kinds = {place.kind for place in directory.lookup("P14")}
    assert kinds == {PlaceKind.FORMER_WARD}


def test_former_ward_points_to_its_new_ward(directory):
    (thao_dien,) = directory.lookup("Thảo Điền")
    (an_khanh,) = directory.lookup("phường An Khánh")
    assert thao_dien.kind is PlaceKind.FORMER_WARD
    assert thao_dien.parent == "Thành phố Thủ Đức"
    assert thao_dien.ward_ids == (an_khanh.id,)


def test_district_merged_before_2025_keeps_its_parent(directory):
    (district,) = directory.lookup("Quận 2")
    assert district.parent == "Thành phố Thủ Đức"
    assert district.ward_ids == ()


def test_former_district_lists_its_wards(directory):
    (district,) = directory.lookup("Quận Bình Thạnh")
    (ward,) = directory.lookup("phường Bình Thạnh")
    assert ward.id in district.ward_ids


def test_accents_settle_names_that_only_differ_in_accents(directory):
    assert names(directory, "xã Thạnh An") == ["Xã Thạnh An"]
    assert names(directory, "xã Thanh An") == ["Xã Thanh An"]
    assert set(names(directory, "xa thanh an")) == {"Xã Thạnh An", "Xã Thanh An"}


def test_unknown_or_empty_name(directory):
    assert names(directory, "Hà Nội") == []
    assert names(directory, "") == []
