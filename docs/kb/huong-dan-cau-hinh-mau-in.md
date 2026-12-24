# Cấu hình mẫu in cho từng loại chứng từ (màn "Mẫu in")

## Ở đâu, ai dùng
- Menu Quản trị → **Mẫu in** (đường dẫn /print-templates). Trưởng phòng Vật tư (SupplyCore Manager) và Quản trị hệ thống (System Manager).
- Cột trái: các loại chứng từ có mẫu in chuẩn PF-xx và các chứng từ chính khác (đơn đặt hàng, phiếu nhập, hóa đơn mua, đề nghị mua, phiếu xuất/chuyển, phiếu lĩnh, hợp đồng, phụ lục, biên bản…).
- Mẫu chuẩn PF-xx chỉ đọc, luôn in như cũ. Mẫu tự cấu hình được thêm vào nút **In** của chứng từ (có chữ "tự cấu hình").

## Tạo mẫu cấu hình nhanh (không cần code)
- Bấm "Tạo mẫu từ mẫu chuẩn" (sao chép tiêu đề từ PF-xx) hoặc "Tạo mẫu mới (cấu hình nhanh)".
- Sửa: tên mẫu (hiện ở nút In; không bắt đầu bằng PF-, không chứa " ' { } < > % \ /), tiêu đề, dòng phụ, mẫu số / ký hiệu (vd 02-VT theo TT200, C31-HD theo TT107), khổ giấy A4/A5 dọc/ngang, cỡ chữ 6–30, lề 0–50 mm.
- Dòng tiêu đề đơn vị: logo, cơ quan chủ quản, tên BV, địa chỉ, MST — lấy từ Cấu hình hệ thống; hình mờ NHÁP / ĐÃ HỦY theo trạng thái.
- Trường đầu phiếu, cột bảng dòng hàng: thêm / bỏ / đổi nhãn / sắp xếp ↑↓; bỏ dấu "Hiện" để ẩn cột. Cột tiền (trừ đơn giá) được cộng ở dòng Tổng cộng.
- Khối chữ ký: tối đa 6 ô; chức danh từng ô; tên cố định hoặc để trống để lấy tên theo Cấu hình hệ thống → Người ký; dòng "(Ký, ghi rõ họ tên)"; dòng "…, ngày … tháng … năm …"; ghi chú chân trang; số tiền bằng chữ (chọn trường tổng tiền).
- Chọn chứng từ thật ở "Xem trước với chứng từ" → "Xem trước" → "Lưu mẫu".

## Mặc định, tắt, khôi phục, lịch sử
- "Đặt làm mặc định": mẫu lên đầu nút In và được dùng khi in / tải PDF mặc định. Mỗi loại chứng từ chỉ một mẫu mặc định.
- "Tắt": mẫu biến khỏi nút In; mẫu mặc định bị tắt → quay về mẫu chuẩn. "Khôi phục mẫu chuẩn làm mặc định" bỏ mặc định của mọi mẫu tự cấu hình.
- "Xóa": xóa hẳn mẫu tự cấu hình (mẫu chuẩn không bị ảnh hưởng).
- Lịch sử sửa (người sửa, thời điểm, trường đổi) ở cuối khung sửa.

## Mẫu nâng cao (HTML/Jinja)
- Chỉ Quản trị hệ thống (System Manager) tạo / sửa: "Chép HTML" từ mẫu chuẩn hoặc "Mẫu nâng cao (HTML)".
- Biến `doc` là chứng từ; hàm dùng được: sc_print_header(), sc_signer('Thủ kho'), sc_fmt_money(), sc_money_in_words(), sc_fmt_date(), sc_date_line(), sc_watermark(doc), sc_qty(row).
- Khi lưu: kiểm tra cú pháp + chạy thử với một chứng từ thật; lỗi → "Mẫu in có lỗi cú pháp Jinja ở dòng N: …", không lưu.
- Người không phải Quản trị: chỉ xem, đặt mặc định, bật/tắt mẫu nâng cao; sửa → "Chỉ Quản trị hệ thống (System Manager) được tạo hoặc sửa mẫu in nâng cao".

## Kỹ thuật (cho IT)
- DocType SC Print Template (track_changes). Mỗi mẫu sinh một Print Format thật cùng tên (standard = No, custom_format = 1, module Supplycore) → /printview và API PDF dùng như mẫu chuẩn.
- Mẫu cấu hình nhanh render qua templates/sc_print/configurable.html; API ở supplycore.api.print_template; danh sách mẫu của nút In: supplycore.api.print.formats (mẫu mặc định đứng đầu).
