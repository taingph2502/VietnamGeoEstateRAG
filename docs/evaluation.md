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

## Mốc giai đoạn 3

Số liệu đầy đủ: [tập phát triển](../evaluation/reports/dev.md), [tập kiểm tra](../evaluation/reports/test.md).

| nDCG@10 | `text` | `vector` | `hybrid` |
|---|---:|---:|---:|
| Phát triển (134 câu) | 0,917 | 0,914 | 0,926 |
| Kiểm tra (61 câu) | 0,925 | 0,924 | 0,935 |

- **Chưa chứng minh được `hybrid` tốt hơn.** Ở cả hai tập, mọi khoảng tin cậy của mức chênh đều chứa 0. Bộ lọc quyết định phần lớn điểm số, vì ba chế độ dùng chung bộ lọc.
- **Nhóm quan hệ yếu nhất** (0,560 và 0,645). Các câu như "gần công viên Tao Đàn" chỉ khớp bằng chữ. Đây là phần nhánh đồ thị ở giai đoạn 4 phải cải thiện.
- **Lỗi phân tích duy nhất ở tập kiểm tra** là Q153, "gần ga metro Phước Long": hệ thống cộng thêm điểm cho tin gần bất kỳ ga nào. Không sửa luật theo tập kiểm tra.

### Trọng số đã chọn

Chỉ thử trên tập phát triển, chế độ `hybrid`:

| RRF | Mong muốn | nDCG@10 |
|---:|---:|---:|
| 60 | 1 | 0,917 |
| **60** | **2** | **0,926** |
| 60 | 3 | 0,927 |
| 20 | 2 | 0,928 |

Trọng số mong muốn nâng từ 1 lên 2. Hằng số RRF giữ ở 60 vì mức chênh 0,002 quá nhỏ để kết luận.

Thêm câu chỉ dẫn của Qwen3 trước câu hỏi nâng nDCG của `hybrid` khoảng 0,002 (đo trước khi có điểm cho dự án và đường), cũng quá nhỏ nên không dùng.
