# VietnamGeoEstateRAG

Hỏi bằng tiếng Việt, tìm tin rao bán bất động sản tại TP.HCM (địa giới sau sáp nhập) và biết vì sao từng tin phù hợp.

Dự án cá nhân cho portfolio, chạy trên máy cá nhân. Dữ liệu thật không nằm trong kho mã; bản chạy thử dùng 24 tin tự viết.

![Kết quả tìm kiếm: cách hệ thống hiểu câu hỏi và lý do chọn từng tin](docs/search.png)

![Đồ thị quan hệ quanh một tin: tiện ích, đường, phường, quận cũ và tin liên quan](docs/graph.png)

Ảnh chụp từ dữ liệu mẫu.

## Chạy thử

Cần Docker và [uv](https://docs.astral.sh/uv/), khoảng 15 GB ổ đĩa và 4 GB RAM trống cho Docker.

```sh
cp .env.example .env
docker compose up -d --build --wait
uv run geoestate data build --sample
```

Mở http://127.0.0.1:53000 và thử "căn hộ 2 phòng ngủ có hồ bơi gần trường học". Lần đầu phải tải image và model embedding (khoảng 640 MB). Trang Tư vấn cần khóa AI của bạn, nhập ngay trên trang.

`data build` thay toàn bộ dữ liệu đang có trong PostgreSQL và Neo4j. Dừng bằng `docker compose stop`; `docker compose down -v` xóa luôn dữ liệu.

| Sự cố | Cách xử lý |
|---|---|
| Cổng PostgreSQL, Neo4j hoặc Ollama bị chiếm | Đổi `POSTGRES_PORT`, `NEO4J_PORT`, `EMBEDDING_PORT` trong `.env` |
| Cổng 53000 hoặc 58000 bị chiếm | Đổi cổng bên trái của `web` hoặc `api` trong `docker-compose.yml` |
| Web báo cơ sở dữ liệu chưa có dữ liệu | Chạy lại `uv run geoestate data build --sample` |
| Đổi mật khẩu trong `.env` rồi không kết nối được | Mật khẩu chỉ được đặt khi tạo volume; đặt lại như cũ, hoặc `docker compose down -v` rồi dựng lại |

## Cách hoạt động

```text
data/raw ──► pipeline ──► PostgreSQL + pgvector ──► Neo4j
                                  │                   │
                                  └───── search ──────┘
                                           │
                           ┌───────────────┼──────────────┐
                       evaluation         API ◄───────── chat ──► LLM
                                           │
                                          web
```

- **Hiểu câu hỏi bằng luật, không dùng LLM**, nên cùng câu hỏi luôn cho cùng kết quả và người dùng sửa được từng điều kiện.
- **Ba nhánh tìm kiếm** (toàn văn, vector, đồ thị) dùng chung bộ lọc, gộp bằng Reciprocal Rank Fusion rồi cộng điểm cho điều kiện mong muốn.
- **Đo trước khi giữ:** trên 61 câu kiểm tra, thêm đồ thị nâng nDCG@10 từ 0,935 lên 0,976, toàn bộ nhờ 8 câu hỏi quan hệ. Nhãn được tạo tự động và có những giới hạn nêu trong [docs/evaluation.md](docs/evaluation.md).
- **Chat không dẫn tin bịa:** server bỏ mọi mã tin không có trong kết quả công cụ.

| Tài liệu | Nội dung |
|---|---|
| [SPEC.md](SPEC.md) | Đặc tả và phạm vi |
| [docs/data.md](docs/data.md) | Pipeline, cách xử lý lỗi dữ liệu |
| [docs/evaluation.md](docs/evaluation.md) | Cách đo, kết quả, kết luận về Neo4j |
| [docs/security.md](docs/security.md) | Khóa AI, dữ liệu, giới hạn đã biết |

## Phát triển

```sh
uv sync
uv run ruff check .
uv run pytest
```

Test cần cơ sở dữ liệu tự bỏ qua khi PostgreSQL hoặc Neo4j không chạy. Chúng dùng database `geoestate_test` và nhãn riêng trong Neo4j, không đụng dữ liệu đang có.

Embedding chạy bằng CPU, giới hạn số nhân bằng `EMBEDDING_THREADS`. Có GPU NVIDIA thì đặt `EMBEDDING_GPU=true` và bật Ollama bằng `docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d ollama`.

## Tìm kiếm

```sh
uv run geoestate search "căn hộ khoảng 4 tỷ gần trường học ở Quận 7"
```

Kết quả gồm cách hệ thống hiểu câu hỏi, điều kiện đã nới và lý do chọn từng tin. Câu hỏi có tên dự án, đường hoặc địa điểm ("nhà gần công viên Tao Đàn", "cùng phường với dự án Vista Verde") đi qua đồ thị Neo4j; khi Neo4j tắt, tìm kiếm vẫn chạy và báo rõ phần bị thiếu. Chất lượng được đo bằng `geoestate evaluate`; cách đo và kết quả nằm trong [docs/evaluation.md](docs/evaluation.md).

## Web

Chạy ở http://127.0.0.1:53000. Tắt `ollama` hoặc `neo4j` thì web vẫn chạy và báo phần bị thiếu.

| Trang | Chức năng |
|---|---|
| `/` | Tìm bằng câu hỏi và bộ lọc; bỏ từng điều kiện hệ thống hiểu sai; lý do chọn từng tin |
| `/tin/[id]` | Chi tiết, khoảng cách tới tiện ích, đồ thị quan hệ, tin liên quan |
| `/tu-van` | Chat bằng khóa AI của bạn |
| `/da-luu` | Tin đã lưu và bảng so sánh 2–4 tin |

Trình duyệt chỉ gọi web (Next.js), web gọi API. Tin đã lưu và khóa AI nằm trong `localStorage` của trình duyệt, hội thoại nằm trong `sessionStorage`. Ảnh tải thẳng từ trang nguồn, không lưu bản sao.

Để sửa web, cần Node.js 24 và API đang chạy (`uv run geoestate serve`):

```sh
cd web
npm ci
npm run dev        # http://127.0.0.1:53000
npm run lint
npm test
npm run build
npx playwright install chromium
npm run test:e2e   # chạy trên bản build với API giả, không cần dữ liệu hay khóa AI
```

Đặt `PW_CHANNEL=msedge` hoặc `chrome` để dùng trình duyệt có sẵn thay vì tải Chromium. Khi đổi API, chạy `uv run geoestate openapi` rồi `npm run types`; test báo lỗi nếu quên.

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
