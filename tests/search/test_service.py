"""Tìm kiếm trên dữ liệu mẫu trong PostgreSQL."""

from dataclasses import replace

import pytest

from geoestate.domain.places import PlaceDirectory
from geoestate.embedding import EmbeddingError
from geoestate.pipeline.load import load
from geoestate.search.conditions import (
    BelongsTo,
    HasFeature,
    InPlaces,
    InRange,
    Near,
    OneOf,
    Strength,
)
from geoestate.search.listing import read_listings
from geoestate.search.retrieve import by_date, by_text
from geoestate.search.service import RENTAL_MESSAGE, Mode, SearchService


@pytest.fixture(scope="module")
def loaded(connection, dataset):
    load(connection, dataset)
    return connection


@pytest.fixture
def service(loaded, embedder, reference):
    return SearchService(loaded, embedder, PlaceDirectory.load(reference / "hcmc_wards.json"))


def ids(response):
    return [result.listing.id for result in response.results]


def test_binh_thanh_covers_the_ward_and_the_old_district(service):
    response = service.search("chung cư ở Bình Thạnh")
    assert {90000007, 90000008} <= set(ids(response))
    exact = [r for r in response.results if r.tier == 0]
    assert all(r.listing.former_area == "Quận Bình Thạnh" for r in exact)
    assert any("Quận Bình Thạnh cũ" in note for note in response.notes)


@pytest.mark.parametrize("strength", list(Strength))
@pytest.mark.parametrize(
    "condition",
    [
        InRange(field="price_billion", low=3, high=9),
        InRange(field="bedrooms", low=2, high=2),
        OneOf(field="property_type", codes=("apartment",)),
        OneOf(field="legal_status", codes=("deed",)),
        InPlaces(names=("x",), former_areas=("Quận 7",)),
        Near(category="metro", km=0.7),
        Near(category="market", km=1.5),
        HasFeature(code="pool"),
        BelongsTo(field="project_id", ids=(1, 2), name="x"),
    ],
)
def test_sql_and_python_agree(loaded, condition, strength):
    condition = replace(condition, strength=strength)
    everything = by_date(loaded, [])
    listings = read_listings(loaded, everything)
    expected = {
        i
        for i in everything
        if strength is Strength.PREFERRED or condition.satisfied_by(listings[i])
    }
    assert set(by_date(loaded, [condition])) == expected


def test_reposts_are_never_returned(loaded):
    assert 90000010 in by_date(loaded, [])
    assert 90000009 not in by_date(loaded, [])


def test_text_needs_only_one_matching_word(loaded):
    assert 90000005 in by_text(loaded, "vuon tukhongcotrongtin", [])
    assert by_text(loaded, "", []) == []


def test_unknown_location_is_neither_near_nor_far(loaded):
    for strength in (Strength.REQUIRED, Strength.EXCLUDED):
        near = Near(category="market", km=1.5, strength=strength)
        assert 90000021 not in by_date(loaded, [near])


def test_relaxed_results_come_after_exact_ones(service):
    response = service.search("căn hộ Quận 7 dưới 3 tỷ")
    tiers = [r.tier for r in response.results]
    assert tiers == sorted(tiers)
    assert tiers[0] == 0
    assert response.relaxations
    for result in response.results:
        assert bool(result.explanation.relaxed) == (result.tier > 0)
        assert result.listing.property_type == "apartment"


def test_locked_and_excluded_conditions_are_not_relaxed(service):
    response = service.search("căn hộ Quận 7 phải dưới 3 tỷ")
    assert all(r.listing.price_billion <= 3 for r in response.results)
    response = service.search("căn hộ dưới 9 tỷ không ở Quận 7")
    assert response.results
    assert all(r.listing.former_area != "Quận 7" for r in response.results)


def test_filters_override_the_question(service):
    chosen = OneOf(field="property_type", codes=("villa",))
    response = service.search("căn hộ có hồ bơi", filters=[chosen])
    assert ids(response)
    assert all(r.listing.property_type == "villa" for r in response.results)


def test_unsure_words_are_reported(service):
    response = service.search("căn hộ, mình không thích sống gần chợ")
    assert not any("chợ" in c.label for c in response.conditions)
    assert any("“gần chợ”" in note for note in response.notes)


def test_rental_question_returns_no_listing(service):
    response = service.search("cho thuê căn hộ quận 7")
    assert response.results == ()
    assert response.notes == (RENTAL_MESSAGE,)


def test_search_without_embedding(service, embedder, monkeypatch):
    def fail(texts):
        raise EmbeddingError("tắt")

    monkeypatch.setattr(embedder, "embed", fail)
    response = service.search("biệt thự sân vườn")
    assert response.degraded == ("embedding",)
    assert ids(response)
    assert service.search("biệt thự sân vườn", mode=Mode.TEXT).degraded == ()


def test_other_embedding_model_is_not_compared(service, embedder, monkeypatch):
    monkeypatch.setattr(embedder, "model", "khác", raising=False)
    assert service.search("biệt thự").degraded == ("embedding",)


def test_explanation_uses_listing_data(service):
    response = service.search("căn hộ Quận 7 có hồ bơi gần công viên khoảng 5 tỷ")
    first = response.results[0]
    assert first.listing.id in (90000001, 90000022)
    assert "hồ bơi" in first.explanation.text
    assert "km" in first.explanation.text
    without = next(r for r in response.results if "pool" not in r.listing.features)
    assert "không nhắc tới hồ bơi" in without.explanation.text
