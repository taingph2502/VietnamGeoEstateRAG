# VietnamGeoEstateRAG

Hỏi bằng tiếng Việt, tìm tin rao bán bất động sản tại TP.HCM (địa giới sau sáp nhập) và biết vì sao từng tin phù hợp.

Dự án cá nhân, đang xây dựng. Thiết kế và tiến độ dự kiến nằm trong [SPEC.md](SPEC.md). Hiện có pipeline dữ liệu, tìm kiếm bằng toàn văn, vector và đồ thị, lệnh đánh giá, API và chat; chưa có web.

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
docker compose up -d postgres neo4j ollama
uv run geoestate data build --sample
```

Lần đầu Ollama tải model embedding (khoảng 640 MB) và chạy bằng CPU; giới hạn số nhân bằng `EMBEDDING_THREADS`. Có GPU NVIDIA thì đặt `EMBEDDING_GPU=true` và bật Ollama bằng `docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d ollama`.

Xem [docs/data.md](docs/data.md) để biết dữ liệu được xử lý thế nào.

## Tìm kiếm

```sh
uv run geoestate search "căn hộ khoảng 4 tỷ gần trường học ở Quận 7"
```

Kết quả gồm cách hệ thống hiểu câu hỏi, điều kiện đã nới và lý do chọn từng tin. Câu hỏi có tên dự án, đường hoặc địa điểm ("nhà gần công viên Tao Đàn", "cùng phường với dự án Vista Verde") đi qua đồ thị Neo4j; khi Neo4j tắt, tìm kiếm vẫn chạy và báo rõ phần bị thiếu. Chất lượng được đo bằng `geoestate evaluate`; cách đo và kết quả nằm trong [docs/evaluation.md](docs/evaluation.md).

## API

```sh
uv run geoestate serve         # http://127.0.0.1:58000, tài liệu ở /docs
docker compose up -d api       # hoặc chạy trong Docker
```

| Endpoint | Công dụng |
|---|---|
| `POST /search` | Tìm bằng câu hỏi và bộ lọc; `removed` bỏ điều kiện hệ thống hiểu sai, theo `key` trong phản hồi |
| `GET /listings/{id}` | Chi tiết tin và tiện ích quanh tin |
| `GET /listings/{id}/related` | Tin liên quan kèm lý do, từ Neo4j |
| `GET /listings/{id}/graph` | Nút và cạnh để vẽ đồ thị quanh tin |
| `POST /chat` | Chat, trả lời dạng SSE: `status`, `search`, `text`, rồi `done` hoặc `error` |
| `POST /llm/check` | Kiểm tra khóa AI, model và khả năng gọi công cụ |
| `GET /filters` | Danh mục cho bộ lọc, nhà cung cấp AI, ngày dữ liệu |
| `GET /health`, `GET /ready` | Trạng thái; `ready` nêu thành phần đang tắt |

Lỗi luôn có dạng `{"code", "message"}`. Khi Neo4j hoặc Ollama tắt, phản hồi vẫn có và `degraded` nêu tên phần bị thiếu.

## Chat

Trợ lý tự chọn trả lời ngay, tìm tin hoặc đọc chi tiết tin, tối đa 3 lượt gọi LLM mỗi câu. Mã tin trong câu trả lời có dạng `[tin:12345678]`; server bỏ mọi mã không có trong kết quả công cụ và mọi đường dẫn do model viết.

Dùng khóa của bạn từ Gemini, OpenAI, Groq, OpenRouter hoặc xAI, gửi theo từng yêu cầu trong header `X-LLM-Provider`, `X-LLM-Key`, `X-LLM-Model`. Server không lưu và không ghi log khóa. Để thử bằng dòng lệnh, đặt `LLM_PROVIDER` và `LLM_API_KEY` trong `.env` rồi chạy:

```sh
uv run geoestate chat "căn hộ 2 phòng ngủ ở Bình Thạnh dưới 5 tỷ"
uv run geoestate chat           # trò chuyện nhiều lượt
uv run geoestate chat --check   # chạy bộ kịch bản evaluation/conversations.json
```

## Nguồn dữ liệu tham chiếu

`data/reference/` chứa 168 phường/xã của TP.HCM và ranh giới, tổng hợp từ:

- [provinces.open-api.vn](https://provinces.open-api.vn): danh sách phường/xã mới.
- [undertheseanlp/address](https://huggingface.co/undertheseanlp/address) (Apache-2.0): ánh xạ phường cũ sang phường mới.
- [vietnamese-provinces-database](https://github.com/ThangLeQuoc/vietnamese-provinces-database) (MIT): ranh giới.

Tiện ích trong `data/sample/amenities.csv` lấy từ © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) (ODbL). Tin và tuyến đường mẫu do dự án tự viết, không phải tin thật.
