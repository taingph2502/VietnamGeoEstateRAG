import unicodedata

import pytest

from geoestate.domain.text import PhraseIndex, fold, normalize


def values(index, text):
    return [hit.value for hit in index.find(text)]


@pytest.mark.parametrize("form", ["NFC", "NFD"])
def test_fold_removes_every_accent(form):
    text = unicodedata.normalize(form, "Đường Nguyễn Hữu Cảnh, ở ĐÂY")
    assert fold(text) == "duong nguyen huu canh, o day"


def test_normalize_drops_punctuation_and_extra_spaces():
    assert normalize("  Vinhomes   Grand-Park (Q.9) ") == "vinhomes grand park q 9"


@pytest.fixture
def index():
    return PhraseIndex(
        {
            "market": ["chợ", "gần chợ"],
            "park": ["công viên"],
            "peace": ["hòa bình"],
            "school": ["gần trường"],
            "university": ["trường đại học", "đại học"],
        }
    )


def test_phrases_match_with_or_without_accents(index):
    assert values(index, "Công Viên") == ["park"]
    assert values(index, "cong vien") == ["park"]
    assert values(index, "công vien") == ["park"]
    assert values(index, unicodedata.normalize("NFD", "công viên")) == ["park"]


def test_wrong_accents_do_not_match(index):
    assert values(index, "cộng viên") == []


def test_tone_mark_position_does_not_matter(index):
    assert values(index, "hoà bình") == values(index, "hòa bình") == ["peace"]


def test_single_accented_word_needs_its_accent(index):
    assert values(index, "chợ") == ["market"]
    assert values(index, "căn hộ cho thuê") == []
    assert values(index, "can ho gan cho") == ["market"]


def test_phrases_respect_word_boundaries(index):
    assert values(index, "công viênx") == []


def test_longest_phrase_wins_over_an_earlier_one(index):
    text = "nhà gần trường đại học, công viên"
    hits = index.find(text)
    assert [text[hit.start : hit.end] for hit in hits] == ["trường đại học", "công viên"]


def test_one_spelling_cannot_have_two_meanings():
    with pytest.raises(ValueError, match="bus"):
        PhraseIndex({"bus": ["bus"], "bus_stop": ["bus"]})


def test_empty_index_finds_nothing():
    assert PhraseIndex({}).find("công viên") == []
