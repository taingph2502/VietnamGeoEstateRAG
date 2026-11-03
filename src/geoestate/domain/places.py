"""Địa danh hành chính của TP.HCM: phường/xã hiện nay, quận/huyện cũ và phường/xã cũ."""

import json
import re
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from geoestate.domain.text import Word, split_words, words_match


class PlaceKind(StrEnum):
    WARD = "ward"
    FORMER_AREA = "former_area"
    FORMER_WARD = "former_ward"


@dataclass(frozen=True)
class Place:
    """Một đơn vị hành chính.

    Attributes:
        id: Mã hành chính với phường hiện nay; tên chính thức với đơn vị cũ.
        ward_ids: Các phường hiện nay nằm trên (một phần) địa bàn này. Trống với quận/huyện đã
            nhập vào đơn vị khác trước 2025 (Quận 2, Quận 9...), vì nguồn không ghi chi tiết.
        parent: Đơn vị cũ chứa nơi này: quận/huyện của phường cũ, hoặc "Thành phố Thủ Đức" của
            "Quận 2".
    """

    kind: PlaceKind
    id: str
    name: str
    ward_ids: tuple[str, ...]
    parent: str | None = None


_WARD_KINDS = frozenset({PlaceKind.WARD, PlaceKind.FORMER_WARD})
_AREA_KINDS = frozenset({PlaceKind.FORMER_AREA})

# Từ chỉ cấp hành chính (đã bỏ dấu) -> dạng chuẩn. Thứ tự: dạng dài trước dạng viết tắt.
_LEVELS = {
    "dac khu": "dac khu",
    "thanh pho": "thanh pho",
    "thi xa": "thi xa",
    "thi tran": "thi tran",
    "phuong": "phuong",
    "quan": "quan",
    "huyen": "huyen",
    "xa": "xa",
    "tp": "thanh pho",
    "tx": "thi xa",
    "tt": "thi tran",
    "p": "phuong",
    "q": "quan",
    "h": "huyen",
}
_AREA_LEVELS = frozenset({"quan", "huyen", "thi xa", "thanh pho"})
_GLUED_NUMBER = re.compile(r"\b([pq])(\d+)\b", re.IGNORECASE)  # "Q7", "p14"


def _split_level(name: str) -> tuple[str | None, tuple[Word, ...]]:
    """Tách từ chỉ cấp khỏi tên: "Q.02" -> ("quan", "2"); "Bến Thành" -> (None, "Bến Thành")."""
    text = _GLUED_NUMBER.sub(r"\1 \2", name)
    words = split_words(re.sub(r"\b0+(?=\d)", "", text))
    for spelling, level in _LEVELS.items():
        length = spelling.count(" ") + 1
        prefix = " ".join(word.folded for word in words[:length])
        if prefix == spelling and len(words) > length:
            return level, words[length:]
    return None, words


class PlaceDirectory:
    """Tra địa danh theo tên người dùng gõ."""

    def __init__(self, places: tuple[Place, ...]):
        self.places = places
        self._by_name: dict[tuple[str, ...], list[tuple[str | None, tuple[Word, ...], Place]]] = {}
        for place in places:
            level, words = _split_level(place.name)
            key = tuple(word.folded for word in words)
            self._by_name.setdefault(key, []).append((level, words, place))

    @classmethod
    def load(cls, path: Path) -> "PlaceDirectory":
        """Đọc từ `data/reference/hcmc_wards.json`."""
        data = json.loads(path.read_text(encoding="utf-8"))
        wards = [
            Place(PlaceKind.WARD, item["code"], item["name"], (item["code"],))
            for item in data["wards"]
        ]
        areas = [
            Place(
                PlaceKind.FORMER_AREA,
                area["name"],
                area["name"],
                tuple(w["code"] for w in data["wards"] if area["name"] in w["former_districts"]),
                area["same_as"],
            )
            for area in data["former_districts"]
        ]

        successors: dict[tuple[str, str], list[str]] = {}
        for item in data["wards"]:
            for former in item["former_wards"]:
                if former["ward"]:
                    key = (former["ward"], former["district"])
                    successors.setdefault(key, []).append(item["code"])
        ward_names = {ward.id: _split_level(ward.name)[1] for ward in wards}
        former_wards = [
            Place(PlaceKind.FORMER_WARD, f"{name}, {area}", name, tuple(ward_ids), area)
            for (name, area), ward_ids in successors.items()
            # Phường cũ nằm trọn trong phường mới cùng tên thì không thêm thông tin gì.
            if len(ward_ids) > 1 or not words_match(_split_level(name)[1], ward_names[ward_ids[0]])
        ]
        return cls((*wards, *areas, *former_wards))

    def lookup(self, name: str) -> list[Place]:
        """Mọi nơi mang tên này: phường hiện nay trước, rồi quận/huyện cũ, rồi phường cũ.

        Tên có từ chỉ cấp chỉ khớp đúng cấp đó ("quận Bình Thạnh" không ra phường Bình Thạnh).
        Tên không có từ chỉ cấp có thể ra nhiều nơi; nơi gọi quyết định cách dùng. Số đứng một
        mình ("3") không được coi là địa danh.
        """
        level, words = _split_level(name)
        if level is None and len(words) == 1 and words[0].folded.isdigit():
            return []
        found = [
            (place_level, place_words, place)
            for place_level, place_words, place in self._by_name.get(
                tuple(word.folded for word in words), []
            )
            if words_match(words, place_words)
        ]
        if level:
            kinds = _AREA_KINDS if level in _AREA_LEVELS else _WARD_KINDS
            found = [item for item in found if item[2].kind in kinds]
            found = [item for item in found if item[0] == level] or found
        # Đã gõ có dấu thì từ không dấu cũng là chủ ý: "xã Thanh An" khác "Xã Thạnh An".
        if any(word.has_accents for word in split_words(name)):
            typed = [word.key for word in words]
            found = [item for item in found if [w.key for w in item[1]] == typed] or found
        return [place for _, _, place in found]
