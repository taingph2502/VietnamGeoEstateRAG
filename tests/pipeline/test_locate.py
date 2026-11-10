from dataclasses import replace

import pytest

from geoestate.domain.boundaries import WardBoundaries
from geoestate.domain.places import PlaceDirectory
from geoestate.pipeline.locate import assign_clusters, locate
from geoestate.pipeline.models import Flag

TAN_MY = (10.7295, 106.7215)
HANOI = (21.0289, 105.8524)


@pytest.fixture(scope="module")
def directory(reference):
    return PlaceDirectory.load(reference / "hcmc_wards.json")


@pytest.fixture(scope="module")
def boundaries(reference):
    return WardBoundaries.load(reference / "hcmc_boundaries.json")


@pytest.fixture
def place(sample, directory, boundaries):
    """Định vị một tin với địa chỉ và tọa độ cho trước; trả về tin và tên phường."""
    names = {p.id: p.name for p in directory.places}

    def run(ward, area, location, estimate=None):
        item = replace(
            sample.listings[0],
            stated_ward=ward,
            stated_area=area,
            location=location,
            flags=[],
            cluster=None,
        )
        locate([item], directory, boundaries, {item.id: estimate} if estimate else {})
        return item, names.get(item.ward_id)

    return run


def test_matching_address_and_location(place):
    item, ward = place("Phường Tân Mỹ", "Quận 7", TAN_MY)
    assert (ward, item.former_area, item.flags) == ("Phường Tân Mỹ", "Quận 7", [])


def test_nearby_boundary_wins_over_the_address(place):
    item, ward = place("Phường Tân Hưng", "Quận 7", TAN_MY)
    assert (ward, item.flags) == ("Phường Tân Mỹ", [Flag.WARD_FROM_LOCATION])


def test_address_wins_over_a_distant_location(place):
    item, ward = place("Phường Dĩ An", "Thành Phố Dĩ An", TAN_MY)
    assert (ward, item.flags) == ("Phường Dĩ An", [Flag.LOCATION_CONFLICT])


def test_location_outside_the_city_is_estimated_or_cleared(place):
    item, ward = place("Phường Tân Mỹ", "Quận 7", HANOI, estimate=TAN_MY)
    assert (item.location, item.flags) == (TAN_MY, [Flag.LOCATION_IMPUTED])
    item, ward = place("Phường Tân Mỹ", "Quận 7", HANOI)
    assert (item.location, item.cluster) == (None, None)
    assert (ward, item.flags) == ("Phường Tân Mỹ", [Flag.LOCATION_MISSING])


def test_district_written_in_the_ward_field(place):
    item, ward = place("Quận 7", "Phường Tân Mỹ", TAN_MY)
    assert (ward, item.former_area, item.flags) == ("Phường Tân Mỹ", "Quận 7", [])
    item, ward = place("Quận 7", "", TAN_MY)
    assert (ward, item.flags) == ("Phường Tân Mỹ", [Flag.WARD_FROM_LOCATION])


def test_nothing_usable_is_flagged(place):
    item, ward = place("", "", HANOI)
    assert ward is None
    assert item.flags == [Flag.LOCATION_MISSING, Flag.WARD_MISSING]


def test_former_area_uses_the_most_specific_name(place):
    cat_lai = (10.7723, 106.7830)
    item, ward = place("Phường Cát Lái", "Thành Phố Thủ Đức", cat_lai)
    assert (ward, item.former_area) == ("Phường Cát Lái", "Quận 2")


def test_clusters_do_not_chain(sample):
    step = 0.0012  # khoảng 133 m
    items = [
        replace(sample.listings[0], id=i, location=(10.73 + i * step, 106.72)) for i in range(4)
    ]
    assign_clusters(items)
    assert [item.cluster for item in items] == ["c0001", "c0001", "c0002", "c0002"]
