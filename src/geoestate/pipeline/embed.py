"""Bước 4: tạo văn bản tìm kiếm và vector cho từng tin, có cache."""

import hashlib
import sqlite3
from array import array
from collections.abc import Callable, Mapping, Sequence
from contextlib import closing
from pathlib import Path
from typing import Protocol

from geoestate.domain.catalog import FEATURES, PROPERTY_TYPES
from geoestate.pipeline.models import Listing

BATCH_SIZE = 8
# Phần đầu mô tả đã nêu đủ đặc điểm chính; cắt bớt để embedding bằng CPU chạy kịp.
MAX_DESCRIPTION = 1000


class TextEmbedder(Protocol):
    model: str

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


def heading(listing: Listing) -> str:
    """Phần quan trọng nhất của tin: tiêu đề, loại nhà, dự án, địa chỉ mới và cũ."""
    parts = [
        listing.title,
        PROPERTY_TYPES[listing.property_type].label,
        listing.project.name if listing.project else None,
        listing.address,
        f"{listing.former_area} cũ" if listing.former_area else None,
    ]
    return "\n".join(part for part in parts if part)


def body(listing: Listing) -> str:
    """Phần còn lại: tiện nghi và mô tả."""
    features = ", ".join(FEATURES[code].label for code in listing.features)
    return "\n".join(part for part in (features, listing.description) if part)


def search_text(listing: Listing) -> str:
    text = " ".join(body(listing).split("\n"))
    if len(text) > MAX_DESCRIPTION:
        text = text[:MAX_DESCRIPTION].rsplit(" ", 1)[0]
    return f"{heading(listing)}\n{text}"


def embed_texts(
    texts: Mapping[int, str],
    embedder: TextEmbedder,
    cache: Path,
    progress: Callable[[int, int], None] = lambda done, total: None,
) -> dict[int, list[float]]:
    """Vector cho từng tin. Cache theo tên model và nội dung, nên chạy dở vẫn tiếp tục được."""

    def key(text: str) -> bytes:
        return hashlib.sha256(f"{embedder.model}\0{text}".encode()).digest()

    cache.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(cache)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS vectors (key BLOB PRIMARY KEY, vector BLOB)")
        known = {row[0] for row in db.execute("SELECT key FROM vectors")}
        # Văn bản dài gần nhau đi cùng một lô thì ít phải đệm thừa.
        missing = sorted(
            {t for t in texts.values() if key(t) not in known}, key=lambda t: (len(t), t)
        )
        for start in range(0, len(missing), BATCH_SIZE):
            batch = missing[start : start + BATCH_SIZE]
            vectors = embedder.embed(batch)
            rows = [(key(t), array("f", v).tobytes()) for t, v in zip(batch, vectors, strict=True)]
            with db:
                db.executemany("INSERT OR REPLACE INTO vectors VALUES (?, ?)", rows)
            progress(start + len(batch), len(missing))

        result = {}
        for listing_id, text in texts.items():
            (blob,) = db.execute(
                "SELECT vector FROM vectors WHERE key = ?", (key(text),)
            ).fetchone()
            result[listing_id] = array("f", blob).tolist()
        return result
