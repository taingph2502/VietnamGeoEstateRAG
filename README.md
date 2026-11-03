# VietnamGeoEstateRAG

Hỏi bằng tiếng Việt, tìm tin rao bán bất động sản tại TP.HCM (địa giới sau sáp nhập) và biết vì sao từng tin phù hợp.

Dự án cá nhân, đang xây dựng. Thiết kế và tiến độ dự kiến nằm trong [SPEC.md](SPEC.md). Hiện mới có nền móng: chuẩn hóa tiếng Việt, danh mục và địa danh trong `src/geoestate/domain/`.

## Phát triển

Cần [uv](https://docs.astral.sh/uv/) và Docker.

```sh
cp .env.example .env
uv sync
uv run ruff check .
uv run pytest
```

`docker compose up -d` bật PostgreSQL, Neo4j và Ollama (chỉ dùng CPU). Lint và test không cần các dịch vụ này.

## Nguồn dữ liệu tham chiếu

`data/reference/` chứa 168 phường/xã của TP.HCM và ranh giới, tổng hợp từ:

- [provinces.open-api.vn](https://provinces.open-api.vn): danh sách phường/xã mới.
- [undertheseanlp/address](https://huggingface.co/undertheseanlp/address) (Apache-2.0): ánh xạ phường cũ sang phường mới.
- [vietnamese-provinces-database](https://github.com/ThangLeQuoc/vietnamese-provinces-database) (MIT): ranh giới.
