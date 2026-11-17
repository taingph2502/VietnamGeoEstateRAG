"""Danh mục cố định: loại nhà, tiện ích, tiện nghi, pháp lý, nội thất, hướng.

Đây là nơi duy nhất định nghĩa mã, tên hiển thị, từ khóa và ngưỡng "gần". Từ khóa viết có dấu;
luật khớp khi người dùng gõ không dấu nằm ở `text.PhraseIndex`.
"""

from collections.abc import Iterator
from dataclasses import dataclass

from geoestate.domain.text import PhraseHit, PhraseIndex, split_words


@dataclass(frozen=True)
class Option:
    """Một giá trị của danh mục. `source` là cách ghi trong dữ liệu thô, mặc định là `label`."""

    code: str
    label: str
    keywords: tuple[str, ...] = ()
    source: str = ""


@dataclass(frozen=True, kw_only=True)
class AmenityCategory(Option):
    """Nhóm tiện ích. Trong ngưỡng `near_km` (đường đi) thì được coi là "gần"."""

    near_km: float


def _source_key(value: str) -> tuple[str, ...]:
    return tuple(word.key for word in split_words(value))


class Catalog[T: Option]:
    """Tập giá trị của một danh mục, tra theo mã, theo dữ liệu thô hoặc theo văn bản."""

    def __init__(self, *options: T):
        self._by_code = {option.code: option for option in options}
        self._by_source = {_source_key(option.source or option.label): option for option in options}
        if not len(options) == len(self._by_code) == len(self._by_source):
            raise ValueError("Danh mục có mã hoặc giá trị gốc bị trùng")
        self._phrases = PhraseIndex(self.spellings())

    def __iter__(self) -> Iterator[T]:
        return iter(self._by_code.values())

    def __getitem__(self, code: str) -> T:
        return self._by_code[code]

    def __contains__(self, code: object) -> bool:
        return code in self._by_code

    def spellings(self) -> dict[str, tuple[str, ...]]:
        """Mọi cách viết của từng mã, để gộp vài danh mục vào một `PhraseIndex`."""
        return {o.code: (o.label, *o.keywords) for o in self}

    def from_source(self, value: str) -> T | None:
        """Giá trị ứng với đúng cách ghi trong dữ liệu thô, không kể hoa thường và dấu câu."""
        return self._by_source.get(_source_key(value))

    def find(self, text: str) -> list[PhraseHit]:
        """Mọi giá trị được nhắc trong văn bản, kèm vị trí."""
        return self._phrases.find(text)

    def classify(self, text: str) -> T | None:
        """Một giá trị duy nhất cho văn bản; nhắc nhiều giá trị thì lấy cái khai báo trước."""
        mentioned = {hit.value for hit in self.find(text)}
        return next((option for option in self if option.code in mentioned), None)


PROPERTY_TYPES = Catalog(
    Option("apartment", "Căn hộ chung cư", ("căn hộ", "chung cư", "apartment")),
    Option("house", "Nhà riêng", ("nhà hẻm", "nhà trong hẻm", "nhà ngõ")),
    Option("street_house", "Nhà mặt phố", ("nhà mặt tiền", "nhà mặt đường")),
    Option(
        "villa",
        "Nhà biệt thự, liền kề",
        ("biệt thự", "nhà biệt thự", "liền kề", "nhà liền kề", "villa"),
    ),
    Option(
        "shophouse",
        "Shophouse, nhà phố thương mại",
        ("shophouse", "shop house", "nhà phố thương mại"),
    ),
)

# Cách gọi chung cho vài loại nhà. "nhà" đứng một mình chỉ dùng khi không có loại cụ thể.
PROPERTY_GROUPS = {
    "nhà phố": ("house", "street_house"),
    "nhà đất": ("house", "street_house", "villa", "shophouse"),
    "nhà": ("house", "street_house", "villa", "shophouse"),
}

AMENITY_CATEGORIES = Catalog(
    AmenityCategory(
        "metro",
        "Ga metro",
        ("metro", "tàu điện", "ga tàu điện"),
        source="metro",
        near_km=1.5,
    ),
    AmenityCategory(
        "bus_stop",
        "Trạm xe buýt",
        ("xe buýt", "xe bus", "trạm bus", "bus"),
        source="bus_stop",
        near_km=0.5,
    ),
    AmenityCategory(
        "school",
        "Trường học",
        (
            "gần trường",
            "gần trường học",
            "trường mầm non",
            "trường mẫu giáo",
            "trường tiểu học",
            "trường cấp 1",
        )
        + ("trường cấp 2", "trường cấp 3", "trường trung học", "trường quốc tế"),
        source="school",
        near_km=2,
    ),
    AmenityCategory(
        "university",
        "Đại học, cao đẳng",
        ("đại học", "cao đẳng", "trường đại học", "trường cao đẳng"),
        source="college_university",
        near_km=3,
    ),
    AmenityCategory(
        "hospital",
        "Bệnh viện/phòng khám",
        ("bệnh viện", "phòng khám"),
        source="hospital",
        near_km=3,
    ),
    AmenityCategory(
        "mall",
        "Trung tâm thương mại",
        ("tttm", "trung tâm mua sắm"),
        source="mall",
        near_km=3,
    ),
    AmenityCategory("supermarket", "Siêu thị", source="supermarket", near_km=1.5),
    # "cho" không dấu là từ khác, nên khai báo thêm các cụm đủ rõ khi gõ không dấu.
    AmenityCategory(
        "market",
        "Chợ",
        ("gần chợ", "sát chợ", "cạnh chợ", "cách chợ", "đi chợ", "chợ dân sinh"),
        source="market",
        near_km=1.5,
    ),
    AmenityCategory("park", "Công viên", source="park", near_km=1.5),
)

FEATURES = Catalog(
    Option("pool", "Hồ bơi", ("bể bơi",)),
    Option("gym", "Phòng gym", ("gym", "phòng tập")),
    Option("internal_park", "Công viên nội khu", ("khuôn viên cây xanh",)),
    Option("bbq", "Khu nướng BBQ", ("bbq", "khu nướng")),
    Option("playground", "Khu vui chơi trẻ em", ("sân chơi trẻ em",)),
    Option(
        "sports_court",
        "Sân thể thao",
        ("sân tennis", "sân pickleball", "sân bóng rổ", "sân cầu lông"),
    ),
    Option(
        "security",
        "An ninh 24/7",
        ("an ninh 24h", "an ninh 24/24", "bảo vệ 24/7", "bảo vệ 24h", "bảo vệ 24/24"),
    ),
    Option("reception", "Lễ tân"),
    Option("elevator", "Thang máy"),
    Option("parking", "Chỗ đậu xe", ("bãi đậu xe", "bãi đỗ xe", "chỗ đỗ xe", "hầm xe")),
    Option("garage", "Gara", ("garage", "ga ra")),
    Option("balcony", "Ban công", ("lô gia", "logia")),
    Option("garden", "Sân vườn", ("có vườn",)),
    Option("terrace", "Sân thượng"),
    Option("river_view", "View sông", ("hướng sông", "nhìn ra sông")),
    Option("park_view", "View công viên", ("view cây xanh",)),
    Option("city_view", "View thành phố", ("city view",)),
)

# Thứ tự là thứ tự ưu tiên của `classify`: "Đang chờ sổ, HĐMB" là đang chờ sổ.
LEGAL_STATUSES = Catalog(
    Option("pending", "Đang chờ sổ", ("chờ sổ", "đang làm sổ", "chờ ra sổ")),
    Option("shared", "Sổ chung", ("sử dụng chung", "sổ hồng chung", "sdc")),
    Option("deed", "Sổ đỏ/sổ hồng", ("sổ", "sổ đỏ", "sổ hồng", "có sổ", "sẵn sổ", "shr")),
    Option("contract", "Hợp đồng mua bán", ("hđmb", "hdmb")),
)

FURNISHINGS = Catalog(
    Option("premium", "Nội thất cao cấp", ("cao cấp",)),
    Option(
        "none",
        "Không nội thất",
        ("không có nội thất", "thô", "nhà thô", "giao thô", "nhà trống", "trống"),
    ),
    Option("basic", "Nội thất cơ bản", ("cơ bản", "ntcb")),
    Option("full", "Đầy đủ nội thất", ("đầy đủ", "nội thất đầy đủ", "full", "full nội thất")),
)

DIRECTIONS = Catalog(
    *(
        Option(code, label, (f"hướng {label}",))
        for code, label in {
            "east": "Đông",
            "west": "Tây",
            "south": "Nam",
            "north": "Bắc",
            "southeast": "Đông Nam",
            "northeast": "Đông Bắc",
            "southwest": "Tây Nam",
            "northwest": "Tây Bắc",
        }.items()
    )
)
