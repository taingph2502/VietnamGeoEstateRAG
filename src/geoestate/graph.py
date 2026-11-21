"""Kết nối Neo4j, dùng chung cho bước nạp và tìm kiếm."""

import neo4j

from geoestate.config import Settings


def open_graph(settings: Settings) -> neo4j.Driver:
    """Driver chỉ kết nối khi có truy vấn đầu tiên, và bỏ cuộc sớm khi Neo4j đang tắt."""
    return neo4j.GraphDatabase.driver(
        settings.neo4j_uri,
        auth=("neo4j", settings.neo4j_password.get_secret_value()),
        connection_timeout=3,
        connection_acquisition_timeout=5,
        max_transaction_retry_time=5,
        # Neo4j cảnh báo khi hỏi nhãn chưa tồn tại; đồ thị trống là chuyện bình thường ở đây.
        notifications_min_severity="OFF",
    )
