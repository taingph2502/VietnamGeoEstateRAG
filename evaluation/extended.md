# Bộ mở rộng: quy tắc đo

Chốt ở commit `85779dc`, trước khi đo; file này là bản rút gọn. Quy tắc chung, giới hạn và kết quả nằm trong [docs/evaluation.md](../docs/evaluation.md).

Bộ này trả lời hai câu hỏi: đồ thị giúp câu hỏi về địa điểm, dự án và đường nhiều hay ít, và hệ thống hiểu đúng bao nhiêu phần khi gặp cách nói mới.

## Câu hỏi

`extended.json` có 300 câu. Mã băm nhãn: `9b4ae4f1572c923e`.

| Phần | Số câu | Cách tạo |
|---|---:|---|
| Quan hệ | 200 | Tên địa điểm, dự án, đường lấy ngẫu nhiên từ dữ liệu, ghép với 59 khuôn câu. Khoảng 15% câu không dấu |
| Câu khó | 100 | Viết tay: cách nói số và giá, cách gọi khu vực, phủ định, nhiều điều kiện |

- Câu quan hệ có 7 loại: gần một nơi (60), gần hai nơi (25), khoảng cách cụ thể (25), trong dự án (25), gần dự án (25), cùng phường với dự án (15), trên đường (25).
- Trừ các ga metro (cả dữ liệu chỉ có 15 tên), không dùng lại địa điểm, dự án hay đường của bộ gốc.
- Đã bỏ các tên không chỉ rõ một nơi, như "Lotte Mart" hay "Co.opmart".

## Cách đo

- **Số chính 1:** chênh nDCG@10 giữa `hybrid_graph` và `hybrid` trên 200 câu quan hệ. Đồ thị được coi là có ích khi khoảng tin cậy 95% nằm trên 0.
- **Số chính 2:** tỷ lệ câu khó được hiểu đúng mọi điều kiện.
- Kết quả từng loại câu chỉ để tham khảo.
