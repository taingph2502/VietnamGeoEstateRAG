# VietnamGeoEstateRAG

**Tìm nhà đang rao bán tại TP.HCM bằng ngôn ngữ tự nhiên, biết rõ thêm các thông tin lân cận như dịch vụ ở gần, tình trạng khu vực, ..., kèm với lý do tại sao từng tin được chọn.**

Người mua nhà nghĩ bằng câu như "căn hộ 2 phòng ngủ khoảng 4 tỷ, gần trường học, không gần chợ", còn các trang rao bán bắt họ chuyển câu đó thành hàng loạt ô lọc. Hệ thống này đọc thẳng câu hỏi, tách nó thành các điều kiện sửa được, rồi tìm bằng ba cách cùng lúc: toàn văn, vector và đồ thị. Mỗi kết quả đi kèm bằng chứng lấy từ dữ liệu. Tích hợp trợ lý AI chạy trên cùng công cụ tìm kiếm.

![Trang kết quả: các điều kiện hệ thống hiểu được từ câu hỏi, và lý do chọn từng tin](docs/search.png)

## 1. Chức năng

| Nhóm               | Làm được gì                                                                                                             |
| ------------------ | ----------------------------------------------------------------------------------------------------------------------- |
| **Tìm kiếm**       | Hiểu giá, diện tích, số phòng, loại nhà, khu vực mới và cũ, tiện ích, phủ định, tên dự án, đường, ga, trường, công viên |
| **Giải thích**     | Hiện cách hiểu câu hỏi, bằng chứng của từng điều kiện, điều kiện nào đã phải nới, điều gì hệ thống không chắc           |
| **Chi tiết tin**   | Khoảng cách tới 9 nhóm tiện ích, đồ thị quan hệ, tin liên quan kèm lý do                                                |
| **Tư vấn**         | Chat bằng khóa AI của bạn; trợ lý tự tìm và đọc tin, mỗi tin được nhắc tới là một liên kết                              |
| **Lưu và so sánh** | So sánh 2 đến 4 tin cạnh nhau, đánh dấu giá thấp nhất và diện tích lớn nhất                                             |
| **Chịu lỗi**       | Neo4j hoặc Ollama tắt thì vẫn tìm được, và giao diện nói rõ phần nào đang thiếu                                         |

![Đồ thị quan hệ quanh một tin: tiện ích gần nhất, đường, phường, quận cũ và các tin liên quan](docs/graph.png)

## 2. Kiến trúc

![Kiến trúc: trình duyệt gọi web, web gọi API; API đọc PostgreSQL, Neo4j, Ollama và gọi LLM bằng khóa của người dùng](docs/architecture.svg)

Nét đứt là thành phần không bắt buộc: khi chúng tắt, tìm kiếm vẫn chạy và báo rõ phần bị thiếu.

| Quyết định thiết kế                        | Lý do                                                                                      |
| ------------------------------------------ | ------------------------------------------------------------------------------------------ |
| Hiểu câu hỏi bằng luật, không dùng LLM     | Cùng câu hỏi luôn cho cùng kết quả, không tốn phí, và người dùng sửa được từng điều kiện   |
| PostgreSQL là nguồn chuẩn, Neo4j nạp từ đó | Đồ thị hỏng thì dựng lại được, và tìm kiếm từ chối đồ thị lệch bản với PostgreSQL          |
| Lọc trước khi giới hạn số lượng            | Tin đúng điều kiện không bị loại chỉ vì đứng sau vị trí 100                                |
| Quét vector chính xác, không dùng HNSW     | Vài nghìn tin là đủ nhỏ, và không mất kết quả khi có bộ lọc                                |
| Agent tự viết, hai công cụ chỉ đọc         | Đủ cho bài toán, dễ kiểm thử, và chỉ dẫn độc hại chèn trong tin không gây ra hành động nào |

## 3. Quy trình

### 3.1 Từ dữ liệu thô tới cơ sở dữ liệu

Một lệnh `geoestate data build` chạy cả năm bước. Dừng giữa chừng trước khi nạp xong PostgreSQL thì dữ liệu cũ còn nguyên.

![Pipeline năm bước, từ dữ liệu thô tới PostgreSQL và Neo4j, kèm số lượng sau mỗi bước](docs/pipeline.svg)

### 3.2 Từ câu hỏi tới kết quả

![Luồng tìm kiếm: hiểu câu hỏi, lọc, ba nhánh truy xuất, xếp hạng, nới điều kiện và giải thích](docs/search-flow.svg)

Tin đạt mọi điều kiện luôn đứng trước tin đã nới. Loại nhà, số phòng, điều kiện loại trừ và bộ lọc trên giao diện không bao giờ bị nới.

### 3.3 Từ câu chat tới câu trả lời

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

## 4. Đánh giá

Mỗi thành phần tìm kiếm phải chứng minh đóng góp bằng số đo.

### 4.1 Cách đo

| Bộ câu hỏi                        | Số câu | Dùng để                                                                                 |
| --------------------------------- | -----: | --------------------------------------------------------------------------------------- |
| Gốc                               |    195 | Phát triển (134 câu) và kiểm tra (61 câu). Trọng số chỉ được chỉnh trên phần phát triển |
| [Mở rộng](evaluation/extended.md) |    300 | Lần đo đầu trên câu mới: 200 câu quan hệ, 100 câu khó viết tay. Sau đó dùng để sửa lỗi  |
| [Vòng 2](evaluation/round2.md)    |    300 | Điểm chung sau khi sửa, cùng cơ cấu với bộ mở rộng                                      |
| [Vòng 3](evaluation/round3.md)    |    200 | Câu gần hai nơi và câu phủ định, so code trước và sau                                   |
| [Vòng 4](evaluation/round4.md)    |    140 | Lời từ chối không chắc nghĩa và câu gài, so code trước và sau                           |

- **Chốt trước khi đo:** quy tắc của bốn bộ sau được commit trước, rồi mỗi bản code chạy đúng một lần.
- **Nhãn tự động** tính thẳng từ bảng tin, không gọi code tìm kiếm, không đọc Neo4j, và chốt trước khi chạy.
- **Bốn chế độ** chạy trên cùng câu hỏi và cùng bộ lọc, để thấy riêng đóng góp của từng nhánh.
- **Khoảng tin cậy 95%** bằng bootstrap theo cặp câu hỏi cho mọi so sánh; ở hai bộ 300 câu thì lấy mẫu theo khuôn câu.
- **Tái lập:** báo cáo ghi mã băm của dữ liệu, của nhãn và phiên bản model. Chạy lại tập phát triển ở phiên bản này cho đúng cùng điểm chất lượng.

### 4.2 Kết quả

nDCG@10 trên bộ vòng 2, là số nên dùng để đánh giá chung (đo trước hai lần sửa ở vòng 3 và 4):

| Chế độ                                     | Câu quan hệ (200) | Câu khó (100) |    p50 |    p95 |
| ------------------------------------------ | ----------------: | ------------: | -----: | -----: |
| `text`: toàn văn                           |             0,378 |         0,893 |  20 ms |  34 ms |
| `vector`: vector                           |             0,351 |         0,961 | 126 ms | 157 ms |
| `hybrid`: toàn văn và vector               |             0,380 |         0,956 | 148 ms | 179 ms |
| **`hybrid_graph`: thêm đồ thị** (mặc định) |         **0,923** |     **0,956** | 168 ms | 267 ms |

Theo từng loại câu của bộ vòng 2:

| Loại câu                               | Số câu | `hybrid` | `hybrid_graph` | Hiểu đúng |
| -------------------------------------- | -----: | -------: | -------------: | --------: |
| Gần một nơi có tên                     |     60 |    0,151 |          0,940 |     57/60 |
| Gần hai nơi                            |     25 |    0,117 |          0,772 |     25/25 |
| Cách một nơi dưới X km                 |     25 |    0,091 |          0,922 |     24/25 |
| Trong dự án                            |     25 |    0,980 |          0,980 |     25/25 |
| Gần dự án                              |     25 |    0,335 |          0,871 |     25/25 |
| Cùng phường với dự án                  |     15 |    0,256 |          0,967 |     15/15 |
| Trên đường                             |     25 |    1,000 |          1,000 |     24/25 |
| Cách nói số và giá ("4 tỷ tới 4 tỷ 8") |     30 |    0,952 |          0,952 |     27/30 |
| Cách gọi khu vực ("quận Bảy")          |     25 |    0,997 |          0,997 |     24/25 |
| Phủ định ("né chợ ra giùm")            |     20 |    0,900 |          0,900 |     18/20 |
| Nhiều điều kiện                        |     25 |    0,963 |          0,963 |     24/25 |

Cột "Hiểu đúng" chỉ xét điều kiện lọc. Hệ thống nhận sót tên địa điểm hoặc hiểu "gần dự án" thành "trong dự án" thì lỗi hiện ở nDCG.

Phần sửa sau vòng 2, đo trên bộ vòng 3 và vòng 4. Trong ngoặc là khoảng tin cậy 95%:

| Điều đo được                                        | Số câu | Trước |                              Sau |
| --------------------------------------------------- | -----: | ----: | -------------------------------: |
| Vòng 3: gần hai nơi, nDCG@10                        |    100 | 0,770 | **0,915** (tăng 0,111 đến 0,181) |
| Vòng 3: câu có lời từ chối, hiểu đúng mọi điều kiện |     69 |   42% |            **67%** (55% đến 77%) |
| Vòng 4: lời từ chối bị hiểu ngược thành muốn        |     70 |   53% |            **20%** (12% đến 31%) |
| Vòng 4: câu gài mất một mong muốn thật (cái giá)    |     70 |    4% |                  7% (3% đến 16%) |

Ở vòng 4, phần giảm đến từ việc bỏ qua điều không chắc và báo cho người dùng; số lời từ chối được loại đúng vẫn là 30/70.

Độ trễ đo trên Ryzen 7 5800H với embedding chạy bằng GPU RTX 3050 Ti, không tính API và web. Chạy embedding bằng CPU sẽ chậm hơn.

### 4.3 Điều rút ra

| Câu hỏi nghiên cứu                                 | Trả lời                                          | Bằng chứng                                                                                                                              |
| -------------------------------------------------- | ------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------- |
| Nhánh đồ thị có đáng giữ?                          | **Có**, cho câu hỏi quan hệ                      | +0,543 (0,460 đến 0,620) trên 200 câu mới; lần đo đầu +0,310 trên 200 câu khác                                                          |
| Gộp toàn văn với vector có tốt hơn từng cách?      | **Có, nhưng ít**, trên cả hai bộ 300 câu         | Bộ vòng 2: hơn `text` 0,022 (0,009 đến 0,037), hơn `vector` 0,018 (0,006 đến 0,030); bộ gốc chưa phân biệt được                         |
| Vector có giúp với ý như "yên tĩnh", "thoáng mát"? | **Có dấu hiệu**, khi chấm riêng 16 câu ngữ nghĩa | `hybrid` hơn `text` 0,101 (0,018 đến 0,206), đo trước khi sửa luật hiểu câu hỏi                                                         |
| Luật hiểu câu hỏi có dùng được với cách nói mới?   | **Phần lớn**, trừ lời từ chối                    | 93/100 câu khó mới (86% đến 97%); lần đo đầu là 74/100 trên bộ câu khác. Lời từ chối nói theo cách hiếm: 46/69 ở vòng 3, 30/70 ở vòng 4 |
| Có bắt buộc phải là Neo4j?                         | **Không**, ở quy mô này                          | Viết lại bằng SQL cho đúng cùng kết quả trên 17 câu phát triển, 24 ms so với 34 ms                                                      |

## 5. Cài đặt và sử dụng

### 5.1 Cài đặt

```sh
cp .env.example .env
docker compose up -d --build --wait
uv run geoestate data build --sample
```

Mở <http://127.0.0.1:53000> và thử "căn hộ 2 phòng ngủ có hồ bơi gần trường học". Lần đầu phải tải image và model embedding (khoảng 640 MB).

Mặc định embedding chạy bằng CPU. Máy có GPU NVIDIA thì đặt `EMBEDDING_GPU=true` trong `.env` và chạy `docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build --wait`.

### 5.2 Sử dụng

#### 5.2.1 Trên web

| Trang       | Việc làm ở đó                                               |
| ----------- | ----------------------------------------------------------- |
| `/`         | Gõ câu hỏi, bỏ từng điều kiện bị hiểu sai, thêm bộ lọc      |
| `/tin/[id]` | Xem ảnh, mô tả, tiện ích quanh nhà, đồ thị và tin liên quan |
| `/tu-van`   | Nhập khóa AI rồi trò chuyện về các tin đang hiển thị        |
| `/da-luu`   | So sánh các tin đã lưu                                      |

Vài câu hỏi để thử, với dữ liệu mẫu:

| Câu hỏi                             | Điều hệ thống phải hiểu                                               |
| ----------------------------------- | --------------------------------------------------------------------- |
| "căn hộ khoảng 5 tỷ, không gần chợ" | "Khoảng" là ±30%, càng gần 5 tỷ càng tốt; "không gần chợ" là loại trừ |
| "nhà riêng ở Bình Thạnh"            | Bình Thạnh vừa là phường mới, vừa là quận cũ: tìm cả hai              |
| "nhà gần dự án Vườn Xanh Mẫu"       | Phải đi qua đồ thị: dự án, tiện ích quanh dự án, rồi tới tin khác     |
| "căn hộ cho thuê ở Quận 7"          | Nói rõ hệ thống chỉ có tin bán, không trả tin thay thế                |

#### 5.2.2 Bằng dòng lệnh

```console
$ uv run geoestate search "nhà gần dự án Vườn Xanh Mẫu"
Hiểu là: Nhà đất; Gần dự án Vườn Xanh Mẫu

1. Giảm 1 tỷ! Biệt thự sân vườn khu nam, có hồ bơi riêng
   Nhà biệt thự, liền kề, 32 tỷ, 250 m², 5 phòng ngủ, ở Phường Tân Hưng (Quận 7 cũ).
   Chung 20/20 tiện ích lân cận với dự án Vườn Xanh Mẫu.
   https://example.com/tin/90000005
```

| Lệnh `uv run geoestate …` | Công dụng                                                                    |
| ------------------------- | ---------------------------------------------------------------------------- |
| `data build --sample`     | Dựng cơ sở dữ liệu từ dữ liệu mẫu; bỏ `--sample` để dùng `data/raw`          |
| `search "câu hỏi"`        | Tìm tin                                                                      |
| `chat "câu hỏi"`          | Hỏi trợ lý bằng khóa trong `.env`; bỏ trống câu hỏi để trò chuyện nhiều lượt |
| `evaluate`                | Đo chất lượng tìm kiếm trên dữ liệu thật                                     |
| `serve`                   | Chạy API ngoài Docker, tài liệu tương tác ở `/docs`                          |

#### 5.2.3 Qua API

```sh
curl http://127.0.0.1:58000/search \
  -H 'content-type: application/json' \
  -d '{"query": "căn hộ gần trường học", "filters": {"price_max": 8}, "limit": 5}'
```

Phản hồi gồm `conditions` (cách hiểu câu hỏi), `results` (tin kèm `met` và `relaxed`, mỗi mục có bằng chứng), `relaxations`, `notes`, `data_date` và `degraded` (thành phần đang tắt).

<details>
<summary>Danh sách endpoint</summary>

| Endpoint                     | Công dụng                                                                                       |
| ---------------------------- | ----------------------------------------------------------------------------------------------- |
| `POST /search`               | Tìm bằng câu hỏi và bộ lọc; `removed` bỏ điều kiện hệ thống hiểu sai, theo `key` trong phản hồi |
| `GET /listings/{id}`         | Chi tiết tin và tiện ích quanh tin                                                              |
| `GET /listings/{id}/related` | Tin liên quan kèm lý do                                                                         |
| `GET /listings/{id}/graph`   | Nút và cạnh để vẽ đồ thị quanh tin                                                              |
| `POST /chat`                 | Chat dạng SSE: `status`, `search`, `text`, rồi `done` hoặc `error`                              |
| `POST /llm/check`            | Kiểm tra khóa AI, model và khả năng gọi công cụ                                                 |
| `GET /filters`               | Danh mục cho bộ lọc, nhà cung cấp AI, ngày dữ liệu                                              |
| `GET /health`, `GET /ready`  | Trạng thái; `ready` nêu thành phần đang tắt                                                     |

Khóa AI gửi trong header `X-LLM-Provider`, `X-LLM-Key`, `X-LLM-Model`. Lỗi luôn có dạng `{"code", "message"}`.

</details>
