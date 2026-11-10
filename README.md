# VietnamGeoEstateRAG

Hỏi bằng tiếng Việt, tìm tin rao bán bất động sản tại TP.HCM (địa giới sau sáp nhập) và biết vì sao từng tin phù hợp.

Dự án cá nhân, đang xây dựng. Thiết kế và tiến độ dự kiến nằm trong [SPEC.md](SPEC.md). Hiện có phần khái niệm nền (`src/geoestate/domain/`) và pipeline dữ liệu (`src/geoestate/pipeline/`).

## Phát triển

Cần [uv](https://docs.astral.sh/uv/) và Docker.

```sh
cp .env.example .env
uv sync
uv run ruff check .
uv run pytest
```

Test nạp dữ liệu tự bỏ qua khi PostgreSQL không chạy.

## Dựng dữ liệu

```sh
docker compose up -d postgres ollama
uv run geoestate data build --sample
```

Lần đầu Ollama tải model embedding (khoảng 640 MB) và chạy bằng CPU; giới hạn số nhân bằng `EMBEDDING_THREADS`. Có GPU NVIDIA thì đặt `EMBEDDING_GPU=true` và bật Ollama bằng `docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d ollama`.

Xem [docs/data.md](docs/data.md) để biết dữ liệu được xử lý thế nào.

## Nguồn dữ liệu tham chiếu

`data/reference/` chứa 168 phường/xã của TP.HCM và ranh giới, tổng hợp từ:

- [provinces.open-api.vn](https://provinces.open-api.vn): danh sách phường/xã mới.
- [undertheseanlp/address](https://huggingface.co/undertheseanlp/address) (Apache-2.0): ánh xạ phường cũ sang phường mới.
- [vietnamese-provinces-database](https://github.com/ThangLeQuoc/vietnamese-provinces-database) (MIT): ranh giới.

Tiện ích trong `data/sample/amenities.csv` lấy từ © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) (ODbL). Tin và tuyến đường mẫu do dự án tự viết, không phải tin thật.
