# Xử lý chênh lệch hóa đơn điện tử (HĐĐT) — ai được ghi nhận, từ khi nào

Cập nhật 24/12/2026 (UX-R11-G4-03, quyết định BA Q11).

## Hai cách xử lý HĐĐT chênh lệch

Trên HĐĐT ở trạng thái **Chênh lệch**, người xử lý chọn ô **Xử lý chênh lệch** và nhập **Ghi chú xử lý** (bắt buộc):

- **Yêu cầu NCC điều chỉnh**: Kế toán hoặc Kế toán trưởng chọn được. Hệ thống gửi email đề nghị điều chỉnh cho NCC (nếu đã cấu hình email gửi đi).
- **Ghi nhận có duyệt KTT**: chấp nhận chênh lệch và sinh hóa đơn mua. Hóa đơn mua sinh ra bị **giữ thanh toán** đến khi Kế toán trưởng gỡ, có ghi người ghi nhận và thời điểm ghi nhận.

## Quy tắc "chỉ Kế toán trưởng được Ghi nhận có duyệt KTT"

- Áp dụng **từ 23/12/2026 khoảng 10:00** (bản cập nhật theo quyết định BA Q11). Từ thời điểm này, vai khác chọn "Ghi nhận có duyệt KTT" sẽ bị chặn với câu "Chỉ Kế toán trưởng được Ghi nhận có duyệt KTT…".
- **Trước thời điểm đó**, Kế toán được phép tự ghi nhận. Các HĐĐT do Kế toán ghi nhận trước mốc này là hợp lệ theo quy tắc cũ, **không phải vi phạm**.
- Khi kiểm tra ai đã ghi nhận chênh lệch, so **thời điểm ghi nhận** (lúc bấm xử lý, không phải ngày hóa đơn) với mốc áp dụng quy tắc. Chỉ coi là bất thường khi người không phải Kế toán trưởng ghi nhận sau mốc này.

## Tra cứu

- Danh sách **Hóa đơn điện tử đầu vào** (menu Kế toán); lọc theo ô **Xử lý chênh lệch** và **Người xử lý**.
- Hóa đơn mua sinh từ HĐĐT ghi nhận có duyệt KTT có ô **KTT ghi nhận chênh lệch HĐĐT** và **Thời điểm KTT ghi nhận** (hóa đơn ghi nhận trước mốc quy tắc không có hai ô này; thời điểm lấy theo lúc sinh hóa đơn mua).
- Trợ lý AI trả lời câu "ai ghi nhận chênh lệch HĐĐT" bằng đủ danh sách, có thời điểm ghi nhận và mốc áp dụng quy tắc.
