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

Giấy báo nợ lập từ phiếu trả hàng NCC làm giảm công nợ với NCC đó. Không có màn hình "phân bổ giấy báo nợ" riêng — việc phân bổ diễn ra tự động ở ba chỗ, theo cùng một quy tắc:

1. **Lịch thanh toán** (/supplycore/payment-schedule): giấy báo nợ chưa cấn trừ của NCC được trừ dần vào các hóa đơn của NCC đó, hóa đơn đến hạn trước trừ trước. Cột "Còn đề nghị được" đã trừ phần này, dưới số tiền ghi "đã trừ giấy báo nợ …"; hóa đơn được trừ hết thì không chọn được và ghi "Đã cấn trừ bằng giấy báo nợ <số>".
2. **Đề nghị thanh toán**: chọn hóa đơn trên Lịch thanh toán rồi bấm lập đề nghị — số đề nghị trả của từng hóa đơn bằng đúng số "Còn đề nghị được" đang hiện (đã trừ giấy báo nợ).
3. **Phiếu chi** theo đề nghị: khi phiếu chi ghi sổ và đã chi đủ số đề nghị cho hóa đơn, hệ thống cấn trừ giấy báo nợ vào phần còn nợ của hóa đơn đó (hóa đơn về 0, giấy báo nợ hết số âm). Việc cấn trừ chỉ là phân bổ trong TK 331, không sinh bút toán mới.

Giấy báo nợ chưa cấn trừ vẫn nằm trong nhóm "Ứng trước / chưa phân bổ" của báo cáo tuổi nợ và làm giảm thẻ Công nợ NCC.
