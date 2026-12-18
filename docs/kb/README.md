# Kho tri thức bổ sung cho Trợ lý AI

Bỏ vào thư mục này các tài liệu muốn trợ lý đọc (định dạng .md, .txt, .docx, .html):
tài liệu BA / đặc tả yêu cầu, quy trình bệnh viện, biên bản kiểm thử, câu hỏi thường gặp…

Sau khi thêm hoặc sửa tài liệu, dựng lại kho tri thức:

    bench --site supplycore.localhost execute supplycore.assistant.kb.rebuild

(Kho cũng tự dựng lại sau mỗi lần `bench migrate`.)

Tài liệu kiểm thử chung trên claude.ai được lưu ở `KIEM_THU_UX_VA_PHAN_HOI_DEV.md` (bản xuất, cập nhật định kỳ).
Không bỏ vào đây tài liệu có thông tin bệnh nhân thật.
