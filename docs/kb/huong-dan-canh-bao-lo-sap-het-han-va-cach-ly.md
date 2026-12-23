# Cảnh báo lô sắp hết hạn và Cách ly lô (hành vi phần mềm thật)

Cập nhật 23/12/2026 (UX-R10-G4-05, theo HDND-C-05). Tài liệu này thay cho mô tả cũ "chuyển lô vào Kho Cách ly QC" và "Batch Expiry Alert / Priority Issue / Write Off".

## Bộ quét lô sắp hết hạn

- Mỗi ngày phần mềm quét các lô còn tồn (không khóa, chưa tắt) có hạn dùng trong khoảng mức lớn nhất của quy tắc cảnh báo (mặc định 90 ngày).
- Mức ngày lấy từ trường **Các mức ngày** của quy tắc cảnh báo loại lô sắp hết hạn, mặc định **90 / 60 / 30**.
- Mỗi lô chỉ có **một cảnh báo đang mở**. Tiêu đề: "Lô <mã lô> sắp hết hạn (≤N ngày)". Khi lô sang mức thấp hơn, cảnh báo đang mở được nâng mức (đổi tiêu đề, mức độ), không tạo cảnh báo mới.

| Mức | Mức độ | Nội dung cảnh báo / việc cần làm |
|---|---|---|
| ≤90 ngày, ≤60 ngày | Cảnh báo | "ưu tiên cấp phát trước (FEFO)" — bấm **Ưu tiên cấp phát** |
| ≤30 ngày (mức thấp nhất) | Nghiêm trọng | "đề nghị cách ly (bấm "Cách ly lô")" |

## Nút xử lý trên cảnh báo lô (nhãn tiếng Việt trên giao diện)

- **Ưu tiên cấp phát**: ghi nhận vào ghi chú cảnh báo và đóng cảnh báo (Đã xử lý). FEFO vốn đã xếp lô gần hết hạn lên trước khi cấp phát. Vai: Trưởng phòng VT, Thủ kho, Nhân viên kho, Dược sĩ.
- **Cách ly lô**: xem mục dưới. Vai: Trưởng phòng VT, Thủ kho, Nhân viên kho, QC.
- **Liên hệ NCC**, **Tạm ẩn**, **Phân công**, **Đánh dấu xử lý** như các cảnh báo khác.

## Bấm "Cách ly lô" thì phần mềm làm gì

1. Phần mềm tìm **mọi kho dùng được đang giữ lô** (kho chính, kho khoa, tủ trực).
2. Với **mỗi kho**, lập **một Phiếu kho chuyển kho (Material Transfer) ở trạng thái NHÁP**, mục đích "Cách ly lô sắp hết hạn":
   - Kho xuất: kho đang giữ lô.
   - Kho đích: **kho con Biệt trữ của chính kho đó**, ví dụ "Kho Vật tư tiêu hao - Biệt trữ", "Kho Khoa Nội tổng hợp - Biệt trữ". Không dùng một kho cách ly chung của toàn viện. Kho chưa có kho con Biệt trữ thì phần mềm tự tạo.
   - Số lượng: toàn bộ tồn của lô ở kho đó.
3. Thông báo: "Đã lập N phiếu chuyển cách ly (nháp): SC-SE-… — <kho> <SL>; SC-SE-… — <kho> <SL>".
4. Cảnh báo chuyển trạng thái đã có hành động (ghi số phiếu đầu tiên ở "Chứng từ đã tạo").

**Không phải** "Phiếu đổi trạng thái lô" và **không** đi quy trình duyệt. Thủ kho của từng kho mở phiếu chuyển nháp (Kho → Phiếu kho, hoặc từ thông báo) và bấm **Ghi sổ**. Ghi sổ xong:

- Lô nằm ở kho Biệt trữ, trạng thái lô "Biệt trữ", không cấp phát / chuyển đi như hàng thường.
- Báo cáo tồn theo hạn dùng (R-04) và trợ lý tra tồn thấy lô ở kho "… - Biệt trữ".
- Muốn hủy lô: lập **Đề nghị hủy** từ kho Biệt trữ. Muốn trả NCC: lập phiếu trả hàng.
- Phiếu nháp chưa ghi sổ thì lô vẫn ở kho cũ; có thể xóa nháp nếu lập nhầm.

## Hỏi đáp nhanh

- Hỏi: "Bấm Cách ly lô hàng chuyển sang kho nào?" — Đáp: sang kho con **Biệt trữ của chính kho đang giữ lô**, mỗi kho một phiếu chuyển nháp; thủ kho ghi sổ.
- Hỏi: "Có cần duyệt không?" — Đáp: không; phiếu chuyển cách ly là phiếu kho nháp, thủ kho kho đó ghi sổ.
- Hỏi: "Mức 90 ngày có phải cách ly không?" — Đáp: không bắt buộc; mức 90 / 60 là ưu tiên cấp phát (FEFO), mức 30 ngày mới đề nghị cách ly.
