"""Phân loại cách hệ thống hiểu những thứ người hỏi từ chối hoặc muốn, trên một bộ câu hỏi.

    uv run python evaluation/refusals.py <bộ câu hỏi> <file kết quả>

Chỉ chạy phần hiểu câu hỏi. Chạy được với cả code cũ, vốn chưa có `unsure`, để so trước và sau.
"""

import json
import sys
from collections import Counter
from pathlib import Path

import psycopg

from geoestate.config import get_settings
from geoestate.domain.places import PlaceDirectory
from geoestate.evaluation.labels import Corpus, in_places
from geoestate.search.conditions import HasFeature, InPlaces, Near, OneOf, Strength
from geoestate.search.entities import EntityIndex
from geoestate.search.understand import understand


def stated(part: dict, corpus: Corpus) -> list[tuple]:
    """Từng thứ được khai báo trong một phần của câu hỏi; giá, diện tích, số phòng không tính."""
    items = [("type", code) for code in part.get("property_type", ())]
    items += [("near", category) for category in part.get("near", ())]
    items += [("feature", code) for code in part.get("features", ())]
    items += [("project", name) for name in part.get("projects", ())]
    if places := part.get("places"):
        items.append(
            ("place", frozenset(i for i, r in corpus.listings.items() if in_places(r, places)))
        )
    return items


def view(understanding, corpus: Corpus) -> dict[str, list[tuple]]:
    """Những thứ hệ thống coi là muốn và là từ chối."""
    found = {"wanted": [], "excluded": []}
    for c in understanding.conditions:
        side = found["excluded" if c.strength is Strength.EXCLUDED else "wanted"]
        match c:
            case OneOf(field="property_type"):
                side += [("type", code) for code in c.codes]
            case Near():
                side.append(("near", c.category))
            case HasFeature():
                side.append(("feature", c.code))
            case InPlaces():
                ids = (
                    i
                    for i, r in corpus.listings.items()
                    if r["ward_id"] in c.ward_ids or r["former_area"] in c.former_areas
                )
                side.append(("place", frozenset(ids)))
    for m in understanding.mentions:
        side = found["excluded" if m.strength is Strength.EXCLUDED else "wanted"]
        side.append(("project", m.entity.name))
    return found


def has(item: tuple, side: list[tuple]) -> bool:
    kind, value = item
    if kind == "place":  # Cùng một nơi có thể được hiểu rộng hay hẹp hơn nhãn một chút.
        return any(k == kind and value & v for k, v in side)
    return item in side


def is_wanted(item: tuple, refused: list[tuple], wanted: list[tuple]) -> bool:
    """Thứ bị từ chối có đang được coi là muốn không."""
    if item[0] == "type":
        # "nhà" gồm cả biệt thự; chỉ khi mọi loại được chọn đều là loại bị từ chối mới là ngược.
        types = {i for i in wanted if i[0] == "type"}
        return bool(types) and types <= set(refused)
    return has(item, wanted)


def main() -> None:
    path, output = Path(sys.argv[1]), Path(sys.argv[2])
    settings = get_settings()
    with psycopg.connect(settings.postgres_dsn) as connection:
        corpus = Corpus.load(connection)
        directory = PlaceDirectory.load(settings.data_dir / "reference" / "hcmc_wards.json")
        index = EntityIndex.load(connection, directory)
    rows = []
    for question in json.loads(path.read_text(encoding="utf-8")):
        understanding = understand(question["query"], directory, index)
        got = view(understanding, corpus)
        unsure = list(getattr(understanding, "unsure", ()))
        refused = stated(question.get("excluded", {}), corpus)
        wished = stated(question["required"], corpus) + stated(
            question.get("preferred", {}), corpus
        )
        missed = [item for item in refused if not has(item, got["excluded"])]
        if any(is_wanted(item, refused, got["wanted"]) for item in missed):
            refusal = "ngược"
        elif not missed:
            refusal = "đúng"
        else:
            refusal = "bỏ, có báo" if unsure else "bỏ, không báo"
        lost = [k for k, v in wished if not has((k, v), got["wanted"])]
        rows.append(
            {
                "id": question["id"],
                "group": question["group"],
                "wording": question.get("wording") or question["id"],
                "refusal": refusal if refused else None,
                "lost": sorted(set(lost)),
                "unsure": unsure,
            }
        )
    output.write_text(
        json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    sys.stdout.reconfigure(encoding="utf-8")
    print(path.name, len(rows), "câu")
    print("  lời từ chối:", dict(Counter(r["refusal"] for r in rows if r["refusal"])))
    print("  câu mất mong muốn:", sum(bool(r["lost"]) for r in rows))
    print("  câu có báo không chắc:", sum(bool(r["unsure"]) for r in rows))


if __name__ == "__main__":
    main()
