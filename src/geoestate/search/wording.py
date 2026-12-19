"""Đưa các cách nói khác nhau về một dạng trước khi đọc điều kiện.

Mọi phép đổi giữ nguyên độ dài, để vị trí trên câu gốc và câu đã đổi trùng nhau.
"""

import re

from geoestate.domain.text import fold

# Thay cho các từ chê, né, khỏi... Không thể nhận chúng ở dạng bỏ dấu: "sợ" giống "số",
# "bỏ" giống "bộ".
DISLIKE = "¬"

_DISLIKES = re.compile(
    r"\b(?:né|chê|ghét|sợ|ngại|ngán|kỵ|kị|kiêng|cấm|khỏi|tránh|dị ứng(?: với)?|loại bỏ|gạt|gạch"
    r"|chừa|chả(?=\s+(?:thích|muốn|ham|mê|khoái|hợp|lấy|mua|chịu|cần))"
    r"|bỏ(?: qua)?(?!\s+(?:ra|tiền|vốn|túi)\b))(?!\w)",
    re.IGNORECASE,
)
# Câu không dấu: chỉ nhận khi từ đứng sau cho thấy đây là lời từ chối.
_PLAIN_DISLIKES = re.compile(
    r"\b(?:ne|che|ghet|so|ngai|khoi|bo qua|loai bo)"
    r"(?=\s+(?:gan|o gan|lay|gioi thieu|cho\b(?!\s+(?:minh|em|con|toi))|chung cu|can ho|biet thu"
    r"|shophouse|nha mat|mat tien|tram|benh vien|truong))"
)

_DIGITS = {
    "mot": 1,
    "hai": 2,
    "ba": 3,
    "bon": 4,
    "nam": 5,
    "lam": 5,
    "nham": 5,
    "sau": 6,
    "bay": 7,
    "tam": 8,
    "chin": 9,
}
_DIGIT = r"(?:mot|hai|ba|bon|nam|sau|bay|tam|chin)"
_WORD_NUMBER = (
    rf"(?:(?:{_DIGIT}\s+)?tram(?:\s+{_DIGIT}\s+(?:muoi|chuc))?"
    rf"|(?:(?:{_DIGIT}|\d)\s+)?(?:muoi|chuc)(?:\s+(?:{_DIGIT}|lam|nham))?|{_DIGIT})"
)
_UNIT = (
    r"(?:phong|pn|ngu|wc|toilet|nha ve sinh|ve sinh|ty|ti|toi|trieu|met|m2|m²|km|cay so|cay|tang)"
    r"(?!\w)"
)
_NUMBERS = re.compile(
    rf"(?<![\w.,]){_WORD_NUMBER}(?=\s*{_UNIT}"
    rf"|\s*(?:den|toi|-|–|hoac|hay)\s*(?:{_WORD_NUMBER}|\d+(?:[.,]\d+)?)\s*{_UNIT})"
)

_ORDINALS = {"nhất": 1, "một": 1, "hai": 2, "nhì": 2, "ba": 3, "bốn": 4, "tư": 4, "năm": 5}
_ORDINALS |= {"sáu": 6, "bảy": 7, "bẩy": 7, "tám": 8, "chín": 9}
_ORDINALS |= {"mười một": 11, "mười hai": 12, "mười": 10}
_DISTRICT = re.compile(rf"(?<=\bquận )(?:{'|'.join(_ORDINALS)})(?!\w)", re.IGNORECASE)
# "quan tam", "quan ba" không dấu còn có nghĩa khác nên không nhận.
_PLAIN_ORDINALS = {"nhat": 1, "mot": 1, "hai": 2, "bon": 4, "bay": 7, "chin": 9}
_PLAIN_ORDINALS |= {"muoi mot": 11, "muoi hai": 12, "muoi": 10}
_PLAIN_DISTRICT = re.compile(rf"(?<=\bquan )(?:{'|'.join(_PLAIN_ORDINALS)})(?!\w)")

_PLAIN_HOUSE = re.compile(r"\bnha\b(?=\s*[^\s,.!?])")
_PLAIN_MARKET = re.compile(
    rf"(\b(?:gan|sat|canh|ngay|xa|quanh|ben|cach|toi|di)|{DISLIKE}+)(\s+)cho\b"
    r"(?!\s+(?:minh|em|con|toi|be|ba me|bo me|gia dinh|vo|chong|tien|de|nguoi))"
)


def aligned_fold(text: str) -> str:
    """Bỏ dấu nhưng giữ nguyên độ dài, để vị trí trên hai chuỗi trùng nhau."""
    return "".join((fold(c) or " ")[0] for c in text)


def _word_value(words: str) -> int:
    total, last = 0, None
    for word in words.split():
        if word == "tram":
            total, last = 100 * (last or 1), None
        elif word in ("muoi", "chuc"):
            total, last = total + 10 * (last or 1), None
        else:
            last = int(word) if word.isdigit() else _DIGITS[word]
    return total + (last or 0)


def _put(text: str, start: int, end: int, value: str) -> str:
    return text[:start] + value.rjust(end - start) + text[end:]


def standardize(text: str) -> str:
    """Đổi lời chê, số viết bằng chữ và tiếng lóng về dạng mà các luật đọc được."""
    is_plain = text.isascii()
    if is_plain:
        text = _PLAIN_DISLIKES.sub(lambda m: DISLIKE * len(m[0]), text)
        text = _PLAIN_DISTRICT.sub(lambda m: str(_PLAIN_ORDINALS[m[0]]).rjust(len(m[0])), text)
    text = _DISLIKES.sub(lambda m: DISLIKE * len(m[0]), text)
    # Bỏ dấu thì "nhưng" lẫn với "những", mà "không thích nhưng..." là hai vế khác nhau.
    text = re.sub(r"\bnhưng\b", ",    ", text, flags=re.IGNORECASE)
    text = _DISTRICT.sub(lambda m: str(_ORDINALS[m[0].lower()]).rjust(len(m[0])), text)
    text = re.sub(r"(?<=\d)(\s*)tỏi\b", r"\1tỷ ", text, flags=re.IGNORECASE)
    text = re.sub(r"(?<!\d)(?<!\d )\btỷ rưỡi\b", _half_billion, text, flags=re.IGNORECASE)
    for match in list(_NUMBERS.finditer(aligned_fold(text))):
        text = _put(text, *match.span(), str(_word_value(match[0])))
    text = re.sub(
        r"(?<=\d)(\s*)cây(\s+số)?\b", lambda m: f"{m[1]}km".ljust(len(m[0])), text, flags=re.I
    )
    if is_plain:
        text = re.sub(r"(?<=\d)(\s*)cay so\b", r"\1km    ", text)
    return text


def accent_common_words(text: str) -> str:
    """Thêm dấu cho "nha" và "cho" (chợ) trong câu gõ không dấu, khi ngữ cảnh đủ rõ."""
    return _PLAIN_MARKET.sub(r"\1\2chợ", _PLAIN_HOUSE.sub("nhà", text))


def _half_billion(match: re.Match) -> str:
    """ "hơn tỷ rưỡi" là 1,5 tỷ; "hai tỷ rưỡi" giữ nguyên để đọc cùng số đứng trước."""
    before = aligned_fold(match.string[: match.start()])
    return match[0] if re.search(rf"{_DIGIT}\s*$|muoi\s*$", before) else "1.5 tỷ  "
