"""Địa danh hành chính của TP.HCM: phường/xã hiện nay, quận/huyện cũ và phường/xã cũ."""

import json
import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from geoestate.domain.text import Word, fold, split_words, words_match


class PlaceKind(StrEnum):
    WARD = "ward"
    FORMER_AREA = "former_area"
    FORMER_WARD = "former_ward"
    COMMON_AREA = "common_area"


@dataclass(frozen=True)
class Place:
    """Một đơn vị hành chính.

    Attributes:
        id: Mã hành chính với phường hiện nay; tên chính thức với đơn vị cũ.
        ward_ids: Các phường hiện nay nằm trên (một phần) địa bàn này. Trống với Huyện Long Điền
            và Huyện Đất Đỏ, vì nguồn chỉ ghi Huyện Long Đất.
        parent: Đơn vị cũ chứa nơi này: quận/huyện của phường cũ, hoặc "Thành phố Thủ Đức" của
            "Quận 2".
    """

    kind: PlaceKind
    id: str
    name: str
    ward_ids: tuple[str, ...]
    parent: str | None = None

    @property
    def level(self) -> str | None:
        """Cấp hành chính đã bỏ dấu: "phuong", "quan", "thanh pho"..."""
        return _split_level(self.name)[0]


# Nguồn chỉ ghi "Thành phố Thủ Đức" cho ba quận nhập lại năm 2021, trong khi người dùng và tin đăng
# vẫn gọi tên quận. Ánh xạ này khớp với địa chỉ của mọi tin ghi Quận 2 hoặc Quận 9.
_THU_DUC_DISTRICTS = {
    "Quận 2": ("Phường An Khánh", "Phường Bình Trưng", "Phường Cát Lái"),
    "Quận 9": (
        "Phường Long Bình",
        "Phường Long Phước",
        "Phường Long Trường",
        "Phường Phước Long",
        "Phường Tăng Nhơn Phú",
    ),
    "Quận Thủ Đức": (
        "Phường Hiệp Bình",
        "Phường Linh Xuân",
        "Phường Tam Bình",
        "Phường Thủ Đức",
    ),
}

# Tên quen gọi không phải đơn vị hành chính của TP.HCM. "Bình Dương" và "Bà Rịa - Vũng Tàu" là hai
# tỉnh cũ; người hỏi nghĩ tới cả tỉnh hơn là một phường cùng tên.
_COMMON_AREAS = {
    "Phú Mỹ Hưng": ("Phường Tân Hưng", "Phường Tân Mỹ"),
    "Bình Dương": (
        "Thành phố Bến Cát",
        "Thành phố Dĩ An",
        "Thành phố Thuận An",
        "Thành phố Thủ Dầu Một",
        "Thành phố Tân Uyên",
        "Huyện Bàu Bàng",
        "Huyện Bắc Tân Uyên",
        "Huyện Dầu Tiếng",
        "Huyện Phú Giáo",
    ),
    "Bà Rịa - Vũng Tàu": (
        "Thành phố Bà Rịa",
        "Thành phố Phú Mỹ",
        "Thành phố Vũng Tàu",
        "Huyện Châu Đức",
        "Huyện Côn Đảo",
        "Huyện Long Đất",
        "Huyện Xuyên Mộc",
    ),
}
# Tên trùng từ thông thường, tỉnh khác hoặc tên cả thành phố: chỉ là địa danh khi có từ chỉ cấp
# hoặc từ chỉ vị trí đứng trước.
_AMBIGUOUS = frozenset(
    {
        "an binh",
        "an hoa",
        "an lac",
        "an phuoc",
        "an tay",
        "ban co",
        "binh an",
        "binh thuan",
        "cau kho",
        "cho lon",
        "cho quan",
        "dinh hoa",
        "hoa binh",
        "hoa loi",
        "long hoa",
        "phu an",
        "phu hoa",
        "phu loi",
        "phu tho",
        "tam binh",
        "tan an",
        "tan tao",
        "thai binh",
        "thanh an",
        "thoi an",
        "vinh hoi",
        "vuon lai",
    }
)
# "ở Sài Gòn" nghĩa là ở TP.HCM, không phải Phường Sài Gòn.
_WHOLE_CITY = frozenset({"sai gon"})
_LOCATION_CUE = re.compile(
    r"\b(?:o|tai|khu|khu vuc|quanh|gan|thuoc|ve|phia|trung tam|dia ban|tru|tranh)\s*$"
)
# Tên đứng sau các từ này là đường, ga, chợ... chứ không phải khu vực.
_NOT_A_PLACE_CUE = re.compile(
    r"\b(?:duong|(?<!nha )pho|hem|cau|cho|ga|metro|benh vien|truong|dai hoc|cong vien"
    r"|sieu thi|san bay|nga tu|nga ba|vong xoay)\s*$"
)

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


@dataclass(frozen=True)
class PlaceHit:
    """Địa danh tìm thấy trong câu. Vị trí tính trên văn bản ở dạng NFC.

    `has_level` cho biết người dùng có viết từ chỉ cấp ("quận", "phường") hay không.
    """

    places: tuple[Place, ...]
    start: int
    end: int
    has_level: bool


_MAX_NAME_WORDS = 6
_NEXT_NUMBER = re.compile(
    r"\s*(?:,|/|và|hoặc|hay|va|hoac)\s*(\d{1,2})(?!\d|[.,]\d)"
    r"(?!\s*(?:đến|tới|-|tỷ|tỉ|ty|tr|m|km|pn|wc|phòng|phong|tầng|tang|lầu|căn)\b)",
    re.IGNORECASE,
)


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
                tuple(
                    ward["code"]
                    for ward in data["wards"]
                    if area["name"] in ward["former_districts"]
                    or ward["name"] in _THU_DUC_DISTRICTS.get(area["name"], ())
                ),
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
        common = [
            Place(
                PlaceKind.COMMON_AREA,
                name,
                name,
                tuple(
                    ward["code"]
                    for ward in data["wards"]
                    if ward["name"] in parts or not set(parts).isdisjoint(ward["former_districts"])
                ),
            )
            for name, parts in _COMMON_AREAS.items()
        ]
        return cls((*wards, *areas, *former_wards, *common))

    def find(self, text: str) -> list["PlaceHit"]:
        """Địa danh trong câu tự do, theo thứ tự xuất hiện; tên dài hơn được ưu tiên."""
        text = unicodedata.normalize("NFC", text)
        words = split_words(text)
        accented = any(word.has_accents for word in words)
        hits: list[PlaceHit] = []
        position = 0
        while position < len(words):
            hit = None
            for end in range(min(position + _MAX_NAME_WORDS, len(words)), position, -1):
                hit = self._hit(text, words[position:end], accented)
                if hit:
                    position = end
                    break
            if hit:
                hits.append(hit)
                hits += self._numbered_list(text, hit)
            else:
                position += 1
        return hits

    def _hit(self, text: str, words: tuple[Word, ...], accented: bool) -> "PlaceHit | None":
        start, end = words[0].start, words[-1].end
        name = text[start:end]
        if re.search(r"[,;:!?()\n]", name) or not (places := self.lookup(name)):
            return None
        level, bare = _split_level(name)
        if level is None:
            before = fold(text[:start])
            key = " ".join(word.folded for word in bare)
            if key in _WHOLE_CITY or _NOT_A_PLACE_CUE.search(before):
                return None
            typed_plain = accented and name.islower() and not any(w.has_accents for w in bare)
            if (key in _AMBIGUOUS or typed_plain) and not _LOCATION_CUE.search(before):
                return None
        return PlaceHit(tuple(places), start, end, level is not None)

    def _numbered_list(self, text: str, hit: "PlaceHit") -> list["PlaceHit"]:
        """Các quận viết tắt sau quận đầu: "quận 1, 3 và 5"."""
        found = []
        if not re.search(r"\d$", text[hit.start : hit.end]):
            return found
        end = hit.end
        while match := _NEXT_NUMBER.match(text, end):
            places = [p for p in self.lookup(f"quận {match[1]}") if p.level == "quan"]
            if not places or hit.places[0].level != "quan":
                break
            found.append(PlaceHit(tuple(places), match.start(1), match.end(1), True))
            end = match.end(1)
        return found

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
