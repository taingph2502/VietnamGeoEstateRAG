"""Web sinh kiểu dữ liệu từ `web/openapi.json`, nên file này phải khớp API hiện tại."""

import json
from pathlib import Path

from geoestate.api.app import create_app

CONTRACT = Path(__file__).parents[2] / "web" / "openapi.json"


def test_web_contract_matches_the_api():
    assert json.loads(CONTRACT.read_text(encoding="utf-8")) == create_app().openapi(), (
        "Chạy `uv run geoestate openapi`, rồi `npm run types` trong web/"
    )
