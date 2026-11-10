import pytest

from geoestate.domain.boundaries import WardBoundaries, distance_km

SQUARE = [[106.7, 10.7], [106.8, 10.7], [106.8, 10.8], [106.7, 10.8], [106.7, 10.7]]
HOLE = [[106.74, 10.74], [106.76, 10.74], [106.76, 10.76], [106.74, 10.76], [106.74, 10.74]]


@pytest.fixture
def boundaries():
    return WardBoundaries({"outer": [[SQUARE, HOLE]], "inner": [[HOLE]]})


def test_point_in_a_hole_belongs_to_the_inner_ward(boundaries):
    assert boundaries.ward_at((10.75, 106.75)) == "inner"
    assert boundaries.ward_at((10.72, 106.72)) == "outer"


def test_point_just_outside_is_tolerated_but_a_far_one_is_not(boundaries):
    assert boundaries.ward_at((10.8005, 106.72)) == "outer"
    assert boundaries.ward_at((10.802, 106.72)) is None


def test_distance_to_the_edge(boundaries):
    assert boundaries.distance_m("outer", (10.81, 106.75)) == pytest.approx(1112, abs=2)
    assert boundaries.distance_m("outer", (10.72, 106.72)) == 0


def test_real_wards(reference):
    real = WardBoundaries.load(reference / "hcmc_boundaries.json")
    assert real.ward_at((10.7725, 106.698)) == "26743"  # Chợ Bến Thành
    assert real.ward_at((21.0289, 105.8524)) is None  # Hà Nội


def test_distance_km():
    assert distance_km((10.0, 106.0), (11.0, 106.0)) == pytest.approx(111.19, abs=0.01)
