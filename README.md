# VietnamGeoEstateRAG

Hỏi bằng tiếng Việt, tìm tin rao bán bất động sản tại TP.HCM (địa giới sau sáp nhập) và biết vì sao từng tin phù hợp.

Dự án cá nhân, đang xây dựng. Thiết kế và tiến độ dự kiến nằm trong [SPEC.md](SPEC.md). Hiện có pipeline dữ liệu, tìm kiếm bằng toàn văn, vector và đồ thị, và lệnh đánh giá; chưa có chat, API và web.

## Phát triển

Cần [uv](https://docs.astral.sh/uv/) và Docker.

```sh
cp .env.example .env
uv sync
uv run ruff check .
uv run pytest
```

Test cần cơ sở dữ liệu tự bỏ qua khi PostgreSQL hoặc Neo4j không chạy.

## Dựng dữ liệu

```sh
docker compose up -d
uv run geoestate data build --sample
```

Lần đầu Ollama tải model embedding (khoảng 640 MB) và chạy bằng CPU; giới hạn số nhân bằng `EMBEDDING_THREADS`. Có GPU NVIDIA thì đặt `EMBEDDING_GPU=true` và bật Ollama bằng `docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d ollama`.

Xem [docs/data.md](docs/data.md) để biết dữ liệu được xử lý thế nào.

## Tìm kiếm

```sh
uv run geoestate search "căn hộ khoảng 4 tỷ gần trường học ở Quận 7"
```

Kết quả gồm cách hệ thống hiểu câu hỏi, điều kiện đã nới và lý do chọn từng tin. Câu hỏi có tên dự án, đường hoặc địa điểm ("nhà gần công viên Tao Đàn", "cùng phường với dự án Vista Verde") đi qua đồ thị Neo4j; khi Neo4j tắt, tìm kiếm vẫn chạy và báo rõ phần bị thiếu. Chất lượng được đo bằng `geoestate evaluate`; cách đo và kết quả nằm trong [docs/evaluation.md](docs/evaluation.md).

## Nguồn dữ liệu tham chiếu

`data/reference/` chứa 168 phường/xã của TP.HCM và ranh giới, tổng hợp từ:

- [provinces.open-api.vn](https://provinces.open-api.vn): danh sách phường/xã mới.
- [undertheseanlp/address](https://huggingface.co/undertheseanlp/address) (Apache-2.0): ánh xạ phường cũ sang phường mới.
- [vietnamese-provinces-database](https://github.com/ThangLeQuoc/vietnamese-provinces-database) (MIT): ranh giới.

Tiện ích trong `data/sample/amenities.csv` lấy từ © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) (ODbL). Tin và tuyến đường mẫu do dự án tự viết, không phải tin thật.
