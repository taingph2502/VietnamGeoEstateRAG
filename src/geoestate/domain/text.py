"""Chuẩn hóa và so khớp tiếng Việt.

Người dùng gõ có dấu, không dấu hoặc lẫn lộn, nên việc so khớp theo một luật chung cho từng từ:
từ gõ có dấu phải đúng dấu, từ gõ không dấu khớp với mọi cách bỏ dấu.
"""

import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache

# Năm dấu thanh. Dấu mũ, móc và trăng thuộc về chữ cái (â, ơ, ă) nên không nằm ở đây.
_TONES = frozenset("\u0300\u0301\u0303\u0309\u0323")
_WORD = re.compile(r"[^\W_]+")


def fold(text: str) -> str:
    """Chữ thường, bỏ mọi dấu: "Đường Nguyễn Huệ" -> "duong nguyen hue"."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c)).replace("đ", "d")


def normalize(text: str) -> str:
    """Dạng so sánh của tên: bỏ dấu, bỏ dấu câu, gộp khoảng trắng."""
    return " ".join(_WORD.findall(fold(text)))


def _accent_key(word: str) -> str:
    """Dạng giữ dấu nhưng không phụ thuộc vị trí đặt dấu thanh: "hoà" và "hòa" như nhau."""
    decomposed = unicodedata.normalize("NFD", word.lower())
    letters = "".join(c for c in decomposed if c not in _TONES)
    return letters + "".join(c for c in decomposed if c in _TONES)


@lru_cache(maxsize=65_536)
def _word_forms(word: str) -> tuple[str, str]:
    """Hai dạng của một từ. Từ lặp lại rất nhiều nên cache giúp đọc tin nhanh hơn hẳn."""
    return _accent_key(word), fold(word)


@dataclass(frozen=True)
class Word:
    """Một từ trong văn bản. `start`, `end` là vị trí trên văn bản ở dạng NFC."""

    key: str
    folded: str
    start: int
    end: int

    @property
    def has_accents(self) -> bool:
        return self.key != self.folded

    def matches(self, name_word: "Word") -> bool:
        """Từ người dùng gõ có thể là từ `name_word` của một tên chuẩn hay không."""
        if self.has_accents:
            return self.key == name_word.key
        return self.folded == name_word.folded


def split_words(text: str) -> tuple[Word, ...]:
    text = unicodedata.normalize("NFC", text)
    return tuple(Word(*_word_forms(m.group()), m.start(), m.end()) for m in _WORD.finditer(text))


def words_match(typed: Sequence[Word], name: Sequence[Word]) -> bool:
    return len(typed) == len(name) and all(t.matches(n) for t, n in zip(typed, name, strict=True))


@dataclass(frozen=True)
class PhraseHit:
    """Cụm từ tìm thấy: mã của nó và vị trí trên văn bản ở dạng NFC."""

    value: str
    start: int
    end: int


class PhraseIndex:
    """Tìm các cụm từ đã khai báo trong văn bản tự do, theo ranh giới từ."""

    def __init__(self, phrases: Mapping[str, Iterable[str]], *, within_clause: bool = False):
        """`phrases` ánh xạ mỗi mã tới các cách viết có dấu của nó.

        `within_clause`: cụm không được vắt qua dấu phẩy, vì "gần công viên, Tân Phú" là hai ý.

        Raises:
            ValueError: Một cách viết (sau khi bỏ dấu) thuộc về hai mã.
        """
        self._within_clause = within_clause
        self._phrases: dict[tuple[str, ...], tuple[str, list[tuple[Word, ...]]]] = {}
        for value, spellings in phrases.items():
            for spelling in spellings:
                words = split_words(spelling)
                key = tuple(word.folded for word in words)
                owner, variants = self._phrases.setdefault(key, (value, []))
                if owner != value:
                    raise ValueError(f"'{spelling}' thuộc cả '{owner}' và '{value}'")
                variants.append(words)
        self._longest = max(map(len, self._phrases), default=0)

    def find(self, text: str) -> list[PhraseHit]:
        """Các cụm không chồng nhau, theo thứ tự xuất hiện. Cụm nhiều từ hơn được ưu tiên.

        Cụm chỉ có một từ và có dấu ("chợ", "sổ") phải được gõ đủ dấu, vì dạng không dấu
        thường là một từ khác ("cho", "so").
        """
        text = unicodedata.normalize("NFC", text)
        words = split_words(text)
        found: list[tuple[int, int, str]] = []
        for start in range(len(words)):
            for length in range(1, min(self._longest, len(words) - start) + 1):
                typed = words[start : start + length]
                if self._within_clause and re.search(
                    r"[,;|]", text[typed[0].start : typed[-1].end]
                ):
                    break
                entry = self._phrases.get(tuple(word.folded for word in typed))
                if entry and any(self._is_hit(typed, variant) for variant in entry[1]):
                    found.append((start, length, entry[0]))

        taken: set[int] = set()
        hits = []
        for start, length, value in sorted(found, key=lambda item: (-item[1], item[0])):
            positions = range(start, start + length)
            if taken.isdisjoint(positions):
                taken.update(positions)
                hits.append(PhraseHit(value, words[start].start, words[positions[-1]].end))
        return sorted(hits, key=lambda hit: hit.start)

    @staticmethod
    def _is_hit(typed: Sequence[Word], phrase: Sequence[Word]) -> bool:
        if len(phrase) == 1:
            return typed[0].key == phrase[0].key
        return words_match(typed, phrase)
