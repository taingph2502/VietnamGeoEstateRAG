# VietnamGeoEstateRAG

[![Giấy phép: MIT](https://img.shields.io/badge/gi%E1%BA%A5y%20ph%C3%A9p-MIT-1247b8)](LICENSE)
![Python 3.12](https://img.shields.io/badge/Python-3.12-1247b8)
![Next.js 16](https://img.shields.io/badge/Next.js-16-1247b8)
![PostgreSQL 16 + pgvector](https://img.shields.io/badge/PostgreSQL%2016-pgvector-1247b8)
![Neo4j 5](https://img.shields.io/badge/Neo4j-5-1247b8)

**Tìm nhà bán tại TP.HCM bằng một câu tiếng Việt, và biết vì sao từng tin được chọn.**

Người mua nhà nghĩ bằng câu như "căn hộ 2 phòng ngủ khoảng 4 tỷ, gần trường học, không gần chợ", còn các trang rao bán bắt họ chuyển câu đó thành hàng loạt ô lọc. Hệ thống này đọc thẳng câu hỏi, tách nó thành các điều kiện sửa được, rồi tìm bằng ba cách cùng lúc: toàn văn, vector và đồ thị. Mỗi kết quả đi kèm bằng chứng lấy từ dữ liệu. Ai muốn trò chuyện thì có trợ lý AI chạy trên cùng công cụ tìm kiếm đó.

![Trang kết quả: các điều kiện hệ thống hiểu được từ câu hỏi, và lý do chọn từng tin](docs/search.png)

*Ảnh chụp với dữ liệu mẫu của dự án.*

**Mục lục:** [Kết quả](#kết-quả) · [Chức năng](#chức-năng) · [Chạy thử](#chạy-thử) · [Cách sử dụng](#cách-sử-dụng) · [Kiến trúc](#kiến-trúc) · [Quy trình xử lý](#quy-trình-xử-lý) · [Đánh giá](#đánh-giá) · [Cấu hình](#cấu-hình) · [Giới hạn](#giới-hạn) · [Phát triển](#phát-triển) · [Giấy phép](#giấy-phép)

## Kết quả

**Tìm kiếm**, đo trên 3.736 tin bán thật bằng 300 câu hỏi mới. Câu hỏi và nhãn được chốt trong Git [trước khi đo](evaluation/round2.md), và chỉ đo một lần:

| Điều đo được | Kết quả | Khoảng tin cậy 95% | Cỡ mẫu |
|---|---|---|---:|
| Đồ thị giúp câu hỏi về địa điểm, dự án, đường, như "biệt thự gần công viên Dương Đình Nghệ, gần bệnh viện Từ Dũ" | nDCG@10 tăng **0,543**, từ 0,380 lên 0,923 | tăng 0,460 đến 0,620 | 200 câu |
| Hiểu đúng mọi điều kiện của câu khó, không dùng LLM | **93%** số câu | 86% đến 97% | 100 câu |
| Thời gian một lần tìm trên máy cá nhân | trung vị **168 ms**, p95 267 ms | – | 300 câu |

Đây là lần đo thứ hai. Lần đầu, với [300 câu khác](evaluation/reports/extended.md), hệ thống chỉ đạt 0,746 và hiểu đúng 74% câu khó. Các lỗi tìm thấy đã được sửa, rồi đo lại bằng bộ câu mới này. Claude viết cả luật hiểu câu hỏi lẫn câu hỏi, nên câu của người mua thật có thể cho điểm thấp hơn.

Sau đó, hai điểm yếu nhất được sửa và đo riêng trên [200 câu mới khác](evaluation/round3.md), so code trước và sau trên cùng câu hỏi. Câu gần hai nơi tăng từ 0,770 lên **0,915**. Câu có lời từ chối, như "gần chợ là mình không mua", tăng từ 42% lên **67%** số câu hiểu đúng.

Lời từ chối nói theo cách lạ vẫn là điểm yếu lớn nhất. Khi không chắc, hệ thống không coi thứ đó là điều muốn và báo cho người dùng. Trên [140 câu mới cố ý chọn khó](evaluation/round4.md), tỷ lệ bị hiểu ngược giảm từ 53% xuống **20%**.

**Dữ liệu**, đếm trên toàn bộ 3.857 tin:

| Vấn đề trong dữ liệu gốc | Kết quả sau xử lý |
|---|---|
| 112 tin không có giá trong bản làm sạch cũ, phần lớn do giá bị đọc nhầm từ tiêu đề | Còn **0**, nhờ đọc giá từ bảng đặc điểm của tin |
| Tin đăng lại nhiều lần | **121** tin được gộp vào tin đại diện |
| Tọa độ sai, như 128 tin cùng ghim vào một điểm ở Hà Nội | Mọi tin đều có phường; tọa độ được ước lượng kèm cờ, hoặc để trống |

Nhãn đánh giá được tạo tự động từ dữ liệu, chưa có người dùng thật kiểm chứng. Cách đọc các con số này nằm ở phần [Đánh giá](#đánh-giá).

## Chức năng

| Nhóm | Làm được gì |
|---|---|
| **Tìm kiếm** | Hiểu giá, diện tích, số phòng, loại nhà, khu vực mới và cũ, tiện ích, phủ định, tên dự án, đường, ga, trường, công viên |
| **Giải thích** | Hiện cách hiểu câu hỏi, bằng chứng của từng điều kiện, điều kiện nào đã phải nới |
| **Chi tiết tin** | Khoảng cách tới 9 nhóm tiện ích, đồ thị quan hệ, tin liên quan kèm lý do |
| **Tư vấn** | Chat bằng khóa AI của bạn; trợ lý tự tìm và đọc tin, mỗi tin được nhắc tới là một liên kết |
| **Lưu và so sánh** | So sánh 2 đến 4 tin cạnh nhau, đánh dấu giá thấp nhất và diện tích lớn nhất |
| **Chịu lỗi** | Neo4j hoặc Ollama tắt thì vẫn tìm được, và giao diện nói rõ phần nào đang thiếu |

![Đồ thị quan hệ quanh một tin: tiện ích gần nhất, đường, phường, quận cũ và các tin liên quan](docs/graph.png)

## Chạy thử

Cần [Docker](https://docs.docker.com/get-docker/) và [uv](https://docs.astral.sh/uv/), khoảng 15 GB ổ đĩa và 4 GB RAM trống cho Docker. Không cần GPU hay khóa AI.

```sh
cp .env.example .env
docker compose up -d --build --wait
uv run geoestate data build --sample
```

Mở <http://127.0.0.1:53000> và thử "căn hộ 2 phòng ngủ có hồ bơi gần trường học". Lần đầu phải tải image và model embedding (khoảng 640 MB).

Bản chạy thử có 24 tin tự viết. Dữ liệu thật không nằm trong kho mã, vì đó là nội dung của trang nguồn.

> [!WARNING]
> `data build` thay toàn bộ dữ liệu đang có trong PostgreSQL và Neo4j của dự án.

Dừng bằng `docker compose stop`. Lệnh `docker compose down -v` xóa luôn dữ liệu.

<details>
<summary>Xử lý sự cố</summary>

| Sự cố | Cách xử lý |
|---|---|
| Cổng PostgreSQL, Neo4j hoặc Ollama bị chiếm | Đổi `POSTGRES_PORT`, `NEO4J_PORT`, `EMBEDDING_PORT` trong `.env` |
| Cổng 53000 hoặc 58000 bị chiếm | Đổi cổng bên trái của `web` hoặc `api` trong `docker-compose.yml` |
| Web báo cơ sở dữ liệu chưa có dữ liệu | Chạy lại `uv run geoestate data build --sample` |
| Đổi mật khẩu trong `.env` rồi không kết nối được | Mật khẩu chỉ được đặt khi tạo volume. Đặt lại như cũ, hoặc `docker compose down -v` rồi dựng lại |

</details>

## Cách sử dụng

### Trên web

| Trang | Việc làm ở đó |
|---|---|
| `/` | Gõ câu hỏi, bỏ từng điều kiện bị hiểu sai, thêm bộ lọc |
| `/tin/[id]` | Xem ảnh, mô tả, tiện ích quanh nhà, đồ thị và tin liên quan |
| `/tu-van` | Nhập khóa AI rồi trò chuyện về các tin đang hiển thị |
| `/da-luu` | So sánh các tin đã lưu |

Vài câu hỏi để thử, với dữ liệu mẫu:

| Câu hỏi | Điều hệ thống phải hiểu |
|---|---|
| "căn hộ khoảng 5 tỷ, không gần chợ" | "Khoảng" là ±30%, càng gần 5 tỷ càng tốt; "không gần chợ" là loại trừ |
| "nhà riêng ở Bình Thạnh" | Bình Thạnh vừa là phường mới, vừa là quận cũ: tìm cả hai |
| "nhà gần dự án Vườn Xanh Mẫu" | Phải đi qua đồ thị: dự án, tiện ích quanh dự án, rồi tới tin khác |
| "căn hộ cho thuê ở Quận 7" | Nói rõ hệ thống chỉ có tin bán, không trả tin thay thế |

### Bằng dòng lệnh

```console
$ uv run geoestate search "nhà gần dự án Vườn Xanh Mẫu"
Hiểu là: Nhà đất; Gần dự án Vườn Xanh Mẫu

1. Giảm 1 tỷ! Biệt thự sân vườn khu nam, có hồ bơi riêng
   Nhà biệt thự, liền kề, 32 tỷ, 250 m², 5 phòng ngủ, ở Phường Tân Hưng (Quận 7 cũ).
   Chung 20/20 tiện ích lân cận với dự án Vườn Xanh Mẫu.
   https://example.com/tin/90000005
```

| Lệnh `uv run geoestate …` | Công dụng |
|---|---|
| `data build --sample` | Dựng cơ sở dữ liệu từ dữ liệu mẫu; bỏ `--sample` để dùng `data/raw` |
| `search "câu hỏi"` | Tìm tin |
| `chat "câu hỏi"` | Hỏi trợ lý bằng khóa trong `.env`; bỏ trống câu hỏi để trò chuyện nhiều lượt |
| `evaluate` | Đo chất lượng tìm kiếm trên dữ liệu thật |
| `serve` | Chạy API ngoài Docker, tài liệu tương tác ở `/docs` |

### Qua API

```sh
curl http://127.0.0.1:58000/search \
  -H 'content-type: application/json' \
  -d '{"query": "căn hộ gần trường học", "filters": {"price_max": 8}, "limit": 5}'
```

Phản hồi gồm `conditions` (cách hiểu câu hỏi), `results` (tin kèm `met` và `relaxed`, mỗi mục có bằng chứng), `relaxations`, `notes`, `data_date` và `degraded` (thành phần đang tắt).

<details>
<summary>Danh sách endpoint</summary>

| Endpoint | Công dụng |
|---|---|
| `POST /search` | Tìm bằng câu hỏi và bộ lọc; `removed` bỏ điều kiện hệ thống hiểu sai, theo `key` trong phản hồi |
| `GET /listings/{id}` | Chi tiết tin và tiện ích quanh tin |
| `GET /listings/{id}/related` | Tin liên quan kèm lý do |
| `GET /listings/{id}/graph` | Nút và cạnh để vẽ đồ thị quanh tin |
| `POST /chat` | Chat dạng SSE: `status`, `search`, `text`, rồi `done` hoặc `error` |
| `POST /llm/check` | Kiểm tra khóa AI, model và khả năng gọi công cụ |
| `GET /filters` | Danh mục cho bộ lọc, nhà cung cấp AI, ngày dữ liệu |
| `GET /health`, `GET /ready` | Trạng thái; `ready` nêu thành phần đang tắt |

Khóa AI gửi trong header `X-LLM-Provider`, `X-LLM-Key`, `X-LLM-Model`. Lỗi luôn có dạng `{"code", "message"}`.

</details>

## Kiến trúc

![Kiến trúc: trình duyệt gọi web, web gọi API; API đọc PostgreSQL, Neo4j, Ollama và gọi LLM bằng khóa của người dùng](docs/architecture.svg)

Nét đứt là thành phần không bắt buộc: khi chúng tắt, tìm kiếm vẫn chạy và báo rõ phần bị thiếu.

| Quyết định thiết kế | Lý do |
|---|---|
| Hiểu câu hỏi bằng luật, không dùng LLM | Cùng câu hỏi luôn cho cùng kết quả, không tốn phí, và người dùng sửa được từng điều kiện |
| PostgreSQL là nguồn chuẩn, Neo4j nạp từ đó | Đồ thị hỏng thì dựng lại được, và tìm kiếm từ chối đồ thị lệch bản với PostgreSQL |
| Lọc trước khi giới hạn số lượng | Tin đúng điều kiện không bị loại chỉ vì đứng sau vị trí 100 |
| Quét vector chính xác, không dùng HNSW | Vài nghìn tin là đủ nhỏ, và không mất kết quả khi có bộ lọc |
| Agent tự viết, hai công cụ chỉ đọc | Đủ cho bài toán, dễ kiểm thử, và chỉ dẫn độc hại chèn trong tin không gây ra hành động nào |

## Quy trình xử lý

### Từ dữ liệu thô tới cơ sở dữ liệu

Một lệnh `geoestate data build` chạy cả năm bước. Dừng giữa chừng trước khi nạp xong PostgreSQL thì dữ liệu cũ còn nguyên.

![Pipeline năm bước, từ dữ liệu thô tới PostgreSQL và Neo4j, kèm số lượng sau mỗi bước](docs/pipeline.svg)

Chi tiết từng quyết định xử lý nằm trong [docs/data.md](docs/data.md).

### Từ câu hỏi tới kết quả

![Luồng tìm kiếm: hiểu câu hỏi, lọc, ba nhánh truy xuất, xếp hạng, nới điều kiện và giải thích](docs/search-flow.svg)

Tin đạt mọi điều kiện luôn đứng trước tin đã nới. Loại nhà, số phòng, điều kiện loại trừ và bộ lọc trên giao diện không bao giờ bị nới.

### Từ câu chat tới câu trả lời

```mermaid
sequenceDiagram
    actor U as Người dùng
    participant W as Web
    participant A as Trợ lý (API)
    participant L as LLM
    participant S as Tìm kiếm

    U->>W: "Tìm căn 2 phòng ngủ gần metro, dưới 5 tỷ"
    W->>A: 12 tin nhắn gần nhất, mã tin đang hiển thị, khóa AI
    loop Tối đa 3 lượt
        A->>L: Hội thoại và hai công cụ
        alt LLM cần dữ liệu
            L-->>A: Gọi search_listings hoặc get_listings
            A->>S: Tìm hoặc đọc tin
            S-->>A: Tin và bằng chứng
            A-->>W: Danh sách tin mới
        else LLM trả lời
            L-->>A: Từng đoạn chữ
            A->>A: Bỏ mã tin bịa và đường dẫn lạ
            A-->>W: Chữ hiện dần, mã tin thành liên kết
        end
    end
```

## Đánh giá

Mỗi thành phần tìm kiếm phải chứng minh đóng góp bằng số đo. Luật giữ hay bỏ Neo4j được viết vào [đặc tả](SPEC.md) trước khi chạy phép đo.

### Cách đo

- **Bộ gốc, 195 câu** thuộc 10 nhóm: 134 câu để phát triển, 61 câu để kiểm tra. Trọng số chỉ được chỉnh trên tập phát triển.
- **Bộ mở rộng, 300 câu** viết sau khi hệ thống đã xong: 200 câu quan hệ với tên lấy ngẫu nhiên, 100 câu khó viết tay. [Quy tắc đo](evaluation/extended.md) được commit trước, rồi chạy đúng một lần. Sau đó bộ này được dùng để sửa lỗi, nên không còn là bộ kiểm tra độc lập.
- **Bộ vòng 2, 300 câu** cùng cơ cấu, với khuôn câu, câu khó và tên địa điểm mới (trừ các ga metro). [Quy tắc đo](evaluation/round2.md) cũng được commit trước, và cũng chỉ chạy một lần.
- **Bộ vòng 3, 200 câu** chỉ gồm câu gần hai nơi (100) và câu phủ định (100), để đo riêng phần sửa sau vòng 2. Hai bản code trước và sau chạy trên cùng câu hỏi, mỗi bản một lần, theo [quy tắc](evaluation/round3.md) commit trước.
- **Bộ vòng 4, 140 câu** gồm 70 câu có lời từ chối và 70 câu gài, để đo lợi ích và cái giá của việc bỏ qua điều không chắc. Cách chạy giống vòng 3, theo [quy tắc](evaluation/round4.md) commit trước.
- **Nhãn tự động** tính thẳng từ bảng tin, không gọi code tìm kiếm, không đọc Neo4j, và chốt trước khi chạy.
- **Bốn chế độ** chạy trên cùng câu hỏi và cùng bộ lọc, để thấy riêng đóng góp của từng nhánh.
- **Khoảng tin cậy 95%** bằng bootstrap theo cặp câu hỏi cho mọi so sánh; ở hai bộ 300 câu thì lấy mẫu theo khuôn câu.
- **Tái lập:** báo cáo ghi mã băm của dữ liệu, của nhãn và phiên bản model. Chạy lại tập phát triển ở phiên bản này cho đúng cùng điểm chất lượng.

### Kết quả

nDCG@10 trên bộ vòng 2, là số nên dùng để đánh giá chung (đo trước lần sửa gần nhất):

| Chế độ | Câu quan hệ (200) | Câu khó (100) | p50 | p95 |
|---|---:|---:|---:|---:|
| `text`: toàn văn | 0,378 | 0,893 | 20 ms | 34 ms |
| `vector`: vector | 0,351 | 0,961 | 126 ms | 157 ms |
| `hybrid`: toàn văn và vector | 0,380 | 0,956 | 148 ms | 179 ms |
| **`hybrid_graph`: thêm đồ thị** (mặc định) | **0,923** | **0,956** | 168 ms | 267 ms |

Theo từng loại câu. Hai cột "lần đầu" là kết quả của bộ mở rộng trước khi sửa lỗi; hai bộ khác câu nên chỉ so sánh gần đúng:

| Loại câu | Số câu | `hybrid` | `hybrid_graph` | Hiểu đúng | `hybrid_graph` lần đầu | Hiểu đúng lần đầu |
|---|---:|---:|---:|---:|---:|---:|
| Gần một nơi có tên | 60 | 0,151 | 0,940 | 57/60 | 0,691 | 45/60 |
| Gần hai nơi | 25 | 0,117 | 0,772 | 25/25 | 0,617 | 17/25 |
| Cách một nơi dưới X km | 25 | 0,091 | 0,922 | 24/25 | 0,727 | 19/25 |
| Trong dự án | 25 | 0,980 | 0,980 | 25/25 | 0,983 | 25/25 |
| Gần dự án | 25 | 0,335 | 0,871 | 25/25 | 0,622 | 25/25 |
| Cùng phường với dự án | 15 | 0,256 | 0,967 | 15/15 | 0,619 | 14/15 |
| Trên đường | 25 | 1,000 | 1,000 | 24/25 | 0,991 | 22/25 |
| Cách nói số và giá ("4 tỷ tới 4 tỷ 8") | 30 | 0,952 | 0,952 | 27/30 | 0,860 | 19/30 |
| Cách gọi khu vực ("quận Bảy") | 25 | 0,997 | 0,997 | 24/25 | 0,931 | 23/25 |
| Phủ định ("né chợ ra giùm") | 20 | 0,900 | 0,900 | 18/20 | 0,670 | 11/20 |
| Nhiều điều kiện | 25 | 0,963 | 0,963 | 24/25 | 0,951 | 21/25 |

Cột "Hiểu đúng" chỉ xét điều kiện lọc. Hệ thống nhận sót tên địa điểm hoặc hiểu "gần dự án" thành "trong dự án" thì lỗi hiện ở nDCG.

Kết quả bộ vòng 3, đo riêng phần sửa sau vòng 2:

| Loại câu | Số câu | Trước khi sửa | Sau khi sửa |
|---|---:|---:|---:|
| Gần hai nơi, nDCG@10 | 100 | 0,770 | **0,915** (tăng 0,111 đến 0,181) |
| Có lời từ chối, hiểu đúng mọi điều kiện | 69 | 29 câu (42%) | **46 câu (67%**, 55% đến 77%) |
| Câu gài: có chữ phủ định nhưng không từ chối | 31 | 24 câu | 26 câu |

Trong 69 câu có lời từ chối, 21 câu vẫn bị bỏ sót lời từ chối, và 19 câu trong đó bị hiểu ngược thành muốn. Bộ này cố ý dùng nhiều cách nói hiếm, nên tỷ lệ thấp hơn 18/20 của bộ vòng 2.

Kết quả bộ vòng 4, sau khi thêm bước bỏ qua điều không chắc:

| Điều đo được | Số câu | Trước | Sau |
|---|---:|---:|---:|
| Lời từ chối bị hiểu ngược thành muốn | 70 | 37 câu (53%) | **14 câu (20%**, 12% đến 31%) |
| Lời từ chối được loại đúng | 70 | 30 câu | 30 câu |
| Không chắc nên bỏ qua, có báo người dùng | 70 | 0 câu | 23 câu |
| Câu gài mất một mong muốn thật (cái giá) | 70 | 3 câu | 5 câu |

Trên tập kiểm tra gốc, `hybrid_graph` đạt 0,975 với 61 câu và 0,949 với 8 câu quan hệ. Hai số này được giữ trong báo cáo để so sánh.

Độ trễ đo trên Ryzen 7 5800H với embedding chạy bằng GPU RTX 3050 Ti, không tính API và web. Chạy embedding bằng CPU sẽ chậm hơn.

### Điều rút ra

| Câu hỏi nghiên cứu | Trả lời | Bằng chứng |
|---|---|---|
| Nhánh đồ thị có đáng giữ? | **Có**, cho câu hỏi quan hệ | +0,543 (0,460 đến 0,620) trên 200 câu mới; lần đo đầu +0,310 trên 200 câu khác |
| Gộp toàn văn với vector có tốt hơn từng cách? | **Có, nhưng ít**, trên cả hai bộ 300 câu | Bộ vòng 2: hơn `text` 0,022 (0,009 đến 0,037), hơn `vector` 0,018 (0,006 đến 0,030); bộ gốc chưa phân biệt được |
| Vector có giúp với ý như "yên tĩnh", "thoáng mát"? | **Có dấu hiệu**, khi chấm riêng 16 câu ngữ nghĩa | `hybrid` hơn `text` 0,101 (0,018 đến 0,206), đo trước khi sửa luật hiểu câu hỏi |
| Luật hiểu câu hỏi có dùng được với cách nói mới? | **Phần lớn**, sau khi sửa | 93/100 câu khó mới (86% đến 97%); trước khi sửa là 74/100 trên bộ câu khác. Riêng lời từ chối nói theo cách hiếm chỉ đúng 46/69 ở vòng 3 và 30/70 ở vòng 4 |
| Có bắt buộc phải là Neo4j? | **Không**, ở quy mô này | Viết lại bằng SQL cho đúng cùng kết quả trên 17 câu phát triển, 24 ms so với 34 ms |

Dòng cuối là kết quả bất lợi cho thiết kế đã chọn, nhưng được giữ lại trong báo cáo: phép đo chứng minh giá trị của **truy vấn quan hệ**, không phải của riêng Neo4j. Neo4j vẫn được dùng vì đã đạt luật đặt trước và còn phục vụ hình đồ thị, tin liên quan.

### Đọc số liệu cho đúng

- Nhãn dùng cùng trường dữ liệu với bộ lọc. Điểm cao cho thấy hệ thống hiểu đúng câu hỏi và lấy đúng dữ liệu, chưa cho thấy người mua hài lòng.
- Nhãn quan hệ và đồ thị cùng xuất phát từ tọa độ, nên phép đo có lợi cho đồ thị.
- Khuôn câu và câu khó của cả bốn bộ lớn do Claude soạn, cũng là bên viết hệ thống; các bộ từ vòng 2 còn được soạn sau khi sửa luật. Câu của người mua thật có thể khó hơn. Mỗi loại câu quan hệ chỉ có 5 đến 20 khuôn, nên số của từng loại chỉ để tham khảo.
- Phần chấm câu ngữ nghĩa do Claude thực hiện, cũng là bên viết hệ thống, nên có thể thiên lệch.
- 12/12 lượt kịch bản chat là kiểm tra cơ bản. Với cỡ mẫu này, tỷ lệ đạt thật có thể chỉ khoảng 76%. Kịch bản cũng không chấm độ hay của lời tư vấn.

Phương pháp đầy đủ: [docs/evaluation.md](docs/evaluation.md). Số liệu gốc: bộ vòng 4 [sau](evaluation/reports/round4.json) và [trước khi sửa](evaluation/reports/round4_before.json), [bộ vòng 3](evaluation/reports/round3.md) và [bản trước khi sửa](evaluation/reports/round3_before.md), [bộ vòng 2](evaluation/reports/round2.md), [bộ mở rộng](evaluation/reports/extended.md), [tập kiểm tra](evaluation/reports/test.md), [tập phát triển](evaluation/reports/dev.md), [chấm bổ sung](evaluation/reports/judgments.md), [kịch bản chat](evaluation/reports/chat.md).

## Cấu hình

Mọi thiết lập nằm trong `.env`, chép từ [.env.example](.env.example). Giá trị mặc định chạy được ngay.

### Model embedding

| Thiết lập | Mặc định | Ghi chú |
|---|---|---|
| `EMBEDDING_MODEL` | `qwen3-embedding:0.6b` | Chạy tại chỗ qua Ollama. Dùng chung cho tin và câu hỏi, vector 1.024 chiều. Đổi model thì phải dựng lại dữ liệu, và model mới cũng phải ra 1.024 chiều |
| `EMBEDDING_GPU` | `false` | `true` để dùng GPU NVIDIA, cần thêm thiết lập bên dưới |
| `EMBEDDING_THREADS` | `4` | Số nhân CPU dành cho Ollama |

Số liệu đánh giá đo với phiên bản `ac6da0dfba84` của model này.

Để dùng GPU, thêm vào `.env` rồi chạy lại `docker compose up -d`. Với 3.736 tin, ước tính thời gian tạo vector giảm từ 95 phút (CPU, 4 nhân) còn 4 phút (RTX 3050 Ti Laptop):

```ini
EMBEDDING_GPU=true
COMPOSE_PATH_SEPARATOR=:
COMPOSE_FILE=docker-compose.yml:docker-compose.gpu.yml
```

### Model chat

Người dùng chọn nhà cung cấp và nhập khóa trên trang Tư vấn; để trống tên model thì dùng mặc định. Danh sách nằm trong [`provider.py`](src/geoestate/chat/provider.py), ưu tiên model rẻ vì phí tính vào khóa của người dùng.

| Nhà cung cấp | Model mặc định | Đã thử với khóa thật |
|---|---|---|
| `gemini` (mặc định) | `gemini-3.5-flash-lite` | Có, đạt 12/12 lượt kịch bản |
| `openai` | `gpt-6-luna`, tắt suy luận để gọi được công cụ | Chưa |
| `groq` | `openai/gpt-oss-120b` | Chưa |
| `openrouter` | `openai/gpt-6-luna` | Chưa |
| `xai` | `grok-4.7` | Chưa |

- Model phải hỗ trợ gọi công cụ. Nút "Kiểm tra và lưu" gọi thử đúng tham số mà chat sẽ dùng.
- Nhiệt độ và độ dài câu trả lời để theo mặc định của nhà cung cấp.
- Một câu hỏi có tìm tin tốn khoảng 2.700 token, tức khoảng 0,0015 USD với model Gemini mặc định ở thời điểm đo (12/2026).
- `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY` trong `.env` chỉ dành cho lệnh `geoestate chat`. Web và API không đọc chúng.

### Tìm kiếm và dữ liệu

| Tham số | Giá trị | Nơi đặt |
|---|---|---|
| Hằng số RRF, trọng số mong muốn | 60 và 2 | [`rank.py`](src/geoestate/search/rank.py), chọn trên tập phát triển |
| Số tin mỗi nhánh; ngưỡng bắt đầu nới | 100; dưới 5 tin | [`retrieve.py`](src/geoestate/search/retrieve.py), [`service.py`](src/geoestate/search/service.py) |
| Ngưỡng "gần" (km đường đi) | Trạm buýt 0,5 · metro, siêu thị, chợ, công viên 1,5 · trường học 2 · đại học, bệnh viện, trung tâm thương mại 3 | [`catalog.py`](src/geoestate/domain/catalog.py) |
| `DATA_DATE` | `2026-10-04` | `.env`, hiện trên mọi trang có tin |
| Cổng | web 53000, api 58000, postgres 55432, neo4j 57687, ollama 51434 | `.env` và `docker-compose.yml` |

## Giới hạn

**Phạm vi**

- Chỉ có tin **bán** tại TP.HCM theo địa giới sau sáp nhập. Không có tin cho thuê.
- Dữ liệu chốt ngày 04/10/2026 và không tự cập nhật. Tin có thể đã bán hoặc đổi giá.
- Không định giá, không khuyên đầu tư, không thay tư vấn pháp lý.

**Dữ liệu**

- Tiện nghi lấy từ chữ trong tin. Tin không nhắc tới hồ bơi chưa chắc là không có.
- Khoảng cách tới địa điểm có tên tính theo đường chim bay.
- Ảnh tải thẳng từ trang nguồn; nguồn gỡ ảnh thì web hiện hình vẽ thay thế.

**Vận hành**

- Dành cho một người dùng trên máy cá nhân: không có đăng nhập, giới hạn tần suất hay HTTPS. Không đưa nguyên trạng lên mạng công khai.
- Lệnh `evaluate` cần dữ liệu thật nên không chạy lại được từ kho mã này. Người đọc kiểm tra được code tạo nhãn, câu hỏi và báo cáo.

**Hướng cải thiện, chưa làm:** cho người mua thật chấm kết quả, xếp hạng tốt hơn khi câu hỏi nêu hai địa điểm, sửa các cách nói còn sai (cần một bộ câu hỏi mới khác để đo lại), thử các nhà cung cấp LLM còn lại, cập nhật tin định kỳ.

## Bảo mật và quyền riêng tư

- Khóa AI nằm trong trình duyệt và đi kèm từng yêu cầu. Server chuyển tiếp, không lưu và không ghi log.
- Tin đăng và câu trả lời của LLM được coi là nội dung không đáng tin: không vẽ HTML, không mở liên kết lạ.
- Số điện thoại bị xóa khỏi tin; trường liên hệ người đăng không vào hệ thống. Tên người đăng có thể còn trong mô tả.

Chi tiết và các rủi ro còn lại: [docs/security.md](docs/security.md).

## Phát triển

```sh
uv sync
uv run ruff check .
uv run pytest
```

Test cần cơ sở dữ liệu tự bỏ qua khi PostgreSQL hoặc Neo4j không chạy. Chúng dùng database `geoestate_test` và nhãn riêng trong Neo4j, không đụng dữ liệu đang có.

Để sửa web, cần Node.js 24 và API đang chạy. Dừng container `web` trước, vì bản phát triển dùng cùng cổng:

```sh
docker compose stop web
cd web
npm ci
npm run dev        # http://127.0.0.1:53000
npm run lint
npm test
npm run build
npx playwright install chromium
npm run test:e2e   # bản build với API giả, không cần dữ liệu hay khóa AI
```

Đặt `PW_CHANNEL=msedge` hoặc `chrome` để dùng trình duyệt có sẵn thay vì tải Chromium. Khi đổi API, chạy `uv run geoestate openapi` rồi `npm run types`; test báo lỗi nếu quên.

```text
src/geoestate/
├── domain/       Danh mục, địa danh, chuẩn hóa tiếng Việt
├── pipeline/     Từ dữ liệu thô tới PostgreSQL và Neo4j
├── search/       Hiểu câu hỏi, truy xuất, xếp hạng, giải thích
├── chat/         Trợ lý, nhà cung cấp LLM, lọc mã tin
├── api/          Endpoint FastAPI
└── evaluation/   Nhãn, độ đo, báo cáo
web/              Giao diện Next.js và test trình duyệt
evaluation/       Câu hỏi, điểm chấm, báo cáo
data/sample/      24 tin tự viết để chạy thử và test
```

| Tài liệu | Nội dung |
|---|---|
| [SPEC.md](SPEC.md) | Đặc tả, phạm vi, luật đánh giá |
| [docs/data.md](docs/data.md) | Pipeline và cách xử lý lỗi dữ liệu |
| [docs/evaluation.md](docs/evaluation.md) | Phương pháp, kết quả, kết luận về Neo4j |
| [docs/security.md](docs/security.md) | Khóa AI, dữ liệu, rủi ro đã biết |

## Giấy phép

Mã nguồn, tài liệu và tin mẫu dùng giấy phép [MIT](LICENSE). Dữ liệu từ nguồn ngoài giữ giấy phép riêng, liệt kê trong [data/LICENSE.md](data/LICENSE.md):

- Tiện ích mẫu: © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL.
- Phường, xã và ranh giới: [provinces.open-api.vn](https://provinces.open-api.vn), [undertheseanlp/address](https://huggingface.co/undertheseanlp/address) (Apache-2.0), [vietnamese-provinces-database](https://github.com/ThangLeQuoc/vietnamese-provinces-database) (MIT).
