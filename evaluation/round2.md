# Bộ vòng 2: quy tắc đo

Chốt ở commit `cca832c`, trước khi đo; file này là bản rút gọn. Quy tắc chung, giới hạn và kết quả nằm trong [docs/evaluation.md](../docs/evaluation.md).

Bốn nhóm lỗi mà [bộ mở rộng](extended.md) chỉ ra đã được sửa dựa trên chính bộ đó, nên cần câu mới để đo xem phần sửa có dùng được cho câu chưa gặp không.

## Câu hỏi

`round2.json` có 300 câu, cùng cơ cấu với bộ mở rộng: 200 câu quan hệ và 100 câu khó viết tay. Mã băm nhãn: `bfefd67eac847b6b`.

- 78 khuôn câu quan hệ và 100 câu khó đều mới, không trùng khuôn hay câu nào của bộ mở rộng.
- Trừ các ga metro, không dùng lại địa điểm, dự án hay đường của hai bộ trước.
- Một phần tên bệnh viện và đại học được viết tắt (BV, ĐH) hoặc bỏ "Thành phố Hồ Chí Minh".

## Cách đo

Đo code ở commit `6221040`.

- **Số chính 1:** chênh nDCG@10 giữa `hybrid_graph` và `hybrid` trên 200 câu quan hệ.
- **Số chính 2:** tỷ lệ câu khó được hiểu đúng mọi điều kiện.
- So với bộ mở rộng chỉ để tham khảo, vì hai bộ khác câu và độ khó có thể khác.

## Giới hạn riêng

Khi sửa lỗi, Claude có tự thử vài chục câu; một số từ trong đó, như "loanh quanh" và "kế bên", cũng có trong khuôn câu ở đây.
