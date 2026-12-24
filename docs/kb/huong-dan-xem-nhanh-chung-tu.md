# Xem nhanh chứng từ / bản ghi liên kết (bấm vào mã → cửa sổ bên phải)

Áp dụng cho mọi vai trò. Tính năng có từ lượt cập nhật tháng 12/2026 (UX-LINKPEEK, tài liệu UX-R13-G4-01).

## Xem nhanh là gì
- Trong danh sách, màn hình chi tiết chứng từ, bảng dòng hàng, mục "Chứng từ liên quan" và trang hợp đồng khung, các **mã có gạch chân** (mã chứng từ, mã vật tư, nhà cung cấp, kho, lô, khoa, hợp đồng…) bấm được.
- **Bấm vào mã** → mở **cửa sổ xem nhanh** (cửa sổ nhỏ trượt ra ở **bên phải** màn hình, rộng khoảng 400 px). Màn hình đang làm việc vẫn giữ nguyên, không mất dữ liệu đang nhập.
- Rê chuột lên mã sẽ thấy gợi ý "Xem nhanh — Ctrl+bấm để mở trong tab mới".

## Cửa sổ xem nhanh hiện gì
- Phần đầu: loại chứng từ (vd "YÊU CẦU VẬT TƯ", "ĐƠN MUA HÀNG", "VẬT TƯ"), tên hoặc tiêu đề bản ghi, mã bản ghi, trạng thái (Nháp / Chờ duyệt / Đã duyệt / Đã ghi sổ / Đã hủy…).
- Phần thân: các thông tin chính của bản ghi, ví dụ:
  - Chứng từ (đơn mua, phiếu nhập, yêu cầu vật tư, hóa đơn…): ngày, nhà cung cấp, kho, tổng tiền (dạng 1.600.000 ₫), người lập, trạng thái duyệt.
  - Vật tư: tên, nhóm, đơn vị tính, **Tồn kho** (vd "4.696 Đôi") và **Giá hợp đồng** thấp nhất đang hiệu lực kèm số hợp đồng (vd "8.000 ₫ — HD-2026-IMX-004").
  - Lô: vật tư, hạn dùng, trạng thái KCS, **Tồn của lô**.
  - Nhà cung cấp: tên, mã số thuế, trạng thái.
  - Hợp đồng khung: số hợp đồng, nhà cung cấp, ngày hiệu lực / hết hạn (dd/mm/yyyy), giá trị (₫).
  - Kho: tên kho, loại kho, kho cha.
- Mã nằm trong cửa sổ xem nhanh (vd nhà cung cấp của đơn mua) cũng bấm được: nội dung cửa sổ đổi sang bản ghi đó.
- Ngày hiện dạng dd/mm/yyyy, tiền dạng "1.600.000 ₫".

## Mở màn hình đầy đủ, mở tab mới
- Nút **Xem chi tiết** ở cuối cửa sổ: đóng cửa sổ và mở màn hình chi tiết đầy đủ của bản ghi (để sửa, duyệt, in…).
- Nút mũi tên ra ngoài bên cạnh "Xem chi tiết": mở bản ghi trong **tab mới**.
- **Ctrl + bấm** (máy Mac: **Cmd + bấm**) hoặc **bấm chuột giữa** vào mã: mở thẳng màn hình chi tiết ở **tab mới** của trình duyệt, không mở cửa sổ xem nhanh. **Shift + bấm** mở ở cửa sổ trình duyệt mới.

## Đóng cửa sổ xem nhanh
- Nhấn phím **Esc**, hoặc bấm nút **X** ở góc trên bên phải cửa sổ, hoặc **bấm ra ngoài** cửa sổ (vào màn hình phía sau).
- Chuyển sang trang khác thì cửa sổ cũng tự đóng.

## Trên điện thoại / màn hình nhỏ
- Cửa sổ xem nhanh **phủ toàn màn hình**; nút **Xem chi tiết** nằm ở đáy màn hình; bấm **X** ở góc trên để quay lại.

## Quyền xem và phạm vi kho
- Cửa sổ chỉ hiện bản ghi mà tài khoản được xem — cùng quyền với danh sách và màn hình chi tiết. Không có quyền thì cửa sổ ghi **"Không có quyền xem"** (biểu tượng ổ khóa) và nút Xem chi tiết bị mờ. Bản ghi đã bị xóa → "Không tìm thấy bản ghi".
- Không xem nhanh được tài khoản người dùng, vai trò, cấu hình hệ thống, tệp đính kèm.
- **Tồn kho theo phạm vi kho**: người được giao phạm vi kho / khoa (vd Trưởng khoa, Thủ kho một kho) chỉ thấy tồn trong các kho được giao, không thấy tồn toàn viện.
- **Đếm mù**: khi kho đang có đợt kiểm kê đếm mù, người đếm (Thủ kho, NV kho) không thấy tồn sổ của kho đó trong cửa sổ xem nhanh (số tồn chỉ tính các kho khác; các ô tồn sổ / chênh lệch bị che). Trưởng phòng Vật tư vẫn thấy đủ.
- Trường ẩn, trường bị giới hạn quyền, mật khẩu, mã bí mật không bao giờ hiện trong cửa sổ.

## Ô chọn mã (dropdown) tìm theo mã hoặc tên
- Ở các ô chọn liên kết (Vật tư, Nhà cung cấp, Kho, Khoa, Lô, Hợp đồng khung, Hóa đơn mua…), gõ **một phần mã hoặc một phần tên** đều tìm được (vd gõ "syr" hoặc "bơm tiêm" đều ra VTTH-SYR-5ML).
- Danh sách gợi ý hiện cả mã và tên (vật tư kèm tình trạng số đăng ký; lô kèm hạn dùng; kho kèm kho cha; hóa đơn mua kèm số hóa đơn NCC, số tiền còn nợ, hạn thanh toán). Kết quả khớp đúng mã / tên đứng đầu.
- Hợp đồng khung tìm được theo mã, số hợp đồng, mã hoặc tên nhà cung cấp, mã hoặc tên vật tư trong hợp đồng.
- Không có quyền xem loại bản ghi đó thì ô chọn báo không có quyền thay vì danh sách trống.

## Tên gọi "Yêu cầu vật tư" (YCVT)
- Chứng từ kho / khoa đề xuất mua hàng nay gọi thống nhất là **Yêu cầu vật tư** (viết tắt YCVT; trước đây gọi là "Yêu cầu mua" / "Đề nghị mua"). Danh sách: menu Dự trù & gọi hàng → **Yêu cầu vật tư** ([Yêu cầu vật tư](/supplycore/list/SC%20Material%20Request)).
- Trên một YCVT đã duyệt: nút **Tạo Đơn mua (PO)** (hệ thống tự chọn hợp đồng khung giá tốt nhất) và nút **Gộp nhiều yêu cầu vật tư thành PO** (mở màn "Gộp yêu cầu vật tư" để tự chọn NCC / nguồn và gộp nhiều YCVT vào một đơn mua).
- Cửa sổ xem nhanh của YCVT có tiêu đề "YÊU CẦU VẬT TƯ".

## Câu hỏi thường gặp
- *Bấm vào mã mà không thấy gì?* — Chỉ mã có gạch chân mới xem nhanh được; mã của tài khoản người dùng / cấu hình hệ thống không xem nhanh.
- *Muốn mở nhiều chứng từ cùng lúc để so sánh?* — Ctrl + bấm (Cmd + bấm trên Mac) hoặc bấm chuột giữa từng mã để mở mỗi chứng từ ở một tab.
- *Tồn kho trong cửa sổ xem nhanh khác màn Tồn kho?* — Cửa sổ xem nhanh tính theo phạm vi kho của người xem và bỏ kho đang đếm mù (với người đếm); màn Tồn kho cũng lọc theo phạm vi, nên so cùng kho sẽ khớp.
- Xem thêm: Hướng dẫn sử dụng mục 1.2.8 "Xem nhanh bản ghi liên kết".
