# Hợp đồng khung: mua thêm theo tùy chọn (%) và phụ lục "Thêm mặt hàng"

## Mua thêm vượt số lượng hợp đồng (tùy chọn %)
- Mỗi dòng hợp đồng có "Mua thêm tối đa %" (tối đa theo cấu hình, mặc định 30%). Gõ % → cột "≈ SL mua thêm" hiện ngay SL tương ứng (SL HĐ × %).
- Màn chi tiết hợp đồng, bảng Danh mục vật tư, cột "Mua thêm tối đa": "X% ≈ N <ĐVT>", đã dùng, còn được mua thêm; dòng không có % hiện "—".
- Đầu hợp đồng có thẻ "Mua thêm tối đa (tùy chọn %)": giá trị mua thêm tối đa = Σ (N × đơn giá), kèm % so với giá trị hợp đồng.
- Trường trên dòng hợp đồng: option_cap_qty (SL mua thêm tối đa), option_remaining_qty (SL mua thêm còn được); trên hợp đồng: option_max_value.
- N tính theo SL sau phụ lục "Đổi số lượng" và không vượt SL gốc × (1 + %).

## Phụ lục "Thêm mặt hàng"
- Dùng để thêm vật tư CHƯA có trong hợp đồng đã ký. Vật tư đã có → dùng "Đổi số lượng" / "Tùy chọn mua thêm".
- Mỗi dòng phụ lục: vật tư mới, số lượng, đơn giá, ĐVT, VAT % (0/5/8/10). Duyệt như các phụ lục khác.
- Khi phụ lục có hiệu lực: mỗi dòng thành dòng hợp đồng mới (nhãn "Thêm theo phụ lục", added_by_amendment = 1, mua thêm % = 0), đặt hàng như dòng thường.
- Không giới hạn trong hạn mức hợp đồng khung: giá trị các dòng thêm ghi riêng "Giá trị bổ sung theo phụ lục" (amendment_added_value); không tính vào Tổng giá trị (hạn mức gốc) và Còn lại khả dụng, không bị chặn bởi hạn mức đó. Dòng gốc vẫn bị chặn như cũ; dòng thêm bị chặn theo SL của chính nó.
- Hủy phụ lục "Thêm mặt hàng": chỉ khi các mặt hàng đã thêm chưa có đơn mua / lệnh gọi hàng (chưa hủy). Hủy → bỏ các dòng đã thêm.
