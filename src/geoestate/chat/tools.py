"""Hai công cụ của trợ lý và cách viết tin cho LLM đọc."""

import json
from collections.abc import Sequence

from geoestate.domain.catalog import (
    AMENITY_CATEGORIES,
    DIRECTIONS,
    FEATURES,
    FURNISHINGS,
    LEGAL_STATUSES,
    PROPERTY_TYPES,
)
from geoestate.search.detail import ListingDetail
from geoestate.search.listing import FoundListing
from geoestate.search.service import SearchResponse

MAX_RESULTS = 10
MAX_DETAILS = 5
_DESCRIPTION = 1500

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_listings",
            "description": (
                "Tìm tin rao bán bất động sản tại TP.HCM bằng một câu tiếng Việt. Kết quả gồm cách "
                "hệ thống hiểu câu hỏi, điều kiện đã nới và các tin phù hợp."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "Một câu đầy đủ, có dấu, gom mọi yêu cầu còn hiệu lực trong cuộc trò "
                            'chuyện. Ví dụ: "căn hộ 2 phòng ngủ dưới 4 tỷ ở Bình Thạnh gần metro"'
                        ),
                    },
                    "limit": {
                        "type": "integer",
                        "description": f"Số tin cần lấy, từ 1 đến {MAX_RESULTS}, mặc định 5",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_listings",
            "description": (
                "Đọc chi tiết các tin đã hiển thị, để so sánh hoặc trả lời câu hỏi về một tin."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "ids": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "description": f"Mã tin, tối đa {MAX_DETAILS}",
                    }
                },
                "required": ["ids"],
            },
        },
    },
]


class ToolInputError(Exception):
    """Tham số LLM gửi không dùng được; nội dung lỗi được trả lại cho LLM."""


def read_arguments(raw: str) -> dict:
    try:
        arguments = json.loads(raw or "{}")
    except ValueError as error:
        raise ToolInputError("Tham số không phải JSON hợp lệ") from error
    if not isinstance(arguments, dict):
        raise ToolInputError("Tham số phải là một đối tượng JSON")
    return arguments


def search_arguments(arguments: dict) -> tuple[str, int]:
    query = arguments.get("query")
    if not isinstance(query, str) or not query.strip():
        raise ToolInputError("Thiếu `query`")
    try:
        limit = int(arguments.get("limit") or 5)
    except (TypeError, ValueError, OverflowError):
        limit = 5
    return query.strip()[:500], min(max(limit, 1), MAX_RESULTS)


def listing_ids(arguments: dict) -> list[int]:
    ids = arguments.get("ids")
    if not isinstance(ids, list) or not ids:
        raise ToolInputError("Thiếu `ids`")
    # Vài model gửi mã dưới dạng chuỗi.
    texts = [str(i).strip() for i in ids[:MAX_DETAILS]]
    if not all(t.isascii() and t.isdigit() and len(t) <= 18 for t in texts):
        raise ToolInputError("Mã tin phải là số")
    return [int(t) for t in texts]


def summary(listing: FoundListing) -> dict:
    """Bỏ trường trống, để LLM không hiểu "không ghi" thành một giá trị."""
    facts = {
        "id": listing.id,
        "tieu_de": listing.title,
        "loai": PROPERTY_TYPES[listing.property_type].label,
        "gia_ty_dong": listing.price_billion,
        "dien_tich_m2": listing.area_m2,
        "phong_ngu": listing.bedrooms,
        "phong_tam": listing.bathrooms,
        "so_tang": listing.floors,
        "phuong": listing.ward,
        "quan_huyen_cu": listing.former_area,
        "du_an": listing.project,
    }
    return {name: value for name, value in facts.items() if value is not None}


def describe_search(response: SearchResponse) -> dict:
    return {
        "hieu_cau_hoi": [c.label for c in response.conditions],
        "da_noi_dieu_kien": list(response.relaxations),
        "luu_y": list(response.notes),
        "thanh_phan_dang_tat": list(response.degraded),
        "tin": [
            summary(result.listing)
            | {"dung_moi_dieu_kien": result.tier == 0, "giai_thich": result.explanation.text}
            for result in response.results
        ],
    }


def describe_details(details: Sequence[ListingDetail], missing: Sequence[int]) -> dict:
    return {"tin": [_describe(d) for d in details], "ma_khong_ton_tai": list(missing)}


def _describe(detail: ListingDetail) -> dict:
    listing = detail.listing
    extra = {
        "dia_chi": listing.address,
        "phap_ly": listing.legal_status and LEGAL_STATUSES[listing.legal_status].label,
        "noi_that": listing.furnishing and FURNISHINGS[listing.furnishing].label,
        "huong_nha": listing.house_direction and DIRECTIONS[listing.house_direction].label,
        "mat_tien_m": detail.frontage_m,
        "duong_vao_m": detail.road_width_m,
        "tien_nghi_tin_nhac_toi": [FEATURES[code].label for code in listing.features],
        "tien_ich_gan_nhat": {
            AMENITY_CATEGORIES[category].label: {
                "ten": amenity.name or "chưa có tên",
                "km": round(amenity.km, 2),
                "do_theo": "đường đi" if amenity.by_road else "đường chim bay",
            }
            for category, amenity in listing.nearest.items()
        },
        "ngay_dang": listing.posted_on.isoformat(),
        "vi_tri_uoc_luong": "location_imputed" in listing.quality_flags or None,
        "mo_ta": detail.description[:_DESCRIPTION],
    }
    return summary(listing) | {name: value for name, value in extra.items() if value}
