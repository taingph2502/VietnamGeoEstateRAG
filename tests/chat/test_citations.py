import pytest

from geoestate.chat.citations import CitationFilter

KNOWN = {46376242, 90000001}


def run(text, size):
    citations = CitationFilter(KNOWN)
    parts = [citations.feed(text[i : i + size]) for i in range(0, len(text), size)]
    return "".join(parts) + citations.flush(), citations


@pytest.mark.parametrize("size", [1, 3, 7, 1000])
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Xem [tin:46376242] nhé.", "Xem [tin:46376242] nhé."),
        ("Xem [tin:11111111] nhé.", "Xem  nhé."),
        ("Hai tin [tin: 46376242, 90000001].", "Hai tin [tin:46376242] [tin:90000001]."),
        ("Lẫn lộn [Tin:46376242, 22222222]", "Lẫn lộn [tin:46376242]"),
        ("Kiểu khác 【tin:46376242】", "Kiểu khác [tin:46376242]"),
        ("**Mã 46376242**: đẹp", "**Mã [tin:46376242]**: đẹp"),
        ("Mã 12345678 không có", "Mã  không có"),
        ("Giá 12.345.678 đồng, năm 2026", "Giá 12.345.678 đồng, năm 2026"),
        ("Gọi 0912345678", "Gọi 0912345678"),
        ("Xem [tại đây](https://la.vn/a?x=1) nhé", "Xem tại đây nhé"),
        ("[tin:46376242](https://la.vn/pr46376242)", "[tin:46376242]"),
        ("Ảnh ![x](http://la.vn/a.png) hết", "Ảnh x hết"),
        ("Vào https://la.vn/pr46376242 xem", "Vào  xem"),
        ("Ngoặc [ghi chú] và [ mở", "Ngoặc [ghi chú] và [ mở"),
    ],
)
def test_only_known_listings_get_through(text, expected, size):
    assert run(text, size)[0] == expected


def test_what_was_cited_and_dropped_is_remembered():
    _, citations = run("[tin:46376242] [tin:46376242] [tin:11111111]", 4)
    assert citations.cited == [46376242]
    assert citations.dropped == [11111111]


def test_a_number_the_user_typed_can_be_repeated_but_not_cited():
    citations = CitationFilter(KNOWN, asked={99999999})
    text = citations.feed("Không thấy tin 99999999, [tin:99999999] ") + citations.flush()
    assert text == "Không thấy tin 99999999, 99999999 "
    assert (citations.cited, citations.dropped) == ([], [])


def test_text_flows_word_by_word():
    citations = CitationFilter(KNOWN)
    assert citations.feed("Có ba ") == "Có ba "
    assert citations.feed("tin [tin:463") == "tin "
    assert citations.feed("76242] rất") == "[tin:46376242] "
    assert citations.flush() == "rất"
