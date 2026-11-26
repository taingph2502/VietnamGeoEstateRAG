"""Chạy các bước của pipeline theo thứ tự."""

import hashlib
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import psycopg

from geoestate.config import Settings
from geoestate.domain.boundaries import WardBoundaries
from geoestate.domain.places import PlaceDirectory
from geoestate.embedding import Embedder
from geoestate.graph import open_graph
from geoestate.pipeline.amenities import link_amenities, read_amenities, read_routes
from geoestate.pipeline.clean import clean
from geoestate.pipeline.embed import embed_texts, search_text
from geoestate.pipeline.graph import load_graph, remove_builds
from geoestate.pipeline.load import Dataset, load
from geoestate.pipeline.locate import locate
from geoestate.pipeline.models import Amenity, AmenityLink, Listing, PipelineError


@dataclass(frozen=True)
class Prepared:
    """Kết quả ba bước đầu, không cần dịch vụ nào đang chạy."""

    directory: PlaceDirectory
    listings: list[Listing]
    amenities: dict[str, Amenity]
    links: list[AmenityLink]
    input_hash: str

    def summary(self) -> dict[str, int]:
        flags = Counter(flag.value for listing in self.listings for flag in listing.flags)
        return {
            "listings": len(self.listings),
            "reposts": sum(item.duplicate_of is not None for item in self.listings),
            "missing_price": sum(item.price_billion is None for item in self.listings),
            "amenities": len(self.amenities),
            "amenity_links": len(self.links),
            "straight_line_links": sum(link.driving_km is None for link in self.links),
            **dict(sorted(flags.items())),
        }


def transform(source: Path, reference: Path) -> Prepared:
    """Các bước `clean`, `locate`, `amenities` trên một thư mục dữ liệu thô."""
    inputs = [source / name for name in ("listings.jsonl", "amenities.csv", "routes.csv")]
    for path in inputs:
        if not path.is_file():
            raise PipelineError(f"Thiếu {path}. Chạy `geoestate data prepare` trước.")
    inputs += [reference / "hcmc_wards.json", reference / "hcmc_boundaries.json"]
    digest = hashlib.sha256()
    for path in inputs:
        # Bỏ khác biệt ký tự xuống dòng giữa Windows và Linux.
        digest.update(hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).digest())

    directory = PlaceDirectory.load(reference / "hcmc_wards.json")
    listings = clean(source / "listings.jsonl")
    routes = read_routes(source / "routes.csv")
    locate(
        listings,
        directory,
        WardBoundaries.load(reference / "hcmc_boundaries.json"),
        {listing_id: found.origin for listing_id, found in routes.items()},
    )
    amenities = read_amenities(source / "amenities.csv")
    links = link_amenities(listings, amenities, routes)
    return Prepared(directory, listings, amenities, links, digest.hexdigest())


def build(settings: Settings, sample: bool, report: Callable[[str], None] = print) -> None:
    """Dựng lại toàn bộ cơ sở dữ liệu từ `data/raw` hoặc `data/sample`."""
    prepared = transform(
        settings.data_dir / ("sample" if sample else "raw"), settings.data_dir / "reference"
    )
    late = [item.id for item in prepared.listings if item.posted_on > settings.data_date]
    if late:
        raise PipelineError(f"{len(late)} tin đăng sau ngày dữ liệu {settings.data_date}")
    for name, value in prepared.summary().items():
        report(f"{name}: {value}")

    # Kết nối trước khi tạo embedding, để không chờ lâu rồi mới biết một dịch vụ đang tắt.
    with (
        psycopg.connect(settings.postgres_dsn, autocommit=True) as connection,
        open_graph(settings, patient=True) as driver,
    ):
        connection.execute("SELECT 1")
        driver.verify_connectivity()
    embedder = Embedder(settings)
    embedder.pull()
    texts = {i.id: search_text(i) for i in prepared.listings if i.duplicate_of is None}
    vectors = embed_texts(
        texts,
        embedder,
        settings.data_dir / "build" / "embeddings.sqlite",
        lambda done, total: report(f"embedding: {done}/{total}"),
    )
    data = Dataset(
        data_date=settings.data_date,
        input_hash=prepared.input_hash,
        embedding_model=embedder.model,
        places=prepared.directory.places,
        listings=prepared.listings,
        amenities=list(prepared.amenities.values()),
        links=prepared.links,
        vectors=vectors,
    )
    with (
        psycopg.connect(settings.postgres_dsn, autocommit=True) as connection,
        open_graph(settings, patient=True) as driver,
    ):
        load(connection, data)
        report("Đã nạp PostgreSQL.")
        load_graph(connection, driver)
        remove_builds(driver, "<>", data.input_hash)
    report("Đã nạp Neo4j.")
