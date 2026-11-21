# Chấm bổ sung bởi Claude

30 câu hỏi, 707 cặp câu hỏi và tin, thang 0/1/2 theo [tiêu chí](../judging.md). **Người chấm là Claude, cũng là bên xây hệ thống, nên điểm có thể thiên lệch.** Bảng này không thay luật giữ Neo4j dựa trên nhãn tự động.

Bảng chấm giấu tên chế độ và xáo thứ tự tin, nhưng việc chấm không mù hoàn toàn: trong lúc phát triển, người chấm đã thấy một số kết quả của `hybrid_graph` cho vài câu quan hệ.

## Câu ngữ nghĩa (16 câu)

| Chế độ | nDCG@10 | Điểm trung bình @10 |
|---|---:|---:|
| `text` | 0,650 | 1,319 |
| `vector` | 0,740 | 1,450 |
| `hybrid` | 0,751 | 1,512 |
| `hybrid_graph` | 0,751 | 1,512 |

| So sánh nDCG@10 | Chênh trung bình | Khoảng tin cậy 95% |
|---|---:|---:|
| `hybrid` − `text` | 0,101 | 0,018 đến 0,206 |
| `hybrid` − `vector` | 0,010 | -0,099 đến 0,112 |
| `hybrid_graph` − `hybrid` | 0,000 | 0,000 đến 0,000 |

## Câu quan hệ (14 câu)

| Chế độ | nDCG@10 | Điểm trung bình @10 |
|---|---:|---:|
| `text` | 0,495 | 0,907 |
| `vector` | 0,422 | 0,814 |
| `hybrid` | 0,465 | 0,871 |
| `hybrid_graph` | 0,951 | 1,807 |

| So sánh nDCG@10 | Chênh trung bình | Khoảng tin cậy 95% |
|---|---:|---:|
| `hybrid` − `text` | -0,029 | -0,122 đến 0,043 |
| `hybrid` − `vector` | 0,043 | -0,029 đến 0,133 |
| `hybrid_graph` − `hybrid` | 0,486 | 0,295 đến 0,683 |
