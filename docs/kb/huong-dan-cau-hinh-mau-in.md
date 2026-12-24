# Cấu hình mẫu in cho từng loại chứng từ (màn "Mẫu in")

## Ở đâu, ai dùng
- Menu Quản trị → **Mẫu in** ([Mẫu in](/supplycore/print-templates), đường dẫn /supplycore/print-templates). Trưởng phòng Vật tư (SupplyCore Manager) và Quản trị hệ thống (System Manager).
- Cột trái: các loại chứng từ có mẫu in chuẩn PF-xx và các chứng từ chính khác (đơn đặt hàng, phiếu nhập, hóa đơn mua, yêu cầu vật tư, phiếu xuất/chuyển, phiếu lĩnh, hợp đồng, phụ lục, biên bản…).
- Mẫu chuẩn PF-xx chỉ đọc, luôn in như cũ. Mẫu tự cấu hình được thêm vào nút **In** của chứng từ (có chữ "tự cấu hình").

## Tạo mẫu cấu hình nhanh (không cần code)
- Bấm "Tạo mẫu từ mẫu chuẩn" (sao chép tiêu đề từ PF-xx) hoặc "Tạo mẫu mới (cấu hình nhanh)".
- Sửa: tên mẫu (hiện ở nút In; không bắt đầu bằng PF-, không chứa " ' { } < > % \ /), tiêu đề, dòng phụ, mẫu số / ký hiệu (vd 02-VT theo TT200, C31-HD theo TT107), khổ giấy A4/A5 dọc/ngang, cỡ chữ 6–30, lề 0–50 mm.
- Dòng tiêu đề đơn vị: logo, cơ quan chủ quản, tên BV, địa chỉ, MST — lấy từ Cấu hình hệ thống; hình mờ NHÁP / ĐÃ HỦY theo trạng thái.
- Trường đầu phiếu, cột bảng dòng hàng: thêm / bỏ / đổi nhãn / sắp xếp ↑↓; bỏ dấu "Hiện" để ẩn cột. Cột tiền (trừ đơn giá) được cộng ở dòng Tổng cộng.
- Giá trị được kiểm khi lưu (UX-R12-G4-02/04): trường đầu phiếu và cột phải là trường có thật của chứng từ / bảng dòng hàng đã chọn; căn lề chỉ trái / giữa / phải; độ rộng cột chỉ là số kèm đơn vị %, mm hoặc px (vd 20%, 30mm); nhãn, tiêu đề, chức danh, ghi chú luôn được in dạng chữ (không chạy HTML).
- Khối chữ ký: tối đa 6 ô (máy chủ chặn từ ô thứ 7); chức danh từng ô; tên cố định hoặc để trống để lấy tên theo Cấu hình hệ thống → Người ký; dòng "(Ký, ghi rõ họ tên)"; dòng "…, ngày … tháng … năm …"; ghi chú chân trang; số tiền bằng chữ (chọn trường tổng tiền).
- Chọn chứng từ thật ở "Xem trước với chứng từ" → "Xem trước" → "Lưu mẫu".

## Mặc định, tắt, khôi phục, lịch sử
- "Đặt làm mặc định": mẫu lên đầu nút In và được dùng khi in / tải PDF mặc định. Mỗi loại chứng từ chỉ một mẫu mặc định.
- "Tắt": mẫu biến khỏi nút In; mẫu mặc định bị tắt → quay về mẫu chuẩn. "Khôi phục mẫu chuẩn làm mặc định" bỏ mặc định của mọi mẫu tự cấu hình.
- "Xóa": xóa hẳn mẫu tự cấu hình (mẫu chuẩn không bị ảnh hưởng).
- Lịch sử sửa (người sửa, thời điểm, trường đổi) ở cuối khung sửa.

## Mẫu nâng cao (HTML/Jinja)
- Chỉ Quản trị hệ thống (System Manager) tạo / sửa / bật-tắt / xóa: "Chép HTML" từ mẫu chuẩn hoặc "Mẫu nâng cao (HTML)".
- Biến `doc` là chứng từ đang in; hàm dùng được: sc_print_header(), sc_signer('Thủ kho'), sc_fmt_money(), sc_money_in_words(), sc_fmt_date(), sc_date_line(), sc_watermark(doc), sc_qty(row) và các hàm sc_* khác của mẫu chuẩn; `frappe` chỉ còn phần định dạng (frappe.format_value, frappe.format_date, frappe.utils.flt/fmt_money/…).
- Đọc chứng từ liên kết: dùng sc_get_value(doctype, tên hoặc bộ lọc, trường), sc_get_doc(doctype, tên), sc_get_all(doctype, filters, fields). Ba hàm này **chỉ trả dữ liệu mà người đang in có quyền đọc** — người không có quyền sẽ thấy ô trống. "Chép HTML" tự đổi frappe.db.get_value / frappe.get_doc / frappe.get_all của mẫu chuẩn sang các hàm này.
- Bị chặn khi lưu (câu báo "Mẫu in … chứa biểu thức bị chặn vì lý do an toàn"): `__`, get_module, get_attr, subprocess, conf, sql, db., get_all, get_list, get_doc, db_set, password, bộ lọc attr, gọi save/insert/delete/submit/cancel, gửi thư, include / import tệp ngoài templates/sc_print/, và mọi biến không thuộc danh sách trên. Mẫu PF-15 dùng câu SQL nên không chép HTML được — dùng cấu hình nhanh.
- Khi lưu: kiểm danh sách chặn, kiểm cú pháp, chạy thử với một chứng từ thật trong sandbox riêng; lỗi → "Mẫu in có lỗi cú pháp Jinja ở dòng N: …", không lưu.
- Xem trước và in thật / PDF dùng cùng một cơ chế (printview) và cùng sandbox, dưới quyền của người đang xem — không thêm quyền.
- Print Format do mẫu sinh ra nếu bị sửa trực tiếp trên desk/API cũng được kiểm lại danh sách chặn khi lưu và mỗi lần in; mẫu chứa biểu thức bị chặn sẽ không in được.
- **Lưu ý an toàn**: mẫu nâng cao là mã do Quản trị viết. Hệ thống đã chặn các lệnh nguy hiểm đã biết và chỉ cho đọc dữ liệu theo quyền người in, nhưng Quản trị vẫn phải rà nội dung mẫu trước khi bật và không dán mã lấy từ nguồn không tin cậy. Ưu tiên mẫu cấu hình nhanh khi đủ dùng.
- Người không phải Quản trị (Trưởng phòng Vật tư): chỉ xem, xem trước và đặt / bỏ mặc định mẫu nâng cao; không sửa, tắt/bật hay xóa được ("Chỉ Quản trị hệ thống (System Manager) được …").

## Kỹ thuật (cho IT)
- DocType SC Print Template (track_changes). Mỗi mẫu sinh một Print Format thật cùng tên (standard = No, custom_format = 1, module Supplycore) → /printview và API PDF dùng như mẫu chuẩn.
- Mẫu cấu hình nhanh render qua templates/sc_print/configurable.html; API ở supplycore.api.print_template; danh sách mẫu của nút In: supplycore.api.print.formats (mẫu mặc định đứng đầu).
