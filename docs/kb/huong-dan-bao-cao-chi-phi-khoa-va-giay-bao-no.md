# Báo cáo chi phí theo khoa, báo cáo kho, thẻ Công nợ NCC và phân bổ giấy báo nợ

## Màn hình "Chi phí vật tư theo khoa" (R-05, R-06, R-07)

Mở từ menu **Báo cáo & cảnh báo › Chi phí vật tư theo khoa** (link: /supplycore/dept-cost).
Vai được xem: Kế toán, Kế toán trưởng, Quản lý vật tư, Giám đốc, Kiểm soát nội bộ (toàn viện); Trưởng khoa / nhân viên khoa đã được gán khoa chỉ xem khoa mình.

Thanh lọc: **Từ tháng**, **Đến tháng** (mm/yyyy), **Khoa**, **Nhóm vật tư** (chỉ tab R-05), nút **Xem**, nút **Excel** (cả ba tab) và **CSV** (tab R-05).

Ba tab:
- **R-05 Chi phí theo khoa**: mỗi dòng là một khoa × tháng — Chi phí, Ngân sách ("chưa đặt" khi khoa chưa có ngân sách tháng), % ngân sách (đỏ khi ≥ 100 %, vàng khi ≥ 90 %), Cùng kỳ năm trước, % so cùng kỳ. Bấm dòng để xem theo nhóm vật tư. Dòng Tổng ở cuối.
- **R-06 Top 20 vật tư**: 20 vật tư chi phí cao nhất của một khoa (chọn Khoa; nếu để trống, lấy khoa chi phí cao nhất ở R-05) — số lượng, chi phí, tỷ trọng.
- **R-07 So doanh thu BHYT**: chi phí thực so với số BHYT thanh toán theo khoa (cần dữ liệu tiêu hao từ HIS), cột Chênh âm là chi phí vượt doanh thu BHYT.

Xuất file: bấm **Excel** để tải bảng của tab đang mở (tháng ghi mm/yyyy, số là ô số). Tab R-05 còn có **CSV** (tháng mm/yyyy, số thập phân dấu phẩy, ngân sách chưa đặt để trống).

Cách tính chi phí: giá vốn xuất kho. Kho khoa ghi chi phí khi nhận hàng cấp (trừ hàng trả lại vào tháng trả); tủ trực theo cấu hình — khi bù cơ số hoặc khi tiêu hao (HIS). Ngân sách tháng đặt ở danh mục Khoa / phòng.

## Màn hình "Báo cáo kho" (R-01 đến R-04)

Mở từ menu **Kho › Thẻ kho, nhập xuất tồn, sử dụng theo khoa** (link: /supplycore/stock-reports). Bốn tab: **R-01 Thẻ kho** (chọn vật tư trước), **R-02 Nhập xuất tồn**, **R-03 Sử dụng theo khoa**, **R-04 Tồn theo hạn dùng**. Nút **Excel** cho mọi tab; nút **In PF-07** (thẻ kho) và **In PF-17** (nhập xuất tồn). Vai xem được: thủ kho, nhân viên kho (theo kho được giao) và các vai có quyền xem Sổ kho.

## Thẻ "Công nợ NCC" trên Tổng quan

Thẻ **Công nợ NCC** dùng cùng cách tính với Báo cáo tài chính › Công nợ NCC (tuổi nợ) và bằng số dư tài khoản 331: tổng còn nợ các hóa đơn, **trừ** giấy báo nợ / giấy báo có còn treo (chưa cấn trừ) và tiền đã trả NCC chưa phân bổ vào hóa đơn (tạm ứng). Bấm thẻ để mở danh sách hóa đơn và giấy báo còn dư công nợ (giấy báo nợ hiện số âm).

## Phân bổ giấy báo nợ (trả hàng NCC) khi thanh toán

Giấy báo nợ lập từ phiếu trả hàng NCC làm giảm công nợ với NCC đó. Không có màn hình "phân bổ giấy báo nợ" riêng: hệ thống tự đề xuất phân bổ, người lập đề nghị thanh toán xem và sửa được trên **từng dòng đề nghị** (cột **Giấy báo nợ cấn trừ**).

**Thứ tự tự phân bổ** (cùng một quy tắc cho Lịch thanh toán và Đề nghị thanh toán):

1. **Hóa đơn gốc** của giấy báo nợ trước: phiếu trả hàng → phiếu nhập gốc → hóa đơn gốc của đúng vật tư / lô đã trả. Hóa đơn gốc còn nợ thì giấy báo nợ cấn vào đó trước.
2. Phần còn lại cấn vào các hóa đơn **cùng hợp đồng** của NCC đó (giấy báo nợ không thuộc hợp đồng nào chỉ cấn vào hóa đơn không thuộc hợp đồng), hóa đơn đến hạn trước được trừ trước.
3. **Không** tự cấn sang hóa đơn của hợp đồng khác. Phần chưa cấn được vẫn treo, chờ hóa đơn sau của cùng hợp đồng.

Giấy báo nợ chỉ cấn vào hóa đơn chọn được trên lịch (hóa đơn bị khóa thanh toán, ví dụ NCC chưa có tài khoản thụ hưởng, không nhận cấn trừ). Phần giấy báo nợ đã giữ trên một đề nghị đang mở không được cấn lần nữa ở đề nghị khác.

**Ba chỗ phân bổ diễn ra:**

1. **Lịch thanh toán** (/supplycore/payment-schedule): cột "Còn đề nghị được" đã trừ phần giấy báo nợ theo thứ tự trên, dưới số tiền ghi "đã trừ giấy báo nợ …"; hóa đơn được trừ hết thì ghi "Đã cấn trừ bằng giấy báo nợ <số>".
2. **Đề nghị thanh toán**: chọn hóa đơn trên Lịch thanh toán rồi bấm lập đề nghị. Số đề nghị trả của từng hóa đơn bằng đúng số "Còn đề nghị được" đang hiện. Cột **Giấy báo nợ cấn trừ** của từng dòng được điền sẵn dạng `SC-PI-…: số tiền` (nhiều giấy cách nhau bằng dấu chấm phẩy; bỏ trống số tiền = cấn tối đa). Người lập có thể **tự chọn lại**: sửa số tiền, thêm hoặc bỏ giấy báo nợ trên dòng. Khi lưu, hệ thống kiểm: phải là giấy báo nợ đã ghi sổ của cùng NCC; chỉ cấn vào hóa đơn gốc hoặc hóa đơn cùng hợp đồng (sai thì báo "không cấn trừ sang hợp đồng khác"); không vượt số còn cấn được (đã trừ phần giữ trên đề nghị khác).
3. **Phiếu chi** theo đề nghị: khi phiếu chi ghi sổ, hệ thống cấn đúng các giấy báo nợ ghi trên dòng đề nghị vào hóa đơn của dòng đó. Việc cấn trừ chỉ là phân bổ trong TK 331, không sinh bút toán mới.

Giấy báo nợ chưa cấn trừ vẫn nằm trong nhóm "Ứng trước / chưa phân bổ" của báo cáo tuổi nợ và làm giảm thẻ Công nợ NCC.
