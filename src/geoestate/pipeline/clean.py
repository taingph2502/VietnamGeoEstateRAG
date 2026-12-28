"""Bước 1: đọc tin thô thành bản ghi có kiểu, theo danh mục cố định."""

import json
import re
from collections import defaultdict
from collections.abc import Iterable
from datetime import date, datetime
from pathlib import Path

from geoestate.domain.catalog import (
    DIRECTIONS,
    FEATURES,
    FURNISHINGS,
    LEGAL_STATUSES,
    PROPERTY_TYPES,
)
from geoestate.domain.text import split_words
from geoestate.pipeline.models import Flag, Listing, PipelineError, Project

# Dưới mức này (triệu đồng/m²) thì giá phải được `price_per_m2` xác nhận mới giữ lại.
LOW_UNIT_PRICE = 10.0
# Hai tin cùng địa chỉ, diện tích, giá, số phòng ngủ là đăng lại khi trùng từ mức này.
REPOST_SIMILARITY = 0.3

_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_THOUSANDS = re.compile(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?")
_CONTACT_LABEL = r"(?:\b(?:lh|liên hệ|sđt|đt|điện thoại|call|zalo|hotline)\b[\s:./-]*)*"
_PHONE = re.compile(
    _CONTACT_LABEL + r"(?<![\d.,])(?:\+?84|0)[\s.-]?\d(?:[\s.-]?[\d*]){7,9}(?![\d*])",
    re.IGNORECASE,
)
_NEGATION = re.compile(r"\b(?:không|chưa)(?:\s+có)?\s*$", re.IGNORECASE)
_STREET = re.compile(r"(?:Đường|Phố)\s+(.+)")
# Ảnh trên web, hoặc ảnh minh họa của tin mẫu nằm sẵn trong web/public/mau.
_IMAGE_URL = re.compile(r"https?://.+|/mau/[\w-]+\.webp")


def parse_number(text: str | None) -> float | None:
    """Số đầu tiên trong chuỗi, theo cách viết Việt Nam: "1.400 m²" -> 1400, "9,5" -> 9.5."""
    match = _NUMBER.search(text or "")
    if not match:
        return None
    digits = match.group()
    if _THOUSANDS.fullmatch(digits):
        digits = digits.replace(".", "")
    try:
        return float(digits.replace(",", "."))
    except ValueError:
        return None


def parse_price(text: str | None, area_m2: float | None) -> float | None:
    """Giá theo tỷ đồng: "8,2 tỷ", "980 triệu", "49 triệu/m²"."""
    value = parse_number(text)
    unit = (text or "").lower()
    if value is None:
        return None
    if "/m" in unit:
        per_m2 = parse_unit_price(text)
        return round(per_m2 * area_m2 / 1000, 4) if per_m2 and area_m2 else None
    if "tỷ" in unit:
        return value
    if "triệu" in unit:
        return round(value / 1000, 4)
    return None


def parse_unit_price(text: str | None) -> float | None:
    """Đơn giá theo triệu đồng/m²: "86,96 tr/m²", "1,05 tỷ/m²"."""
    value = parse_number(text)
    return value * 1000 if value and "tỷ" in (text or "").lower() else value


def check_price(price: float | None, area_m2: float | None, unit_price: float | None) -> bool:
    """Giá có đáng tin không: đơn giá quá thấp phải khớp với đơn giá ghi trong tin."""
    if price is None or not area_m2:
        return True
    computed = price * 1000 / area_m2
    if computed >= LOW_UNIT_PRICE:
        return True
    return unit_price is not None and abs(computed - unit_price) <= 0.05 * unit_price


def remove_phones(text: str) -> str:
    """Xóa số điện thoại (kể cả số đã che một phần) cùng chữ "LH", "Zalo"... đứng ngay trước."""
    text = re.sub(r"[ \t]{2,}", " ", _PHONE.sub("", text))
    return re.sub(r"\bLH\W*$", "", text).strip(" -–,|")


def find_features(text: str) -> list[str]:
    """Tiện nghi được nhắc tới, bỏ qua dạng phủ định ("không có thang máy")."""
    return sorted(
        {hit.value for hit in FEATURES.find(text) if not _NEGATION.search(text[: hit.start])}
    )


def _json(text: str | None, default: dict | list) -> dict | list:
    return json.loads(text) if text else default


def _date(text: str | None) -> date | None:
    return datetime.strptime(text, "%d/%m/%Y").date() if text else None


def _integer(text: str | None) -> int | None:
    value = parse_number(text)
    return None if value is None else int(value)


def _code(option) -> str | None:
    return option.code if option else None


def parse_listing(raw: dict) -> Listing:
    """Đọc một tin thô.

    Giá lấy từ bảng đặc điểm ("Khoảng giá"). Trường `price` bị trình thu thập cũ đọc nhầm từ
    tiêu đề ở vài trăm tin ("Giảm 1 tỷ!" thành giá 1 tỷ), nên chỉ dùng khi không có bảng.
    """
    details = _json(raw["property_features"], {})
    property_type = PROPERTY_TYPES.from_source(raw["real_estate_type"])
    if property_type is None:
        raise PipelineError(f"Tin {raw['listing_code']}: loại nhà ngoài danh mục")

    title = remove_phones(" ".join(raw["title"].split()))
    description = remove_phones(raw["description_text"].replace("\r\n", "\n"))
    area_m2 = parse_number(raw["area_m2"])
    price = parse_price(details.get("Khoảng giá") or raw["price"], area_m2)
    flags = []
    if not check_price(price, area_m2, parse_unit_price(raw["price_per_m2"])):
        price = None
        flags.append(Flag.PRICE_SUSPICIOUS)

    project = _json(raw["project_info"], {})
    streets = [m[1] for part in raw["address"].split(",") if (m := _STREET.match(part.strip()))]
    latitude, longitude = raw["latitude"], raw["longitude"]
    return Listing(
        id=int(raw["listing_code"]),
        title=title,
        description=description,
        source_url=raw["url"],
        property_type=property_type.code,
        price_billion=price,
        area_m2=area_m2,
        bedrooms=_integer(details.get("Số phòng ngủ")),
        bathrooms=_integer(details.get("Số phòng tắm, vệ sinh")),
        floors=_integer(details.get("Số tầng")),
        frontage_m=parse_number(details.get("Mặt tiền")),
        road_width_m=parse_number(details.get("Đường vào")),
        legal_status=_code(LEGAL_STATUSES.classify(details.get("Pháp lý", ""))),
        furnishing=_code(FURNISHINGS.classify(details.get("Nội thất", ""))),
        house_direction=_code(DIRECTIONS.from_source(details.get("Hướng nhà", ""))),
        balcony_direction=_code(DIRECTIONS.from_source(details.get("Hướng ban công", ""))),
        features=find_features(f"{title}\n{description}"),
        address=re.sub(r"\s+,", ",", raw["address"]).strip(),
        stated_ward=raw["district"] or "",
        stated_area=(raw["old_address"] or "").strip("()").split(",")[0],
        street_name=" ".join(streets[-1].split()) if streets else None,
        project=(
            Project(project["project_name"].strip(), project["project_link"])
            if project.get("project_name")
            else None
        ),
        location=(float(latitude), float(longitude)) if latitude and longitude else None,
        image_urls=[
            url for url in dict.fromkeys(_json(raw["image_urls"], [])) if _IMAGE_URL.fullmatch(url)
        ],
        posted_on=_date(raw["posted_date"]),
        expires_on=_date(raw["expiry_date"]),
        flags=flags,
    )


def mark_reposts(listings: Iterable[Listing]) -> None:
    """Gán `duplicate_of` cho tin đăng lại; tin đại diện là tin mới nhất."""
    groups = defaultdict(list)
    for listing in listings:
        if listing.price_billion and listing.area_m2:
            key = (listing.address, listing.area_m2, listing.price_billion, listing.bedrooms)
            groups[key].append(listing)
    for group in groups.values():
        if len(group) == 1:
            continue
        group.sort(key=lambda item: (item.posted_on, item.id), reverse=True)
        kept: list[tuple[Listing, set[str]]] = []
        for listing in group:
            words = {w.folded for w in split_words(f"{listing.title} {listing.description}")}
            for original, original_words in kept:
                if len(words & original_words) >= REPOST_SIMILARITY * len(words | original_words):
                    listing.duplicate_of = original.id
                    break
            else:
                kept.append((listing, words))


def clean(path: Path) -> list[Listing]:
    """Đọc `listings.jsonl`; mã tin lặp lại thì giữ dòng đầu. Kết quả xếp theo mã tin."""
    listings: dict[int, Listing] = {}
    with path.open(encoding="utf-8") as lines:
        for line in lines:
            listing = parse_listing(json.loads(line))
            listings.setdefault(listing.id, listing)
    ordered = [listings[i] for i in sorted(listings)]
    mark_reposts(ordered)
    return ordered
