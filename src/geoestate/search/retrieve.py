"""Các nhánh truy xuất trong PostgreSQL. Mọi nhánh lọc trước, cắt số lượng sau."""

from collections.abc import Sequence

import psycopg

from geoestate.search.conditions import Condition, Strength
from geoestate.search.listing import FROM

BRANCH_LIMIT = 100


def _where(conditions: Sequence[Condition]) -> tuple[str, list]:
    parts, parameters = ["l.duplicate_of IS NULL"], []
    for condition in conditions:
        if condition.strength is Strength.PREFERRED:
            continue
        expression, values = condition.sql()
        negation = "NOT " if condition.strength is Strength.EXCLUDED else ""
        parts.append(f"{negation}coalesce({expression}, FALSE)")
        parameters += values
    return " AND ".join(parts), parameters


def _ids(connection: psycopg.Connection, order: str, conditions, order_parameters=(), extra=None):
    where, parameters = _where(conditions)
    if extra:
        where += f" AND {extra[0]}"
        parameters += extra[1]
    query = f"SELECT l.id {FROM} WHERE {where} ORDER BY {order}, l.id LIMIT {BRANCH_LIMIT}"
    return [row[0] for row in connection.execute(query, [*parameters, *order_parameters])]


def by_text(
    connection: psycopg.Connection, words: str, conditions: Sequence[Condition]
) -> list[int]:
    """Tin chứa ít nhất một từ, tin khớp nhiều từ đứng trước. `words` đã bỏ dấu."""
    query = " | ".join(words.split())
    if not query:
        return []
    return _ids(
        connection,
        "ts_rank(l.search_vector, to_tsquery('simple', %s), 1) DESC",
        conditions,
        [query],
        ("l.search_vector @@ to_tsquery('simple', %s)", [query]),
    )


def by_vector(
    connection: psycopg.Connection, vector: Sequence[float], conditions: Sequence[Condition]
) -> list[int]:
    """Tin có nghĩa gần câu hỏi nhất, so với toàn bộ tin đã qua bộ lọc."""
    literal = "[" + ",".join(map(repr, vector)) + "]"
    return _ids(connection, "l.embedding <=> %s::vector", conditions, [literal])


def keep_matching(
    connection: psycopg.Connection, ranked: Sequence[int], conditions: Sequence[Condition]
) -> list[int]:
    """Áp bộ lọc lên danh sách đã xếp hạng, giữ nguyên thứ tự, rồi mới cắt số lượng."""
    if not ranked:
        return []
    return _ids(
        connection,
        "array_position(%s::bigint[], l.id)",
        conditions,
        [list(ranked)],
        ("l.id = ANY(%s)", [list(ranked)]),
    )


def by_date(connection: psycopg.Connection, conditions: Sequence[Condition]) -> list[int]:
    """Tin mới nhất thỏa bộ lọc, dùng khi không nhánh nào khác có gì để xếp hạng."""
    return _ids(connection, "l.posted_on DESC", conditions)
