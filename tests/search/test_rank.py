from types import SimpleNamespace

import pytest

from geoestate.domain.places import PlaceDirectory
from geoestate.search.conditions import InPlaces, InRange, Near, OneOf, Strength, around
from geoestate.search.listing import NearbyAmenity
from geoestate.search.rank import diversify, fuse
from geoestate.search.relax import relaxations


def test_fuse_rewards_agreement():
    scores = fuse([[1, 2, 3], [2, 1, 4]], 60)
    assert scores[1] == scores[2] > scores[3] == scores[4]
    assert fuse([[1], [1]], 60) == {1: 1.0}
    assert fuse([[1, 2], []], 60)[1] == 1.0


def test_diversify_keeps_three_per_cluster():
    listings = [SimpleNamespace(id=i, location_cluster="a") for i in range(5)]
    listings += [SimpleNamespace(id=i, location_cluster=None) for i in range(5, 10)]
    kept = [listing.id for listing, _ in diversify((x, None) for x in listings)]
    assert kept == [0, 1, 2, 5, 6, 7, 8, 9]


def test_scores_fall_with_distance_from_the_target():
    price = around("price_billion", 5)
    prices = (5, 4.5, 6.4)
    scores = [price.score(SimpleNamespace(price_billion=p)) for p in prices]
    assert scores == sorted(scores, reverse=True)
    assert scores[0] == 1
    near = Near(category="park", km=1.5, strength=Strength.PREFERRED)

    def at(km):
        return SimpleNamespace(nearest={"park": NearbyAmenity("x", km, True)}, latitude=1)

    assert near.score(at(0)) == 1
    assert near.score(at(1.5)) == 0.5
    assert near.score(at(3)) == 0


def test_relaxation_order(reference):
    directory = PlaceDirectory.load(reference / "hcmc_wards.json")
    [ward] = [p for p in directory.lookup("Phường Bình Thạnh")]
    kind = OneOf(field="property_type", codes=("apartment",))
    rooms = InRange(field="bedrooms", low=2, high=2)
    conditions = (
        kind,
        rooms,
        Near(category="metro", km=1),
        InRange(field="price_billion", high=4),
        InPlaces(names=("Phường Bình Thạnh",), ward_ids=ward.ward_ids),
    )
    first, second, third = relaxations(conditions, directory)
    assert first[2].km == 1.5
    assert first[3:] == conditions[3:]
    assert second[2].km == 1.5
    assert second[3].high == pytest.approx(4.6)
    assert set(third[4].ward_ids) > set(ward.ward_ids)
    assert third[:2] == (kind, rooms)


def test_nothing_to_relax():
    directory = PlaceDirectory(())
    locked = InRange(field="price_billion", high=4, locked=True)
    excluded = Near(category="market", km=1.5, strength=Strength.EXCLUDED)
    assert list(relaxations((locked, excluded), directory)) == []
