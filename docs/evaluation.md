# Đánh giá tìm kiếm

```sh
uv run geoestate evaluate               # tập phát triển, ghi evaluation/reports/dev.md
uv run geoestate evaluate --split test  # tập kiểm tra, chỉ chạy khi chốt mốc
```

Cần cơ sở dữ liệu dựng từ dữ liệu thật và Ollama đang chạy. Lệnh dừng với lỗi nếu một thành phần của chế độ đang đo bị tắt, để báo cáo không ghi nhầm kết quả của bản suy giảm.

## Bộ câu hỏi

[`evaluation/queries.json`](../evaluation/queries.json) có 195 câu: 150 câu của bản cũ và 45 câu mới (25 quan hệ và địa điểm có tên, 10 phủ định, 10 địa danh không tiền tố). Trong mỗi nhóm, cứ ba câu thì câu thứ ba vào tập kiểm tra: 134 câu phát triển, 61 câu kiểm tra.

Khi chuyển 150 câu cũ, các điều kiện sau được khai báo lại cho đúng ý câu hỏi:

- "2 phòng ngủ" là đúng 2; "ít nhất 2 phòng ngủ" là từ 2. Bản cũ coi cả hai là từ 2. Số phòng tắm luôn là "từ".
- `Nhà đất` tách theo chữ trong câu: nhà riêng, nhà phố, nhà mặt tiền, biệt thự.
- "Gần siêu thị" là siêu thị, không gộp với trung tâm thương mại.
- "Gần cao tốc" không có trong danh mục tiện ích, nên nhãn dựa vào chữ trong tin.

## Nhãn

Code tạo nhãn ([`labels.py`](../src/geoestate/evaluation/labels.py)) đọc thẳng bảng tin, không gọi code tìm kiếm và không đọc Neo4j. Nhãn được tính xong trước khi chạy chế độ đầu tiên.

| Loại câu | Điểm |
|---|---|
| Không đạt điều kiện bắt buộc, hoặc phạm điều kiện loại trừ | 0 |
| Có điều kiện mong muốn | 3 nếu đạt tất cả, 2 nếu đạt ít nhất một nửa, còn lại 1 |
| Không có điều kiện mong muốn | 3 |
| Gần địa điểm có tên (đường chim bay) | 3 trong 1 km, 2 trong 2 km, 1 trong 4 km |
| Trong dự án, trên đường, cùng phường | 3 |

Câu hỏi nhiều địa điểm lấy điểm thấp nhất. Tin không có tọa độ không đạt cả "gần" lẫn "không gần".

## Độ đo

- **Thỏa điều kiện @10:** tỷ lệ tin trả về đạt mọi điều kiện bắt buộc và loại trừ.
- **nDCG@10:** so với thứ tự tốt nhất trên toàn bộ dữ liệu.
- **MRR@10:** nghịch đảo thứ hạng của tin đầu tiên đạt từ 2 điểm.
- **Phân tích đúng:** mọi điều kiện hệ thống đọc được khớp với khai báo. Khu vực được so bằng tập tin nằm trong đó.
- **Độ trễ:** một lần gọi tìm kiếm, gồm cả tạo embedding cho câu hỏi, sau một lượt khởi động.
- Chênh lệch giữa hai chế độ có khoảng tin cậy 95% bằng bootstrap theo cặp câu hỏi.

## Kết quả

Số liệu đầy đủ: [tập phát triển](../evaluation/reports/dev.md), [tập kiểm tra](../evaluation/reports/test.md), [Claude chấm bổ sung](../evaluation/reports/judgments.md).

| nDCG@10 | `text` | `vector` | `hybrid` | `hybrid_graph` |
|---|---:|---:|---:|---:|
| Phát triển (134 câu) | 0,913 | 0,911 | 0,923 | 0,981 |
| Kiểm tra (61 câu) | 0,925 | 0,924 | 0,935 | 0,976 |

- **Chưa chứng minh được `hybrid` tốt hơn `text` hay `vector`** bằng nhãn tự động: mọi khoảng tin cậy của mức chênh đều chứa 0. Bộ lọc quyết định phần lớn điểm số, vì các chế độ dùng chung bộ lọc.
- **Lỗi phân tích duy nhất ở tập kiểm tra** là Q153, "gần ga metro Phước Long": hệ thống cộng thêm điểm cho tin gần bất kỳ ga nào. Không sửa luật theo tập kiểm tra.
- Ba chế độ cũ giảm khoảng 0,003 ở tập phát triển so với giai đoạn 3 do một câu, Q173 "cùng phường với dự án Vista Verde": kết quả nay được trộn nhiều dự án thay vì chỉ gồm tin của chính Vista Verde. Tập kiểm tra không đổi.

## Kết luận về Neo4j

**Giữ nhánh đồ thị trong tìm kiếm.** Theo luật ở mục 8.5 của SPEC, trên tập kiểm tra:

| | Chênh `hybrid_graph` − `hybrid` | Khoảng tin cậy 95% |
|---|---:|---:|
| Nhóm quan hệ (8 câu) | +0,310 | 0,114 đến 0,520 |
| Mỗi nhóm còn lại | 0 | 0 đến 0 |

Khoảng tin cậy rộng nhưng nằm hẳn trên 0, nên không cần thêm câu hỏi. Claude chấm bổ sung cùng hướng: +0,486 (0,295 đến 0,683) trên 14 câu quan hệ. `hybrid_graph` là chế độ mặc định.

**Phép đo này chứng minh giá trị của truy vấn quan hệ, chưa chứng minh giá trị của riêng Neo4j.** Thử thay toàn bộ truy vấn Cypher bằng SQL trên các bảng có sẵn trong PostgreSQL, 17 câu quan hệ của tập phát triển trả về đúng cùng danh sách tin, cùng thứ tự; phần truy vấn quan hệ mất 24 ms so với 34 ms (trung vị). Lý do là các đường đi hiện chỉ dài hai, ba bước. Neo4j được giữ vì luật đã đạt và giai đoạn sau cần đồ thị để vẽ và gợi ý tin liên quan, không phải vì PostgreSQL không làm được.

### Cách nhánh đồ thị hoạt động

| Câu hỏi | Đường đi | Xếp theo |
|---|---|---|
| Thuộc dự án, trên đường | dự án → tin | thứ hạng chung |
| Cùng phường với dự án | dự án → tin → phường → tin | thứ hạng chung |
| Gần dự án | dự án → tin → tiện ích → tin | tỷ lệ tiện ích chung |
| Gần địa điểm có tên | địa điểm → tin | khoảng cách chim bay |

- Khoảng cách tới địa điểm có tên luôn so bằng đường chim bay, tính từ tọa độ trong PostgreSQL, vì đồ thị chỉ có 5 tiện ích gần nhất mỗi nhóm của từng tin. Cạnh `NEAR` chỉ bổ sung quãng đường đi vào lời giải thích.
- Bộ lọc được áp trên toàn bộ tin mà nhánh tìm thấy, rồi mới cắt còn 100.
- Nhãn "gần dự án" và "gần địa điểm" cũng tính từ tọa độ, nên phép đo có lợi cho nhánh này.

## Claude chấm bổ sung

```sh
uv run geoestate judge sheet   # xuất bảng chấm vào data/build/, không vào Git
uv run geoestate judge report  # tính điểm từ evaluation/judgments.csv
```

30 câu (16 ngữ nghĩa, 14 quan hệ), 707 cặp, theo [tiêu chí viết trước](../evaluation/judging.md). Ở câu ngữ nghĩa, `hybrid` hơn `text` 0,101 (0,018 đến 0,206), khác với nhãn tự động vốn không đo được các ý như "yên tĩnh"; so với `vector` thì chưa kết luận được. Lệnh báo lỗi nếu tìm kiếm trả về tin chưa được chấm.

### Trọng số đã chọn

Chỉ thử trên tập phát triển, chế độ `hybrid`, ở giai đoạn 3:

| RRF | Mong muốn | nDCG@10 |
|---:|---:|---:|
| 60 | 1 | 0,917 |
| **60** | **2** | **0,926** |
| 60 | 3 | 0,927 |
| 20 | 2 | 0,928 |

Trọng số mong muốn nâng từ 1 lên 2. Hằng số RRF giữ ở 60 vì mức chênh 0,002 quá nhỏ để kết luận.

Thêm câu chỉ dẫn của Qwen3 trước câu hỏi nâng nDCG của `hybrid` khoảng 0,002 (đo trước khi có điểm cho dự án và đường), cũng quá nhỏ nên không dùng.

## Kịch bản hội thoại

`geoestate chat --check` chạy `evaluation/conversations.json` với LLM thật và ghi `evaluation/reports/chat.md`. Mỗi lượt kiểm tra hành vi: có tìm tin hay không, có giữ điều kiện của lượt trước, có dẫn mã tin, có nêu ý bắt buộc, và model có bịa mã tin (mã bịa đã bị loại trước khi tới người dùng nhưng vẫn tính là không đạt). Kịch bản không chấm văn phong hay độ đúng của lời tư vấn.

Test tự động dùng LLM giả với luồng soạn sẵn, nên chỉ chứng minh vòng gọi công cụ và bộ lọc mã tin, không chứng minh model thật cư xử đúng.
