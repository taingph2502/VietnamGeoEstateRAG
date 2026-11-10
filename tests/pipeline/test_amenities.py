from collections import Counter
from dataclasses import replace

import pytest

from geoestate.pipeline.amenities import Route, Routes, link_amenities
from geoestate.pipeline.models import Amenity, PipelineError

HOME = (10.73, 106.72)


@pytest.fixture
def home(sample):
    return replace(sample.listings[0], location=HOME)


def parks(count):
    return {
        f"p{i}": Amenity(f"p{i}", "park", None, None, (HOME[0] + i * 0.001, HOME[1]))
        for i in range(1, count + 1)
    }


def test_straight_line_is_used_without_routes(home):
    links = link_amenities([home], parks(7), {})
    assert [(link.amenity_id, link.rank) for link in links] == [
        ("p1", 1),
        ("p2", 2),
        ("p3", 3),
        ("p4", 4),
        ("p5", 5),
    ]
    assert all(link.driving_km is None for link in links)
    assert links[0].straight_km == pytest.approx(0.111, abs=0.001)


def test_routes_are_ranked_by_driving_distance(home):
    routes = {home.id: Routes(HOME, [Route("p1", 0.1, 3.0, 6), Route("p2", 0.2, 0.5, 1)])}
    links = link_amenities([home], parks(2), routes)
    assert [(link.amenity_id, link.driving_km) for link in links] == [("p2", 0.5), ("p1", 3.0)]


def test_impossible_driving_distance_is_dropped(home):
    routes = {home.id: Routes(HOME, [Route("p1", 0.5, 0.01, 0.1)])}
    (link,) = link_amenities([home], parks(1), routes)
    assert (link.straight_km, link.driving_km, link.driving_minutes) == (0.5, None, None)


def test_routes_from_another_origin_are_ignored(home):
    routes = {home.id: Routes((10.8, 106.8), [Route("p1", 9, 9, 9)])}
    (link,) = link_amenities([home], parks(1), routes)
    assert link.driving_km is None


def test_unknown_amenity_stops_the_pipeline(home):
    routes = {home.id: Routes(HOME, [Route("gone", 1, 1, 1)])}
    with pytest.raises(PipelineError, match="gone"):
        link_amenities([home], parks(1), routes)


def test_sample_links(sample):
    per_group = Counter(
        (link.listing_id, sample.amenities[link.amenity_id].category) for link in sample.links
    )
    assert max(per_group.values()) <= 5
    assert 90000021 not in {link.listing_id for link in sample.links}  # không có tọa độ
    straight = {link.listing_id for link in sample.links if link.driving_km is None}
    assert 90000006 in straight  # không có tuyến đường
