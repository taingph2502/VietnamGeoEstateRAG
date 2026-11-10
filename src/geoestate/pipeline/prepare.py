"""Chép dữ liệu cần dùng từ dự án cũ sang `data/raw`. Không sửa bản gốc."""

import json
import shutil
from pathlib import Path

# Danh sách cho phép, để khóa Google Maps (`link_location`) và liên hệ của người đăng
# (`contact_masked`, `card_html`...) không bao giờ vào dự án này.
LISTING_FIELDS = (
    "listing_code",
    "title",
    "description_text",
    "url",
    "real_estate_type",
    "price",
    "area_m2",
    "price_per_m2",
    "address",
    "district",
    "old_address",
    "latitude",
    "longitude",
    "property_features",
    "project_info",
    "image_urls",
    "posted_date",
    "expiry_date",
)


def prepare(source: Path, target: Path) -> int:
    """Tạo `listings.jsonl`, `amenities.csv`, `routes.csv`; trả về số dòng tin."""
    bronze = source / "data" / "bronze"
    target.mkdir(parents=True, exist_ok=True)
    count = 0
    with (target / "listings.jsonl").open("w", encoding="utf-8", newline="\n") as output:
        for folder in ("ban-can-ho-chung-cu-tp-ho-chi-minh", "ban-nha-dat-tp-ho-chi-minh"):
            with (bronze / folder / "data.jsonl").open(encoding="utf-8") as lines:
                for line in lines:
                    raw = json.loads(line)
                    kept = {name: raw.get(name) for name in LISTING_FIELDS}
                    output.write(json.dumps(kept, ensure_ascii=False) + "\n")
                    count += 1
    shutil.copyfile(bronze / "osm_poi_nodes.csv", target / "amenities.csv")
    shutil.copyfile(source / "data" / "silver" / "listing_poi_routes.csv", target / "routes.csv")
    return count
