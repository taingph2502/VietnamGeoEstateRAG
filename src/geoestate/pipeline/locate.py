"""Bước 2: kiểm tra tọa độ, xác định phường và quận cũ, gom cụm vị trí."""

import math
from collections import defaultdict
from collections.abc import Iterable, Mapping

from geoestate.domain.boundaries import TOLERANCE_M, Point, WardBoundaries, distance_km
from geoestate.domain.places import Place, PlaceDirectory, PlaceKind
from geoestate.pipeline.models import Flag, Listing, PipelineError

# Tọa độ cách phường ghi trong địa chỉ từ mức này trở lên thì tin địa chỉ hơn tọa độ.
CONFLICT_M = 2000.0
CLUSTER_KM = 0.15


def _stated(directory: PlaceDirectory, listing: Listing, kind: PlaceKind) -> Place | None:
    """Đơn vị ghi trong địa chỉ. Vài tin ghi đảo phường và quận cũ nên xét cả hai ô."""
    for name in (listing.stated_ward, listing.stated_area):
        places = [place for place in directory.lookup(name) if place.kind is kind]
        if len(places) == 1:
            return places[0]
    return None


def _locate_one(
    listing: Listing,
    directory: PlaceDirectory,
    boundaries: WardBoundaries,
    estimated: Point | None,
) -> None:
    ward = _stated(directory, listing, PlaceKind.WARD)
    listing.ward_id = ward.id if ward else None

    actual = boundaries.ward_at(listing.location) if listing.location else None
    if actual is None:
        # Ngoài TP.HCM: trang nguồn đặt nhiều tin vào trung tâm Hà Nội khi không rõ vị trí.
        listing.location = estimated
        actual = boundaries.ward_at(estimated) if estimated else None
        listing.flags.append(Flag.LOCATION_IMPUTED if estimated else Flag.LOCATION_MISSING)
        if ward is None:
            listing.ward_id = actual
    elif ward is None:
        listing.ward_id = actual
        listing.flags.append(Flag.WARD_FROM_LOCATION)
    elif actual != ward.id:
        gap = boundaries.distance_m(ward.id, listing.location)
        if gap >= CONFLICT_M:
            listing.flags.append(Flag.LOCATION_CONFLICT)
        elif gap > TOLERANCE_M:
            listing.ward_id = actual
            listing.flags.append(Flag.WARD_FROM_LOCATION)
    if listing.ward_id is None:
        listing.flags.append(Flag.WARD_MISSING)


def _former_area(
    listing: Listing, directory: PlaceDirectory, areas_of: Mapping[str, list[Place]]
) -> str | None:
    """Quận/huyện cũ, theo mức chi tiết nhất: "Thành phố Thủ Đức" ở Cát Lái là "Quận 2"."""
    stated = _stated(directory, listing, PlaceKind.FORMER_AREA)
    candidates = areas_of.get(listing.ward_id or "", [])
    if stated is None:
        parents = {area.parent for area in candidates}
        specific = [area for area in candidates if area.name not in parents]
        return specific[0].name if len(specific) == 1 else None
    parts = [area for area in candidates if area.parent == stated.name]
    return parts[0].name if len(parts) == 1 else stated.name


def assign_clusters(listings: Iterable[Listing]) -> None:
    """Gom các tin cách một tin làm mốc không quá 150 m.

    Dùng mốc cố định thay vì nối chuỗi các tin gần nhau, vì nối chuỗi gộp cả khu dân cư dày
    đặc thành một cụm rất lớn.
    """
    cell = CLUSTER_KM / 111.195
    anchors: dict[tuple[int, int], list[tuple[Point, str]]] = defaultdict(list)
    count = 0
    for listing in listings:
        if listing.location is None:
            continue
        # Kinh độ ở TP.HCM ngắn hơn vĩ độ khoảng 2%, nên xét rộng hơn một ô mỗi phía.
        row, column = (math.floor(value / cell) for value in listing.location)
        nearby = [
            (distance_km(listing.location, anchor), name)
            for i in range(row - 2, row + 3)
            for j in range(column - 2, column + 3)
            for anchor, name in anchors.get((i, j), ())
        ]
        distance, name = min(nearby, default=(math.inf, ""))
        if distance > CLUSTER_KM:
            count += 1
            name = f"c{count:04d}"
            anchors[row, column].append((listing.location, name))
        listing.cluster = name


def locate(
    listings: list[Listing],
    directory: PlaceDirectory,
    boundaries: WardBoundaries,
    estimates: Mapping[int, Point],
) -> None:
    """Điền vị trí, phường, quận cũ và cụm cho các tin.

    `estimates` là tọa độ mà `routes.csv` đã dùng để tính đường; với tin sai tọa độ gốc, đó là
    vị trí ước lượng từ các tin cùng địa chỉ.
    """
    areas_of = defaultdict(list)
    for place in directory.places:
        if place.kind is PlaceKind.FORMER_AREA:
            for ward_id in place.ward_ids:
                areas_of[ward_id].append(place)
    for listing in listings:
        _locate_one(listing, directory, boundaries, estimates.get(listing.id))
        listing.former_area = _former_area(listing, directory, areas_of)
        if listing.ward_id is None and Flag.WARD_MISSING not in listing.flags:
            raise PipelineError(f"Tin {listing.id}: thiếu phường nhưng không có cờ")
    assign_clusters(listings)
