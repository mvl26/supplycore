# Bổ sung chứng từ phiếu nhập và điều chỉnh dự trù khoa (hành vi giao diện thật)

## Khung "Chứng từ nhận hàng" trên phiếu nhập (SC Purchase Receipt)

- Nút "Bổ sung chứng từ" (hiện khi hồ sơ chưa "Đủ") cuộn tới khung **Chứng từ nhận hàng** ngay trên trang phiếu nhập.
- Mỗi dòng chứng từ có: ô tích **đã nhận**, ô **Số chứng từ**, nút **Tải tệp** (chọn PDF / ảnh), liên kết **Xem tệp** khi đã có tệp. Không có ô Ghi chú trên khung này.
- Khung **tự lưu**: tích / bỏ tích, gõ Số chứng từ (tự lưu sau khi ngừng gõ chưa tới 1 giây hoặc khi rời ô), tải tệp. Không cần bấm nút Lưu của phiếu.
- Tải tệp xong dòng tự chuyển "đã nhận"; nhãn khung chuyển "Đủ" khi đủ mọi chứng từ.
- Sửa Số chứng từ sau khi đã tải tệp **không** làm mất tệp hay cờ đã nhận. Chỉ khi **bỏ tích đã nhận** thì tệp mới bị gỡ khỏi dòng.
- Thiếu chứng từ bắt buộc thì đề nghị thanh toán của hóa đơn từ phiếu nhập này bị chặn ("phiếu nhận thiếu chứng từ").

## Điều chỉnh số duyệt dự trù khoa (SC Department Forecast)

- Trình tự: khoa lập phiếu → **Trưởng khoa duyệt và gửi phòng VT** (cột Duyệt được điền sẵn bằng số Dự trù) → phòng Vật tư sửa cột **Duyệt** dòng cần giảm và ghi cột **Lý do điều chỉnh** → bấm **Lưu** → bấm **Phòng VT điều chỉnh xong**.
- Phải bấm Lưu trước: nếu còn thay đổi chưa lưu, hệ thống báo "Còn thay đổi chưa lưu — bấm Lưu … trước khi bấm …" và không chạy lệnh.
- Giảm số Duyệt thấp hơn Dự trù mà không ghi Lý do điều chỉnh thì bị chặn "Dòng N (mã): giảm số lượng phải ghi lý do".
- Không sửa gì (hoặc để Duyệt = 0 mà không ghi lý do) thì coi như không điều chỉnh: Duyệt = Dự trù.
- Sau khi gửi phòng VT, khoa chỉ xem phiếu, không sửa. Nút "Trưởng khoa duyệt…" chỉ hiện cho Trưởng khoa của khoa đó và Trưởng phòng; "Phòng VT điều chỉnh xong" chỉ hiện cho phòng Vật tư.
- Trưởng phòng xóa được phiếu khoa nháp (cả khi đã gửi phòng VT) nếu đợt tổng hợp chưa duyệt; xóa đợt tổng hợp nháp thì các phiếu khoa tự được gỡ khỏi đợt.

## Phiếu xuất có dòng "Bỏ qua FEFO"

- "Bỏ qua FEFO" và "Lý do bỏ qua FEFO" là **cột ngay trên bảng Chi tiết** của phiếu kho, không cần mở chi tiết dòng.
- Thủ kho lưu nháp được; chỉ Trưởng phòng VT / Trưởng khoa Dược ghi sổ được (trang hiện dòng nhắc cho người khác).

## Xóa phiếu chuyển kho nháp và lập lại

- Yêu cầu chuyển kho đã duyệt, thủ kho bấm **Xuất kho (tạo phiếu chuyển)** thì phần mềm tạo một phiếu kho NHÁP và ghi phiếu đó vào yêu cầu. Yêu cầu vẫn ở trạng thái Đã duyệt cho tới khi phiếu chuyển được ghi sổ (hai bước: sang Đang chuyển / Chờ nhận; một bước: sang Đã nhận).
- Muốn bỏ phiếu nháp để lập lại: mở phiếu (nút **Xem phiếu chuyển** trên yêu cầu) → bấm **Xóa nháp**. Phần mềm tự gỡ liên kết trên yêu cầu; yêu cầu hiện lại nút **Xuất kho (tạo phiếu chuyển)**.
- Lịch sử: trước bản sửa ngày 21/12/2026 phiếu nháp KHÔNG xóa được vì yêu cầu chuyển kho còn liên kết tới phiếu (thông báo "Không xóa / hủy được Phiếu kho … vì Yêu cầu chuyển kho … đang liên kết"). Nguyên nhân không phải do thiếu quyền hay phiếu của người khác. Nay đã gỡ liên kết tự động khi xóa nháp, kể cả khi yêu cầu đã bị hủy.
- Phiếu chuyển đã ghi sổ thì không xóa; Trưởng phòng VT hủy phiếu, yêu cầu trở về Đã duyệt và lập lại phiếu được.

## Dự trù Quý — chọn kỳ

- Loại **Quý** chỉ chọn Kỳ Quý 1 – Quý 4 (ô Kỳ không hiện "Cả năm"); loại **Năm** tự nhận Kỳ "Cả năm". Mỗi khoa một phiếu Quý cho mỗi quý của một năm; cần thêm thì lập loại **Bổ sung**.
