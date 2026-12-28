# Bộ vòng 3: quy tắc đo

Chốt ở commit `5b23a55`, trước khi đo; file này là bản rút gọn. Quy tắc chung, giới hạn và kết quả nằm trong [docs/evaluation.md](../docs/evaluation.md).

Bộ này chỉ đo hai phần vừa sửa: lời từ chối đứng sau và cách xếp hạng câu gần hai nơi. Nó không thay điểm chung của [bộ vòng 2](round2.md).

## Câu hỏi

`round3.json` có 200 câu. Mã băm nhãn: `1e43e96c0962fdd0`.

- **100 câu gần hai nơi** (`two_places`): 20 khuôn mới, mỗi khuôn 5 câu, tên lấy ngẫu nhiên. Trừ các ga metro, không dùng lại tên của các bộ trước.
- **69 câu có từ chối** (`refusal`): loại nhà, tiện ích, khu vực hoặc dự án mà người hỏi không muốn.
- **31 câu gài** (`no_refusal`): có chữ phủ định hay lời chê nhưng không từ chối thứ đứng cạnh, để bắt lỗi loại nhầm.

## Cách đo

Chạy bản trước khi sửa (`990b6f0`) và bản sau (`16c7556`) trên cùng bộ câu, rồi so từng câu với chính nó bằng `compare_round3.py`.

- **Số chính 1:** chênh nDCG@10 của `hybrid_graph` giữa hai bản trên câu `two_places`.
- **Số chính 2:** tỷ lệ câu `refusal` được hiểu đúng mọi điều kiện, trước và sau.
- **Tác dụng phụ:** tỷ lệ tương tự trên câu `no_refusal`.

## Giới hạn riêng

- Nhãn của câu gần hai nơi lấy điểm của nơi xa hơn, giống ý tưởng của cách xếp hạng mới. Đó là cách hiểu "gần cả hai" của dự án, không phải đánh giá của người dùng.
- Không có cặp nơi nào cách nhau trên 4 km, nên không đo được trường hợp đó.
