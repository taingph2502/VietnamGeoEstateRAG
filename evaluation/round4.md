# Bộ câu hỏi vòng 4: quy tắc đo

Viết và commit **trước** khi chạy phần hiểu câu hỏi trên bất kỳ câu nào của bộ này.

## Vì sao cần

Ở vòng 3, 19/69 lời từ chối vẫn bị hiểu ngược thành muốn. Thay vì thêm luật cho từng cách nói, commit
`ab2b527` thêm một bước nghi ngờ: thứ nào có lời phủ định chưa giải thích được ở quanh thì không coi là
muốn, cũng không loại, và hệ thống báo cho người dùng. Bước này được chỉnh trên các bộ câu trước (kể cả
vòng 3) nên cần câu mới để đo cả lợi ích lẫn cái giá.

## Bộ câu hỏi

`round4.json` có 140 câu viết tay, do `draft_round4.py` tạo ra. Mã băm của file khi chốt: `9040cabc4e318541`.

- **70 câu có từ chối** (`refusal`): loại nhà, tiện ích, khu vực hoặc dự án.
- **70 câu gài** (`no_refusal`): có chữ phủ định, lời chê hoặc từ dễ nhầm, nhưng mọi thứ được khai báo
  đều là điều muốn.
- Mỗi câu có ít nhất 3 tin đúng. Không trùng câu nào của các bộ trước.

## Cách đo

Chạy `refusals.py` **một lần** cho mỗi bản code: trước (`6137181`) và sau (`ab2b527`), rồi so bằng
`compare_refusals.py`. Chỉ đo phần hiểu câu hỏi, không đo xếp hạng.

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
- Không sửa code, câu hỏi hay nhãn sau khi thấy kết quả. Kết quả được công bố dù tốt hay xấu.

## Điều bộ này không chứng minh

- Claude viết cả luật lẫn câu hỏi, và viết câu sau khi sửa luật.
- Bộ này cố ý dồn các câu khó. Tỷ lệ ở đây không phải tỷ lệ gặp trong câu hỏi thường ngày.
