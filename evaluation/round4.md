# Bộ vòng 4: quy tắc đo

Chốt ở commit `d24dc0e`, trước khi đo; file này là bản rút gọn. Quy tắc chung, giới hạn và kết quả nằm trong [docs/evaluation.md](../docs/evaluation.md).

Bộ này đo lợi ích và cái giá của bước nghi ngờ: thứ nào có lời phủ định chưa giải thích được ở quanh thì không coi là muốn, cũng không loại, và hệ thống báo cho người dùng.

## Câu hỏi

`round4.json` có 140 câu viết tay, không trùng câu nào của các bộ trước. Mã băm của file: `9040cabc4e318541`.

- **70 câu có từ chối** (`refusal`): loại nhà, tiện ích, khu vực hoặc dự án.
- **70 câu gài** (`no_refusal`): có chữ phủ định, lời chê hoặc từ dễ nhầm, nhưng mọi thứ được khai báo đều là điều muốn.

## Cách đo

Chạy `refusals.py` cho bản trước (`6137181`) và bản sau (`ab2b527`), rồi so bằng `compare_refusals.py`. Chỉ đo phần hiểu câu hỏi, không đo xếp hạng.

Mỗi câu từ chối thuộc một trong bốn loại, xét theo thứ tệ nhất trong câu:

| Loại | Nghĩa |
|---|---|
| đúng | Mọi thứ bị từ chối đều được loại |
| bỏ, có báo | Có thứ không được loại, nhưng không coi là muốn, và người dùng được báo |
| bỏ, không báo | Như trên nhưng không có lời báo |
| ngược | Có thứ bị từ chối lại được coi là muốn |

- **Số chính 1, lợi ích:** tỷ lệ câu `refusal` bị hiểu ngược, trước và sau.
- **Số chính 2, cái giá:** tỷ lệ câu `no_refusal` mất ít nhất một mong muốn, trước và sau.
- Giá, diện tích và số phòng không tính, vì bước nghi ngờ không đụng tới chúng.

## Giới hạn riêng

Bộ này cố ý dồn các câu khó. Tỷ lệ ở đây không phải tỷ lệ gặp trong câu hỏi thường ngày.
