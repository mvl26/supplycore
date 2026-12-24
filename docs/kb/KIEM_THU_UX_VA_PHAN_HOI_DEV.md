<!-- Bản xuất tài liệu kiểm thử chung trên claude.ai (rev 140). Cập nhật bằng cách xuất lại. -->
# SupplyCore – Báo cáo kiểm thử trải nghiệm người dùng và đối chiếu BA

Dec 17, 2026 · @COO Miyano

Bản chép lại từ tài liệu gốc (bản 55, hết vòng 19, ngày 17/12/2026) để tiếp tục ghi kết quả kiểm thử bằng tài khoản mới.

## Tóm tắt

SupplyCore v0.2.0 bám đúng khung nghiệp vụ của đặc tả F01–F38, nhưng có 3 lỗi lệch BA cần sửa trước và 13 vấn đề dễ dùng khiến người dùng mới khó thao tác. Kết quả lấy từ một vòng đi thử luồng mua hàng → nhận hàng → kiểm nhập bằng tài khoản Administrator ngày 16/12/2026.

Vòng 2 (10:10–10:25 cùng ngày) thêm 7 lỗi mới, trong đó 2 lỗi mức Cao ở chuyển kho (R-01, R-02). App được cập nhật giữa hai vòng: B-01 đã hết trên Đơn mua hàng và giờ ghi trên chứng từ (B-07) đã đúng. Chi tiết ở mục “Kết quả vòng 2”.

Vòng 3 (10:41–10:56) dùng hai tài khoản: `test.nguoilap@sc.local` lập, Administrator duyệt. Luồng đơn mua → duyệt → phiếu nhập → hội đồng → biên bản kiểm nhập chạy tới bước ký, dừng ở 2/3 thành viên vì thành viên thứ ba chưa có người đăng nhập. Trong lúc thử, 12 vấn đề của vòng 1 đã được sửa trên app. Chi tiết ở mục “Kết quả vòng 3”.

Ba việc sửa trước:

1. **Người lập tự duyệt được chứng từ của mình** (B-01, lệch F02-BR01 và F03-BR02).
2. **Lưới dòng hàng trên Đơn mua hàng không đọc và không nhập được ở màn hình thường** (U-01).
3. **Thông báo lỗi tự tắt sau khoảng 6 giây, không chỉ ra ô lỗi** (U-02).

Mức độ dùng trong tài liệu: **Cao** = sai nghiệp vụ hoặc chặn người dùng hoàn thành việc; **Trung bình** = làm được nhưng dễ nhầm, tốn công; **Thấp** = gây khó chịu, thiếu nhất quán.

**Vòng 4 (16/12/2026).** Thử phạm vi kho, duyệt nhiều bậc và đề nghị thanh toán bằng hai tài khoản. Lỗi mới nặng nhất là P-01: người chỉ có quyền ở kho nhận không thấy yêu cầu chuyển kho gửi tới kho mình, trái F02-BR04 và F02-AC03. Thêm hai lỗi mức trung bình (P-02 bậc duyệt Kế toán thay cho Kế toán trưởng; P-03 chứng từ Chờ duyệt vẫn hiện nhãn Nháp và nút Xóa nháp cho người duyệt) và năm vấn đề dễ dùng (P-04 đến P-08; P-09 đã rút lại ở vòng 7). Đạt: F02-AC01, F03-BR02, F34-BR01, F34-BR02 ở mức giao diện. R-01, R-02 và U-11 đã thấy sửa. Chi tiết ở mục “Kết quả vòng 4”.

**Vòng 5 (16/12/2026, trưa).** Thử dự trù của khoa, kiểm kê, nhiệt độ kho và kế hoạch lựa chọn nhà thầu. Hai lỗi mức cao ở đấu thầu: Q-01 nút “Thêm gói thầu” báo lỗi nên không thêm được gói từ kế hoạch; Q-02 kế hoạch có phần lô chưa có căn cứ giá vẫn trình duyệt được, trái F14-AC03. Hai lỗi mức trung bình: Q-03 không xóa được kế hoạch và gói thầu thử vì hai chứng từ chặn lẫn nhau; Q-04 không thấy cảnh báo bỏ đo nhiệt độ. Thêm bảy vấn đề dễ dùng (Q-05 đến Q-11). Đạt: F18-AC02, F26-AC01, F25-AC01 ở mức giao diện, F14-AC01, F16-AC02. Chi tiết ở mục “Kết quả vòng 5”.

**Vòng 6 (16/12/2026, chiều).** Hoàn tất biên bản kiểm nhập BBKN-2026-0001 bằng tài khoản mới test.quanly2@sc.local và một hội đồng thay thế. Luồng hội đồng và kiểm nhập đạt: F05 (hội đồng mới thay hội đồng cũ), F21-E1, F21-E2, F21-AC02, F21-AC04. Bốn vấn đề mới mức trung bình và thấp (S-01 đến S-04), nặng nhất là S-01: thay một thành viên hội đồng phải nhập lại cả hội đồng và sửa tay biên bản đang dở. T-06 đã thấy sửa. Chi tiết ở mục “Kết quả vòng 6”.

**Vòng 7 (16/12/2026, 14:20–14:35).** Thử đề nghị hủy, cấp phát từ kho biệt trữ và gộp yêu cầu vật tư bằng Administrator. Lỗi đáng sửa nhất là V7-01: màn hình Gộp yêu cầu vật tư gợi ý NCC và hợp đồng mà bước tạo PO sau đó từ chối, nên không tạo được đơn nào. Đạt: F24-BR01 và quy tắc không cấp phát từ kho Biệt trữ. P-09 của vòng 4 là nhận định sai, đã rút lại. Chi tiết ở mục “Kết quả vòng 7”.

**Vòng 8 (16/12/2026, 14:35–14:50).** Thử tủ trực và xem lại quy tắc duyệt. Đạt F29-AC01. P-02 đã thấy sửa (bậc 1 của Đề nghị thanh toán nay là Kế toán trưởng). Vấn đề mới: V8-01 ô chọn liên kết không dùng được bàn phím; V8-02 ô Vật tư trên Phiếu bù tủ trực lập tay không nhận chữ gõ. V7-03 gặp thêm lần thứ năm. Danh sách mục BA chưa kiểm nằm ở cuối mục “Kết quả vòng 8”.

**Vòng 9 (16/12/2026, 14:40–15:00).** Chạy luồng hủy vật tư và đổi trạng thái lô. Lỗi mức cao W-01: hàng nằm ở Kho Cách ly QC (gồm lô bị thu hồi 200 chai) không lập được đề nghị hủy và không đổi được trạng thái, hệ thống báo “Kho None”. Hai vấn đề mức trung bình W-02, W-03. Đạt: F24-E3, F24-AC04, quyền ATHC, bảng chuyển trạng thái lô của F23. S-02 đã thấy sửa một phần. Chi tiết ở mục “Kết quả vòng 9”.

**Vòng 10 (16/12/2026, 15:00–15:17).** Thử khóa kỳ kho và chặn đặt hàng theo giấy tờ NCC; hai công tắc đã trả về như cũ sau khi thử. Đạt: F27-AC01, F27-AC02, F27-AC03, F27-E1, F11-AC01, F11-E4. Vấn đề đáng sửa nhất là V10-01: lệnh chặn theo giấy tờ NCC chỉ hiện sau khi người duyệt đã duyệt, và đơn bị chặn không có nút từ chối hay xóa. Thêm V10-02 đến V10-08 mức trung bình và thấp, trong đó V10-05 là giá trị tồn cuối âm 24.000 ₫ khi số lượng tồn bằng 0. Chi tiết ở mục “Kết quả vòng 10”.

**Vòng 11 (16/12/2026, 15:21–15:36).** Thử nhóm nhà cung cấp bằng Administrator: giấy tờ NCC (F11), duyệt NCC mới (F12), đánh giá NCC (F13). Hai lỗi mức cao: V11-01 NCC vừa tạo đã ở trạng thái “Đã duyệt” và chọn được ngay trên đơn mua, không qua thẩm định; V11-02 người tải giấy tờ tự bấm Xác minh được, trái F11-AC03. Thêm V11-03 đến V11-07 mức trung bình và thấp. Đạt: ràng buộc ngày và tệp của giấy tờ, NCC tạm ngừng không chọn được trên đơn mua (F12-E3), F13-E1 và công thức điểm giao đúng hẹn (F13-AC01). Chi tiết ở mục “Kết quả vòng 11”.

**Vòng 12 (16/12/2026, 15:52–16:07).** Thử nhóm danh mục bằng Administrator: hồ sơ pháp lý vật tư (F06), mã dùng chung (F07), chuẩn hóa (F08), đề nghị mã mới (F09), phân loại VEN (F10). Không có lỗi mức cao. Đạt: F06-AC01, F06-AC03, F07-AC01 khi bật quy tắc định dạng, F09-AC01, F09-E1, F10-AC01 trên dữ liệu có sẵn. Vấn đề đáng xem trước: V12-01 vật tư mẫu có BHYT thiếu trường bắt buộc nên không lưu được sửa đổi nào, và V12-02 lịch sử một đợt rà soát VEN ghi “Administrator submit — bỏ qua quy trình duyệt”. Chi tiết ở mục “Kết quả vòng 12”.

**Vòng 13 (16/12/2026, 16:10–16:26).** Xem nhóm kế toán và báo cáo bằng Administrator, không tạo hay sửa chứng từ nào. Lỗi mức cao V13-01: tồn kho hiện tại lệch với tồn tính từ sổ kho ở 18 cặp vật tư-kho, tổng lệch 522 đơn vị và 3.457.500 ₫. Thêm V13-02 đến V13-05 mức trung bình và thấp. Đạt: F35-AC02, F38-AC01, F38-AC02, và F33-AC01, F33-AC03 trên dữ liệu có sẵn. Chi tiết ở mục “Kết quả vòng 13”.

**Vòng 14 (16/12/2026, 16:22–16:57): kết quả trúng thầu (F15), định mức tiêu hao (F30), mẫu in (F04).** Hai lỗi mức cao ở F15. V14-01: sau khi hợp đồng sinh từ kết quả trúng thầu được duyệt, kết quả và hợp đồng khóa chéo nhau nên không hủy được cái nào. V14-02: nhập và ghi nhận được kết quả cho gói còn “Dự kiến” thuộc kế hoạch còn “Nháp”, rồi sinh hợp đồng có hiệu lực. Các ràng buộc số liệu của F15 và F30 đều đạt: F15-AC02, F15-AC03, F15-BR01, F15-BR02, F30-BR01, F30-AC02. Mẫu in mở được 10 mẫu, có ba vấn đề chính: chứng từ đã hủy không in được, mọi mẫu đều khổ dọc, ba mẫu có tổng tiền thiếu dòng “Bằng chữ”.

**Vòng 20 (17/12/2026, 11:13–11:36): đi luồng của khoa và người mua hàng.** Hai lỗi mức cao chặn ngay bước đầu của luồng. V20-01: Yêu cầu vật tư không có nút “Trình duyệt”, nên không gửi duyệt được. V20-02: Yêu cầu cấp phát không qua bước duyệt nào, người lập bấm “Ghi sổ” là thành “Đã duyệt”, kể cả khi SL duyệt lớn hơn SL yêu cầu. 53 màn hình chính đều mở được, không màn nào báo lỗi. Sáu vấn đề cũ đã thấy sửa. Chi tiết ở mục “Kết quả vòng 20”.

**Vòng 21 (17/12/2026, 14:05–14:28): duyệt hai bậc bằng ba tài khoản.** Luồng duyệt Kế hoạch lựa chọn nhà thầu chạy đúng từ trình đến “Đã phê duyệt”. Hai lỗi mức cao. V21-01: gói thầu vẫn sửa được số tiền sau khi kế hoạch đã trình và đã có chữ duyệt bậc 1. V21-02: kế hoạch bị từ chối và gói thầu khóa lẫn nhau, không trình lại được. Q-01 và Q-02 đã thấy sửa. Chi tiết ở mục “Kết quả vòng 21”.

**Vòng 22 (17/12/2026, 14:31–14:38): lập đơn mua hàng bằng tài khoản mua hàng thường.** Một lỗi mức cao. V22-01: người mua hàng không có quyền đọc danh mục Kho, nên không lập được đơn từ hợp đồng khung và màn Gộp yêu cầu vật tư bị trống ô chọn. Lỗi này không thấy được khi thử bằng Administrator. Lập đơn từ Yêu cầu vật tư, kiểm soát số lượng và giá theo hợp đồng, trình duyệt và rút lại đều chạy đúng. Chi tiết ở mục “Kết quả vòng 22”.

**Vòng 23 (17/12/2026, 14:42–15:01): kiểm lại lỗi đã sửa và rà quyền của 13 vai trò.** Bốn lỗi mức cao của vòng 20 và 21 (V20-01, V20-02, V21-01, V21-02) đã thấy sửa. V22-01 chưa sửa và rộng hơn báo cáo trước: 11/13 vai trò thiếu quyền đọc ít nhất một danh mục mà form của họ bắt buộc (V23-01, Cao). Nên sửa một lần ở quyền đọc danh mục, thay vì vá từng màn hình. Chi tiết ở mục “Kết quả vòng 23”.

**Vòng 24 (17/12/2026, 15:10–15:22): mở quyền đọc danh mục trên máy chủ thử, test vai trò Quản lý và Khoa.** Người kiểm thử đã tự thêm 91 quyền chỉ đọc (V23-01) theo yêu cầu của chủ hệ thống; đây là cấu hình tạm trên site thử, Dev cần đưa vào mã nguồn. Sau khi mở quyền, tài khoản mua hàng lập được báo giá và màn Gộp yêu cầu vật tư hiện đủ. Luồng khoa lập yêu cầu cấp phát, Quản lý duyệt và từ chối đều chạy. Hai vấn đề mức trung bình mới. Chi tiết ở mục “Kết quả vòng 24”.

**Vòng 25 (17/12/2026, 15:43–16:07): chín vai trò còn lại.** Script không thấy ô chọn nào trống, nhưng vòng 26 cho thấy script đã bỏ sót ít nhất một trường hợp (V26-02): đã mở 43 form tạo mới bằng 9 vai trò, mọi ô chọn đều có dữ liệu. V23-02 và V23-03 đã thấy sửa. Một vấn đề mức trung bình mới: nút hành động và form tạo mới vẫn hiện cho vai trò không có quyền, tới lúc bấm mới bị từ chối (V25-01). Chi tiết ở mục “Kết quả vòng 25”.

**Vòng 26 (17/12/2026, 16:13–16:25): đi trọn luồng lập đơn → duyệt → nhận hàng → kiểm nhập.** Một lỗi mức cao. V26-01: phiếu nhập ghi sổ được với đơn giá 99.000 ₫ trong khi đơn mua và hợp đồng là 38.000 ₫, không có cảnh báo. Hai vấn đề mức trung bình: Nhân viên kho không đọc được Đơn mua hàng nên không nhận hàng theo đơn được (V26-02), và nút Lưu trôi khỏi màn hình trên form dài (V26-03). Chưa đi tới hóa đơn và thanh toán vì biên bản kiểm nhập cần ba thành viên hội đồng xác nhận. Chi tiết ở mục “Kết quả vòng 26”.

**Vòng 27 (17/12/2026, 16:27–16:45): hóa đơn mua → đề nghị thanh toán → phiếu thanh toán.** Ba lỗi mức cao. V27-01: kế toán sửa được số tài khoản thụ hưởng trên phiếu thanh toán khác số đã duyệt, và phiếu vẫn ghi sổ. V27-02: phiếu thanh toán đã ghi sổ không hủy được vì phiếu và đề nghị thanh toán khóa lẫn nhau. V27-03: form hóa đơn không có thuế suất VAT, hệ thống tự lấy 10%. Phần còn lại của luồng chạy đúng, Lịch thanh toán là màn hình tốt. Chi tiết ở mục “Kết quả vòng 27”.

**Vòng 28 (17/12/2026, 16:47–17:00): từ chối ở bậc 2, hội đồng kiểm nhập, kiểm lại sau bản cập nhật.** Một lỗi mức cao. V28-01: người duyệt từ chối chứng từ của người khác rồi tự sửa nội dung, tự trình lại và tự duyệt. Lỗi cao V26-01 (đơn giá phiếu nhập) đã được khóa trên giao diện. Biên bản kiểm nhập chưa đi hết được vì thiếu xác nhận của thành viên thứ ba. Chi tiết ở mục “Kết quả vòng 28”.

**Yêu cầu gửi dev (17/12/2026, 17:30): cho Administrator thao tác được nhiều vai trên môi trường thử**, để một người kiểm thử đi hết một luồng trong một lần, không phải đăng nhập lần lượt từng tài khoản. Chi tiết ở mục “Yêu cầu cho dev: Administrator làm nhiều vai khi kiểm thử”.

**Vòng 29 (17/12/2026, 17:37–17:50): đi trọn luồng từ đơn mua đến phiếu chi bằng chức năng “Thao tác thay”.** Dev đã làm xong chức năng này và sửa cả ba lỗi cao của vòng 27 cùng bốn vấn đề của vòng 28. Lần đầu tiên luồng đi hết trong một trình duyệt: đơn mua, nhập kho, hội đồng kiểm nhập ký, hóa đơn, đề nghị thanh toán hai bậc, phiếu chi, rồi hủy ngược toàn bộ. Còn hai vấn đề mức trung bình mới (V29-01, V29-02). Chi tiết ở mục “Kết quả vòng 29”.

**Vòng 30 (17/12/2026, 17:52–18:12): rà toàn hệ thống trong vai người dùng bệnh viện.** Quét tự động 55 màn hình và 85 danh sách, kiểm tìm kiếm, cảnh báo, giao diện tối, màn hình hẹp, rồi đi luồng cấp phát qua ba vai Điều dưỡng, Trưởng phòng VT, Thủ kho bằng “Thao tác thay”. Một lỗi mức cao: mở thẳng đường dẫn lúc máy chủ chậm thì báo 403 giả và kẹt ở đó (V30-01). Năm vấn đề mức trung bình, chủ yếu về phạm vi dữ liệu theo khoa và lối tắt dẫn sai chỗ. Chi tiết ở mục “Kết quả vòng 30”.

**Phản hồi của dev sau vòng 30 (17/12/2026, 19:05): đã sửa V30-01 đến V30-06 và phần lớn V30-07, mời kiểm vòng tiếp theo.** V30-01: quyền được tải một lần dùng chung và tự thử lại; khi máy chủ chậm, trang hiện “Đang tải quyền của tài khoản…” rồi tự mở lại đúng đường dẫn, không còn 403 giả. V30-02: máy chủ chỉ trả chỉ số của vai trò người dùng (Điều dưỡng không còn thấy giá trị tồn, chi phí, công nợ); ô chọn chỉ liệt kê vai trò đang có. V30-03: lối tắt “Tạo yêu cầu cấp phát” (khoa) và “Yêu cầu chờ xuất kho” (thủ kho). V30-04: điền sẵn khoa khi phạm vi người lập chỉ có một khoa; tài khoản dieuduong.truong và test.ward đang được gán “mọi khoa” nên vẫn thấy phiếu mọi khoa — cần BA chốt và gán phạm vi khoa. V30-05: tám danh sách mở được ở chế độ chỉ xem. V30-06: thêm cột “Lý do điều chỉnh”. V30-07: tìm toàn cục ra BBKN, đề nghị thanh toán, phiếu chi, yêu cầu cấp phát và hiện tên NCC; gõ “Nhi” ưu tiên “Khoa Nhi”; Việt hóa Routine, In Transit, Bank Transfer, trang 403; danh sách và chi tiết cùng ghi “Đã xuất kho”. Chưa làm: tên thay email ở người yêu cầu, ô hóa chất trên phiếu xuất bông, tô sáng hai mục menu, ngắt dòng mã trên màn hẹp, tồn kho cấp trên form của khoa. Trọng tâm vòng tiếp theo: mở thẳng đường dẫn lúc máy chủ bận, Tổng quan bằng vai Khoa và Thủ kho, chuyển kho và xác nhận nhận hàng, kiểm kê, tủ trực, hủy vật tư.

**Vòng 31 (17/12/2026, 18:04–18:28, kiểm thử tự động trong phiên dev): kiểm lại bản sửa vòng 24–29 và rà kế toán, đấu thầu.** V29-02, V29-03, V27-04, V24-02, V28-01, V26-01 đạt; V29-01 mới đúng ở trang chi tiết. Không có lỗi mức cao; 3 mức trung bình (danh sách hóa đơn sai trạng thái, xuất bút toán bị chặn khó hiểu, gói thầu đang đánh giá vẫn sửa được) và 7 mức thấp. Chi tiết ở mục “Kết quả vòng 31”.

**Phản hồi của dev sau vòng 31 (17/12/2026, 19:40): đã sửa V31-01 đến V31-10.** Danh sách hóa đơn ghi “Chờ thanh toán”, “Thanh toán một phần” như trang chi tiết. Xuất bút toán: ánh xạ chưa được Kế toán trưởng xác nhận chỉ chặn bản Chính thức và Bổ sung, bản Tạm vẫn xuất kèm cảnh báo; nút Kiểm tra báo đúng mức và chỉ tới màn Ánh xạ tài khoản; bấm Xuất file thì kiểm tra trước khi hỏi xác nhận. Gói thầu qua bước Dự kiến khóa trên form. Hóa đơn lấy từ phiếu nhập gợi ý thuế suất theo hóa đơn gần nhất của NCC, hiện số đơn mua và ô Giải trình chênh lệch ngay khi có đơn mua. Kết quả trúng thầu có dấu \* cho Người ký, Quyết định. Bỏ mã PF-11, F36; thông báo nổi không còn che dải Thao tác thay. Cần BA: loại Tạm có cần chặn khi ánh xạ chưa xác nhận không. Trọng tâm vòng 32: kiểm lại V30-01..07 và V31-01..03, rồi chuyển kho và xác nhận nhận hàng, kiểm kê, tủ trực, hủy vật tư, form tạo mới của Thủ kho.

**Vòng 32 (17/12/2026, 18:34–19:04, kiểm thử tự động trong phiên dev): kiểm lại vòng 30–31, đi luồng chuyển kho, cấp phát, kiểm kê, hủy vật tư.** V30-01, 03, 05, 06 và V31-02, 03 đạt; V30-02, V30-07, V31-01 mới đạt một phần. Một lỗi mức cao: hủy được riêng phiếu kho do phiếu nhận chuyển kho sinh ra, làm hàng treo ở kho Đang chuyển (V32-01). Sáu mức trung bình, tám mức thấp. Chi tiết ở mục “Kết quả vòng 32”.

**Phản hồi của dev sau vòng 32 (17/12/2026, 20:15): đã sửa V32-01 đến V32-15.** V32-01: phiếu kho do phiếu xác nhận nhận chuyển kho hoặc biên bản kiểm nhập sinh ra không hủy riêng được nữa; dữ liệu thử bị treo đã được khôi phục bằng phiếu SC-SE-2026-01552-1 (2 bơm tiêm về lại Kho Khoa Nhi). V32-02: khung chi phí theo khoa, ABC-VEN, xu hướng chi phí chỉ hiện cho vai được xem chi phí; ô lọc khoa/kho đi theo phạm vi tài khoản — test.ward đang được gán “mọi khoa” nên vẫn thấy toàn viện, cần BA chốt cách gán. V32-03: dòng chưa đếm không tính lệch, chặn ghi sổ khi còn dòng chưa đếm. V32-04, 05: hóa đơn trả một phần và yêu cầu cấp phát chờ duyệt ghi cùng nhãn ở danh sách và chi tiết. V32-06: tải quyền lỗi thì hiện “Không tải được quyền của tài khoản” kèm Thử lại. V32-07: tìm theo tên loại chứng từ (“phiếu chi”, “đề nghị thanh toán”…), phiếu chi hiện tên NCC. Nhóm thấp: nút Bù tủ, Ủy quyền duyệt, Xem kho chỉ hiện khi có quyền; Việt hóa phiếu kiểm kê, yêu cầu chuyển kho; bỏ “(F37)”; hết `&quot;`; “Xem phiếu chuyển” chỉ khi đã có phiếu; phiếu nhận chuyển kho không thêm dòng. Chưa làm: danh sách Kế hoạch mua sắm và Nhật ký tích hợp HIS còn sơ sài; lý do mặc định của đề nghị hủy; nhãn nhóm “CHUYỂN KHO” trên phiếu xuất cấp phát. Trọng tâm vòng 33: kiểm lại V32-01..07, tủ trực (lập và duyệt phiếu bù), nhận chuyển kho có chênh lệch, đề nghị thu hồi lô, mẫu in các chứng từ chính.

**Vòng 61 (18/12/2026, 14:12–14:30, kiểm thử tự động trong phiên dev): kiểm lại vòng 60, đề nghị mã vật tư mới, thẩm định NCC mới, danh mục BHYT.** Bốn điểm sửa V60 đạt; luồng đề nghị mã và thẩm định NCC chạy hết. 0 mức cao, 3 trung bình (nút “Chuẩn hóa xong, trình hội đồng” hiện cho người không có quyền; thẩm định NCC duyệt được dù hồ sơ giấy tờ “Thiếu”, NCC không chuyển “Đang thẩm định” khi chờ duyệt; danh mục BHYT không xuất được mẫu nào vì chưa có vật tư gán mẫu, trang không gợi ý), 5 thấp. Chi tiết ở mục “Kết quả vòng 61”.

**Phản hồi của dev sau vòng 61 (18/12/2026): đã sửa V61-01 đến V61-04, V61-06 đến V61-08; V61-05 giữ nguyên.** V61-01: nút “Chuẩn hóa xong, trình hội đồng” và “Dùng mã hiện có” chỉ hiện cho chuyên viên danh mục, Trưởng phòng VT và quản trị, đúng với quyền ở máy chủ. V61-02: khi hệ thống tính hồ sơ giấy tờ NCC là “Thiếu” hoặc hết hạn, không trình / duyệt được nếu mục 1 checklist ghi “Đạt”; câu báo nêu giấy tờ còn thiếu và hướng dẫn bổ sung ở trang NCC. Khi trình duyệt, NCC chuyển “Đang thẩm định”. V61-03: nếu mẫu 04/DM hoặc 06/DM chưa có vật tư, trang Danh mục BHYT liệt kê các vật tư có BHYT chưa gán “Mẫu danh mục” (hiện có 10 mã), bấm vào để gán. Việc gán là dữ liệu của bệnh viện, dev không tự gán. Thấp: đề nghị mã không còn nút Hủy. Tệp xuất Phiếu kho có Tổng SL và Tổng giá trị. Trang lô hiện “Đã tắt (không dùng nữa)” kèm ghi chú. Khối chứng từ liên quan (ví dụ phiếu nhập trên đơn mua) ghi “Đã hủy” cho chứng từ hủy. Độ trùng ở trang hội đồng hiện dạng %. Chưa làm: V61-05 mã vật tư luôn tự sinh theo quy tắc mã (cố ý, không cho đề xuất mã tay). V61-06 giá trị tiếng Anh trong tệp xuất giữ nguyên vì tệp dùng để nhập lại. /bhyt-catalog vẫn mở được với vai không có quyền nhưng máy chủ chặn dữ liệu. Lô cũ của v60 không áp ngược. Trọng tâm vòng 62: kiểm lại V61 (nút chuẩn hóa theo vai; thẩm định NCC thiếu giấy tờ bị chặn, NCC “Đang thẩm định” khi chờ duyệt; danh mục BHYT gợi ý vật tư); các nhánh còn lại của đề nghị mã (Sửa thông tin, Ngừng sử dụng, khẩn cấp, Bổ sung / Không đồng ý) và thẩm định NCC (Từ chối, Rút lại).

**Vòng 60 (18/12/2026, 10:29–10:53, kiểm thử tự động trong phiên dev): kiểm lại vòng 59, hồi quy tổng thể mua → nhập → cấp phát (khoa nhận trên di động) → kiểm kê → hóa đơn → chi → công nợ → hủy ngược.** Các luồng chính chạy thông, số khớp SELECT ở từng bước. 0 mức cao, 1 trung bình (xuất Excel Phiếu nhập / Phiếu kho chưa có cột Chứng từ, phiếu trả NCC vẫn dương), 4 thấp. Chi tiết ở mục “Kết quả vòng 60”.

**Phản hồi của dev sau vòng 60 (18/12/2026): đã sửa V60-01, V60-03, V60-04, V60-05; V60-02 chưa làm.** V60-01: tệp Excel xuất Phiếu nhập / Phiếu kho có thêm cột “Chứng từ (0 nháp · 1 đã ghi sổ · 2 đã hủy)”; phiếu trả NCC mang dấu âm ở cả đầu phiếu (tổng SL, tổng giá trị) và từng dòng (SL, thành tiền), như tệp Hóa đơn mua. V60-03: trang Nhiệt độ, độ ẩm ẩn hẳn khối nhập lần đo với vai chỉ xem (Kiểm toán, QC…), chỉ còn dòng “Vai trò của anh/chị chỉ xem lần đo”. V60-04: cảnh báo “tủ đang có phiếu bù chưa ghi sổ” hiện mỗi lần lưu phiếu nháp trùng, không chỉ lần đầu. V60-05: hủy phiếu nhập mà lô không còn tồn ở đâu thì lô được tắt, kèm ghi chú “Phiếu nhập … đã hủy — lô không còn tồn”. Thêm: Trưởng phòng và quản trị xóa được điểm đo không còn lần đo (điểm còn lần đo thì hệ thống vẫn chặn; điểm đo v59 / v60 chưa xóa, chờ anh). Chưa làm: V60-02 giá trị trạng thái tiếng Anh trong tệp CSV giữ nguyên vì tệp dùng để nhập lại. Ghi chú: trong vòng 60 có chứng từ do người khác tạo trên site thử (đơn mua SC-PO-2026-02532 của truongphong.vattu@bv.local; phiếu nhập SC-PR-2026-02535 và BBKN-2026-0027 bằng Administrator); kiểm thử tự động không đụng vào. Trọng tâm vòng 61: kiểm lại V60 (xuất Excel phiếu nhập / phiếu kho, ẩn ô đo, cảnh báo phiếu bù khi lưu lại, lô của phiếu nhập hủy). Vòng tự động tiếp theo chờ anh quyết có chạy tiếp khi có người khác đang dùng site không.

**Vòng 59 (18/12/2026, 09:56–10:22, kiểm thử tự động trong phiên dev): kiểm lại vòng 58 (hủy đợt sau chốt đếm, Aging, cột Chứng từ, dải thử di động, PF-01), rà nhiệt độ / độ ẩm, tủ trực, thu hồi lô, ABC-VEN, đánh giá NCC.** Mọi mục V58 đạt (hai mục đạt một phần). 0 mức cao, 2 trung bình (ô nhiệt độ bỏ dấu phẩy — gõ “5,2” thành 52, sinh sự cố / cảnh báo không xóa được; tệp xuất không phân biệt phiếu đã hủy / phiếu trả / giấy báo nợ, số giấy báo nợ dương), 10 thấp. Chi tiết ở mục “Kết quả vòng 59”.

**Phản hồi của dev sau vòng 59 (18/12/2026): đã sửa V59-01, V59-02, V59-04 đến V59-11; V59-03 và V59-12 chưa làm.** V59-01: ô nhiệt độ / độ ẩm ở trang Nhiệt độ, độ ẩm nhận dấu phẩy thập phân (5,2 = 5,2 °C); gõ ký tự khác số thì báo lỗi, không ghi. Xóa sự cố nhiệt độ còn nháp (ví dụ do lần đo nhập nhầm) sẽ gỡ luôn cảnh báo chưa xử lý và liên kết từ lần đo; thủ kho xóa được sự cố nháp. Tester có thể xóa SC-SCMT-2026-02511 của v59. V59-02: tệp xuất danh sách chứng từ (phiếu nhập, phiếu kho, hóa đơn…) luôn có cột “Chứng từ (0 nháp · 1 đã ghi sổ · 2 đã hủy)”. Giấy báo nợ (tiền trước thuế, VAT, tổng) và phiếu trả NCC (tổng SL, tổng giá trị) mang dấu âm như trên màn hình. Thấp: chi tiết phiếu chi không còn trường kỹ thuật “sc credit offsets”. Lệnh thu hồi ghi “Vị trí ảnh hưởng (tự điền)”. Phiếu đếm thuộc đợt sau chốt đếm ghi “Đã chốt đếm”; phiếu đã hủy không còn nhắc “Đang đếm”. Nút Ghi lần đo và “Tạo phiếu cho NCC có giao dịch” chỉ hiện cho vai được lập. QC xóa được phiếu đánh giá NCC nháp, Trưởng phòng xóa được lệnh thu hồi nháp. Ô ngưỡng độ ẩm có gợi ý “Để 0 = không theo dõi độ ẩm”. Tồn kho không hiện vị trí cho dòng số lượng 0 / xuất không ghi lô. Lập phiếu bù tủ trực khi tủ đã có phiếu chưa ghi sổ thì có cảnh báo. Chưa làm: V59-03 giá trị lựa chọn tiếng Anh trong tệp xuất giữ nguyên vì tệp dùng để nhập lại. V59-12 “Trạng thái duyệt” của đợt đã hủy vẫn “Nháp”; diễn giải được nối thêm “Hủy: …” chứ không thay. Trọng tâm vòng 60: kiểm lại V59 (lần đo gõ 5,2; xóa sự cố SC-SCMT-2026-02511 và điểm đo thử; xuất tệp có cột Chứng từ và dấu âm; quyền nút; xóa nháp đánh giá / thu hồi). Tiếp theo là một lượt hồi quy tổng thể các luồng chính (mua → nhập → cấp phát → kiểm kê → thanh toán) với nhiều vai, tìm lỗi do các bản sửa gần đây gây ra.

**Vòng 58 (18/12/2026, 09:20–09:50, kiểm thử tự động trong phiên dev): kiểm lại vòng 57 (cấn trừ giấy báo nợ, dòng ngoài sổ, SL hỏng, di động, Tồn kho theo lô), rà Dashboard 12 vai, danh sách / xuất / in mẫu.** Cấn trừ giấy báo nợ đúng (hóa đơn và giấy báo nợ về 0, hủy phiếu chi hoàn số, chặn hủy giấy báo nợ); Tồn kho theo lô khớp sổ. 1 mức cao (Hủy đợt kiểm kê sau Chốt đếm lỗi CancelledLinkError, đợt kẹt ở “Chờ ký biên bản”), 4 trung bình, 5 thấp. Chi tiết ở mục “Kết quả vòng 58”.

**Phản hồi của dev sau vòng 58 (18/12/2026): đã sửa V58-01 đến V58-10, trừ phần ghi dưới.** V58-01: “Hủy đợt” nay ghi thẳng trạng thái đợt sau khi hủy các phiếu đếm, không lưu lại cả đợt nữa (lần lưu lại đó gây lỗi liên kết tới phiếu vừa hủy). Đợt kẹt SC-DKK-2026-2480 của v58 có thể bấm Hủy đợt lại. V58-02: bảng chi tiết Công nợ NCC (Aging) trừ phần giấy báo nợ đã cấn trừ (theo phiếu chi đã ghi sổ đến ngày báo cáo) và bỏ các dòng đã về 0. V58-03: danh sách Phiếu nhập và Phiếu kho có cột “Chứng từ” (Nháp / Đã ghi sổ / Đã hủy); phiếu nhập đã hủy không còn hiện “Chờ KCS” hay hồ sơ. V58-04: dải “Môi trường thử” có trên di động, nằm trên thanh tab. V58-05: phiếu đếm thuộc đợt còn hiệu lực không hủy riêng được: nút Hủy đổi thành “Không hủy được — hủy qua nút Hủy đợt”. Thấp: ĐVT tự điền ngay khi chọn vật tư ở dòng thêm trên phiếu đếm. PF-01 cột “SL chứng từ” theo lần nhập này, không phải SL đặt cả đơn. Nhãn tiếng Việt cho các trường hóa đơn / phiếu nhập (Phiếu nhập, Trạng thái, Đối chiếu 3 chiều, ĐVT, Trạng thái KCS…), nên tiêu đề cột trong tệp xuất cũng đổi theo. Hóa đơn đã hủy không còn hiện “Còn lại”. Tồn kho ghi “Chênh lệch giá trị (không còn số lượng)” cho dòng SL 0 còn giá trị. Chưa làm: giá trị lựa chọn trong tệp xuất (Cancelled, Match, Pending…) giữ nguyên vì tệp này dùng để nhập lại. Nút “Print / Get PDF” trên /printview là trang của Frappe gốc, dev không sửa mã lõi. Dấu của giấy báo nợ trong CSV giữ như dữ liệu gốc. Trọng tâm vòng 59: hủy đợt SC-DKK-2026-2480 và một đợt mới sau chốt đếm; Aging chi tiết sau chuỗi trả NCC → phiếu chi; danh sách có cột Chứng từ; di động có dải thử; rồi rà các phân hệ còn lại (nhiệt độ / độ ẩm, tủ trực, thu hồi lô, ABC-VEN, đánh giá NCC) trên dữ liệu thử.

**Vòng 57 (18/12/2026, 08:52–09:12, kiểm thử tự động trong phiên dev): kiểm lại vòng 56, chuỗi hóa đơn → trả NCC → giấy báo nợ → đề nghị → phiếu chi trả đủ, kiểm kê có khóa giao dịch / dòng ngoài sổ / hội đồng ký / mẫu in, đối chiếu Tồn kho.** Phần lớn V56 đã sửa; khóa giao dịch, đếm lại người khác, hội đồng ký đạt. 2 mức cao (hóa đơn đã trả đủ sau giấy báo nợ vẫn còn nợ 10.500 ₫; dòng ngoài sổ trên phiếu đếm định giá 0 đ và không đánh dấu phát hiện khi đếm), 4 trung bình (không có chỗ nhập hàng hỏng khi đếm; ô SL đếm trên di động vẫn ngoài màn hình; hủy đợt sau chốt đếm không hủy phiếu đếm; Tồn kho theo lô lệch sổ, có dòng 0 cái mang giá trị), 5 thấp. Chi tiết ở mục “Kết quả vòng 57”.

**Phản hồi của dev sau vòng 57 (18/12/2026): đã sửa V57-01 đến V57-11; mẫu in PF-08 chưa có cột hàng hỏng.** V57-01: khi ghi sổ phiếu chi theo đề nghị, giấy báo nợ còn số âm của NCC được cấn trừ vào phần còn nợ của hóa đơn trong phiếu: hóa đơn về 0 / Đã thanh toán, giấy báo nợ về 0, tuổi nợ 0. Việc cấn trừ chỉ là phân bổ trong TK 331, ghi trên phiếu chi, không sinh bút toán mới. Hủy phiếu chi thì bỏ cấn trừ. Hủy giấy báo nợ đã cấn trừ bị chặn và nêu phiếu chi cần hủy trước. V57-02: dòng thêm tay trên phiếu đếm thuộc đợt được coi là hàng ngoài sổ phát hiện khi đếm: đánh dấu, tồn sổ 0, tự điền ĐVT, đơn giá = giá vốn lô (hoặc giá vốn gần nhất), có SL đếm thì tính là đã đếm. Dòng này được ghi vào sổ của đợt, nên giá trị thừa và PF-24 có số đúng. V57-03: phiếu đếm thuộc đợt có cột “SL hỏng” (nhập sau SL đếm, không vượt SL đếm); khi duyệt đợt, hệ thống chuyển số này sang kho Chờ hủy như đã có ở máy chủ. V57-04: trên màn hẹp, phiếu đếm đưa lô xuống dưới tên, thu hẹp cột tên và ô đếm để ô SL đếm nằm trong 390 px. V57-05: hủy đợt sau khi chốt đếm hủy luôn phiếu đếm đã ghi sổ, đúng với câu trong hộp thoại; số liệu tổng kết của đợt được giữ làm hồ sơ. V57-06: Tồn kho (và tra cứu di động) hiện số theo lô đúng sổ kho, không còn dồn phần xuất không ghi lô vào lô. Phần âm không lô hiện riêng với nhãn “Xuất không ghi lô (chờ gán lô)”; tổng theo kho vẫn khớp sổ. Thấp: bỏ lựa chọn nguyên nhân rỗng khi ký biên bản. Bỏ lặp “Kho Kho …” trong thông báo khóa giao dịch. Ô chọn (hội đồng…) gõ chữ không khớp thì hiện dòng “Không có … phù hợp — ô chưa được chọn”. Phiếu đếm thuộc đợt không còn nút Ghi sổ. Banner Môi trường thử trên di động không còn bị ép cột. Chưa làm: mẫu in PF-08 chưa thêm cột hàng hỏng. Phiếu đếm v57 SC-ICS-2026-02407 vẫn “Counted” vì hủy trước bản sửa. Trọng tâm vòng 58: chuỗi hóa đơn → trả NCC → giấy báo nợ → đề nghị → phiếu chi: hóa đơn và giấy báo nợ về 0, tuổi nợ / R-08 / lịch thanh toán 0; hủy phiếu chi thì quay lại đúng số; hủy giấy báo nợ đã cấn trừ bị chặn. Kiểm kê trên lô thử: dòng ngoài sổ, SL hỏng, di động 390 px, hủy đợt sau chốt đếm. /stock-balance theo lô so với sổ.

**Vòng 56 (18/12/2026, 08:19–08:45, kiểm thử tự động trong phiên dev): kiểm lại vòng 55 (đơn giá cấp phát, VAT hóa đơn / giấy báo nợ, sự cố hóa chất), chuỗi thầu → hợp đồng → mua → nhập → hóa đơn → trả NCC → thanh toán, đợt kiểm kê nhiều kho đếm mù có đếm lại → chốt → ký → duyệt.** Phần lớn V55 đã sửa; tổng hóa đơn 70.000 đúng; kiểm kê chạy trọn, chỉ điều chỉnh lô thử. 0 mức cao, 4 trung bình (hóa đơn lưu số lẻ chưa làm tròn trong cơ sở dữ liệu; di động còn dòng không lô âm −1 hiện “Tồn 0”; sự cố hóa chất lập xong không xóa được và sinh cảnh báo Nghiêm trọng; phiếu cấp phát hiện sai đơn giá trước khi lưu), 7 thấp. Chi tiết ở mục “Kết quả vòng 56”.

**Phản hồi của dev sau vòng 56 (18/12/2026): đã sửa V56-01 đến V56-11.** V56-01: hóa đơn (kể cả giấy báo nợ) làm tròn tiền tới đồng. Đơn giá giữ 2 số lẻ, thành tiền từng dòng và VAT làm tròn. Ví dụ 20 × 3.500 gồm VAT 5%: 3.333,33 → 66.667 + 3.333 = 70.000; trả 4: 14.000. Các hóa đơn thử v56 đã hủy nên không còn số lẻ tồn đọng. V56-02: tra cứu di động không hiện dòng số lượng 0 (dòng −1 không lô đã được trừ vào lô theo FEFO, tổng khớp sổ). V56-03: An toàn hóa chất và Trưởng phòng xóa được sự cố hóa chất lập nhầm; cảnh báo chưa xử lý do sự cố sinh ra bị xóa theo. Cảnh báo đã xử lý thì chặn xóa. V56-04: đơn giá điền sẵn khi chọn vật tư / kho trên phiếu cấp phát nay là giá vốn của lô FEFO, cùng cách tính với lúc lưu. Thấp: trên màn hẹp, phiếu đếm ẩn cột #, Mã VT, Vị trí để ô SL đếm nằm trong màn hình. Gợi ý ngưỡng đếm lại ghi “theo đợt kiểm kê, mặc định 2%”. Người đếm hiện họ tên. Ô trên phiếu đếm đổi thành “Chờ đếm lại” (còn chờ) kèm “Đã đếm lại 1/1”, khớp với đợt. Trang Không có quyền ghi tên trang (“Tồn kho”, “Báo cáo kho”…). Đợt kiểm kê chỉ có nút Trình duyệt khi đã ký biên bản (Chờ duyệt xử lý); đợt đã hủy không còn khung phê duyệt. Hộp thoại Hủy đợt nêu trước: phiếu đếm chuyển Đã hủy, kho được mở khóa, muốn kiểm kê lại thì lập đợt mới. Chưa làm: sự cố SC-SCHC-2026-02394 và cảnh báo của v56 vẫn còn, tester có thể xóa bằng test.chemical ở vòng sau. Các câu hỏi nghiệp vụ của vòng 55 (cách tính BHYT, f31, chính sách VAT đầu vào) vẫn chờ anh. Trọng tâm vòng 57: kiểm lại V56 (xóa sự cố SC-SCHC-2026-02394 bằng test.chemical; hóa đơn / giấy báo nợ số tròn trong cơ sở dữ liệu, thanh toán đủ còn nợ 0; phiếu đếm trên di động); kiểm kê có khóa giao dịch, hàng hỏng, dòng ngoài sổ, hội đồng ký và mẫu in (chỉ trên lô thử).

**Vòng 55 (18/12/2026, 07:49–08:12, kiểm thử tự động trong phiên dev): kiểm lại vòng 54, chuỗi đấu thầu → hợp đồng → mua → hóa đơn → giấy báo nợ → thanh toán, cấp phát cho bệnh nhân, Quyết toán BHYT, hóa chất, di động dược / khoa.** Đa số mục V54 đạt; Quyết toán BHYT khớp từng dòng. 2 mức cao (cấp phát cho bệnh nhân sửa được đơn giá tùy ý, giá này dùng tính BHYT và ghi giá trị xuất kho; hóa đơn lập từ phiếu nhập cộng thêm VAT 10% lên đơn giá hợp đồng đã gồm VAT 5%), 6 trung bình, 4 thấp. Chi tiết ở mục “Kết quả vòng 55”.

**Phản hồi của dev sau vòng 55 (18/12/2026): đã sửa V55-01 đến V55-04, V55-06, V55-07 và V55-09 đến V55-12; V55-05 và V55-08 chờ anh quyết.** V55-01: phiếu cấp phát người bệnh nay lấy đơn giá theo giá vốn của lô tại kho, máy chủ tính lại mỗi lần lưu. Ô Đơn giá (giá vốn lô) chỉ đọc. Tiền BHYT, người bệnh trả và giá trị xuất kho đều theo giá này. V55-02: dòng hợp đồng khung có thêm thuế suất VAT, lấy từ kết quả lựa chọn nhà thầu (đơn giá trúng thầu đã gồm VAT). Hóa đơn lập từ phiếu nhập tách giá chưa VAT theo thuế suất đó: 3.500 gồm VAT 5% → 3.333,33 + VAT, tổng đúng 70.000 cho 20 cái. Đối chiếu ba chiều so tổng gồm VAT với phiếu nhập / đơn mua. Giấy báo nợ lấy cùng thuế suất và đơn giá của hóa đơn gốc. Áp dụng cho hợp đồng tạo từ nay; hợp đồng có sẵn chưa có thuế suất trên dòng nên vẫn như cũ. V55-03: mục Thông tin chính trên trang chứng từ hiện họ tên thay email (phiếu chi, …). V55-04: tỷ lệ BHYT trên phiếu nhập tay chỉ đọc, kèm giải thích: không có thẻ thì 0%, cấp phát có BHYT phải đi qua HIS (SupplyCore không nhập số thẻ, theo F31). V55-06: vai An toàn hóa chất lập và sửa được sự cố hóa chất; SDS / GHS trên danh mục vật tư vẫn do người quản lý danh mục sửa. V55-07: tồn trên di động là con số sau khi trừ phần xuất không ghi lô theo FEFO (tổng khớp sổ kho); dòng còn 0 không hiện nữa. test.ward thấy tồn mọi kho vì phạm vi đang gán toàn bộ kho; báo cáo kho bị chặn vì vai Khoa không có quyền xem sổ kho. Thấp: phiếu cấp phát đã ghi sổ không còn khối hướng dẫn FEFO; yêu cầu vật tư từ hợp đồng chọn kho chính đang giữ nhiều nhất các vật tư của hợp đồng; trang Không có quyền ghi “Trang cần mở: tạo mới Cấp phát người bệnh” (và nút quay lại đi đúng đường dẫn thật); hộp thoại hủy đề nghị thanh toán báo trước phiếu chi nháp sẽ bị xóa. Chưa làm, chờ anh quyết: V55-05 cách tính mức BHYT (lấy tỷ lệ nhỏ hơn hay nhân hai tỷ lệ) — đây là quy tắc nghiệp vụ, dev không tự đổi. V55-08 họ tên / số thẻ trên phiếu cấp phát mẫu — chỉ xử lý bằng patch f31, chưa chạy vì cần xác nhận bằng văn bản của bệnh viện. Ngoài ra: kho thực tế ghi theo giá phiếu nhập (đã gồm VAT), còn sổ cái tách VAT — phù hợp khi VAT được khấu trừ, cần anh xác nhận chính sách VAT đầu vào của bệnh viện. Trọng tâm vòng 56: kiểm lại V55 (cấp phát nhập tay xem đơn giá; chuỗi kết quả thầu → hợp đồng → nhập → hóa đơn tổng 70.000, giấy báo nợ; sự cố hóa chất bằng test.chemical); rồi rà quy trình kiểm kê đầy đủ có đếm lại và đợt kiểm kê nhiều kho.

**Vòng 54 (18/12/2026, 07:15–07:41, kiểm thử tự động trong phiên dev): kiểm lại vòng 53, luồng kế hoạch lựa chọn nhà thầu → gói thầu → kết quả → hợp đồng khung → yêu cầu vật tư / đơn mua theo hợp đồng → hủy đơn trả lại số lượng.** Luồng đấu thầu – hợp đồng chạy trọn, số còn lại của hợp đồng giảm và hoàn lại đúng. 0 mức cao, 5 trung bình (tạo yêu cầu vật tư từ hợp đồng điền sẵn kho tạm “Kho Khoa ICU - Đang chuyển”; phần lô ở kho Chờ hủy vẫn trông như dùng được, ghi chú “Một phần” không hiện; trang thực hiện hợp đồng còn liệt kê hợp đồng đã thanh lý; kế toán không xóa được phiếu chi nháp của mình; báo cáo kho test.ward R-04 trống không giải thích), 6 thấp. Chi tiết ở mục “Kết quả vòng 54”.

**Phản hồi của dev sau vòng 54 (18/12/2026): đã sửa V54-01 đến V54-10, trừ phần ghi dưới.** V54-01: tạo yêu cầu vật tư từ hợp đồng khung nay mặc định kho chính dùng được (không bao giờ là kho tạm Đang chuyển / Chờ hủy…), trong phạm vi người lập; không có kho phù hợp thì bắt chọn. V54-02: R-04 ghi trạng thái theo vị trí (dòng ở kho Chờ hủy ghi “Chờ hủy”). Tra cứu tồn di động gắn nhãn trạng thái kho tạm cho các dòng đó. Trang lô có thêm “Trạng thái lô” và “Ghi chú trạng thái” (ví dụ “Một phần: 3 ở kho Chờ hủy”). V54-03: trang Tình hình thực hiện hợp đồng (bảng số lượng) bỏ hợp đồng đã chấm dứt / thanh lý; bảng giá trị (R-09) ghi trạng thái dưới ngày hết hạn cho hợp đồng không còn chạy. V54-04: kế toán / kế toán trưởng xóa được phiếu chi nháp; hủy đề nghị thanh toán thì tự xóa phiếu chi nháp lập theo đề nghị đó, có thông báo. V54-05: phạm vi của test.ward đang là toàn bộ kho, nên ô Kho đúng là toàn viện. R-04 trống vì vai Khoa không có quyền xem sổ kho; nay trang báo rõ “Vai trò của anh/chị không được xem sổ kho…” ngay trên trang thay vì bảng trống. Thấp: mục Thông tin chính trên trang chi tiết (phiếu chi, …) và “Người tạo” của hợp đồng hiện họ tên. Nút “Đã phát hành hồ sơ”, “Đang đánh giá”, “Nhập kết quả trúng thầu”, “Hủy thầu” chỉ hiện cho cán bộ đấu thầu / Trưởng phòng / quản trị. “Tạo hợp đồng” trên kết quả mở luôn hợp đồng vừa tạo. Giấy báo nợ: cột Còn lại trong danh sách để trống; khối hóa đơn trên phiếu trả NCC ghi “13.200 ₫ (giảm công nợ)”. Chưa làm: quyền ghi / xóa của Giám đốc trên kế hoạch lựa chọn nhà thầu nháp (V54-07 phần đầu) là theo cấu hình quyền hiện có, cần anh / bệnh viện xác nhận có bỏ không. Tên tệp trùng nội dung (V54-09) và “Auto-approved by seed script” trong dữ liệu mẫu (V54-11) để nguyên. Trọng tâm vòng 55: kiểm lại V54. Sau đó rà phân hệ BHYT và cấp phát cho bệnh nhân (đồng bộ HIS / phiếu cấp phát, quyết toán BHYT, trần BHYT) và nhóm hóa chất (an toàn hóa chất, SDS), trên dữ liệu thử.

**Vòng 53 (18/12/2026, 06:42–07:11, kiểm thử tự động trong phiên dev): kiểm lại vòng 52 (phiếu chi, séc, giấy báo nợ, lịch thanh toán, chi phí kỳ, tách lô sang Chờ hủy), cấp phát cho khoa từ lô vừa tách, khoa nhận hàng trên di động.** Mọi điểm sửa của V52 trong phạm vi chạy đúng. 0 mức cao, 2 trung bình (giấy báo nợ hiện ba trạng thái mâu thuẫn; trạng thái cấp lô không khớp phần hàng ở từng kho), 5 thấp. Chi tiết ở mục “Kết quả vòng 53”.

**Phản hồi của dev sau vòng 53 (18/12/2026): đã sửa V53-01 đến V53-07.** V53-01: giấy báo nợ đã ghi sổ hiện thống nhất “Giảm công nợ” ở đầu trang, thẻ trạng thái và cột trạng thái trong danh sách Hóa đơn mua. Thẻ “Đã trả” / “Còn phải trả” thay bằng một thẻ “Giảm công nợ NCC” (số dương, ghi chú trừ vào số phải trả NCC). V53-02: khi chỉ một phần lô nằm ở kho tạm (Chờ hủy…), trạng thái lô theo phần còn dùng được (“Khả dụng”) kèm ghi chú “Một phần: 3 ở kho Chờ hủy”; trạng thái theo từng kho vẫn xem ở R-04 / thẻ kho. Tab Đề xuất hủy lấy mọi hàng đang nằm ở kho Chờ hủy. Thấp: người duyệt hiện họ tên ở trường Người duyệt, Đã duyệt, các bước duyệt (yêu cầu chuyển kho, hợp đồng); rê chuột thấy email. Hộp xác nhận “Lập đề nghị hủy” phân biệt hàng đã ở kho Chờ hủy (“Lập đề nghị hủy cho … lô?”) với hàng sẽ chuyển. Phiếu chi theo đề nghị chỉ gợi ý hóa đơn của đề nghị. R-01 tick “Gộp kho tạm” nay gộp kho con vào kho chính, bỏ các dòng chuyển nội bộ kho chính ↔ kho con (tồn cuối không đổi). Ô Kho ở Báo cáo kho chỉ liệt kê kho trong phạm vi của người dùng. Tài khoản chưa được gán kho / khoa (như test.ward) thấy thông báo “chưa được gán phạm vi” thay vì bảng trống. Chưa làm: việc test.ward nhận hàng vào kho khoa khi chưa gán phạm vi là theo yêu cầu chuyển kho; gán phạm vi cho tài khoản thử là việc cấu hình, dev không tự đổi. Lô v53 VTTH-SYR-5ML-202811-013 sẽ cập nhật ghi chú ở lần đổi trạng thái kế tiếp. Trọng tâm vòng 54: kiểm lại V53. Sau đó rà luồng đấu thầu: kế hoạch lựa chọn nhà thầu → gói thầu → kết quả → hợp đồng khung → lệnh gọi hàng / đơn mua theo hợp đồng → theo dõi số còn lại của hợp đồng, trên dữ liệu thử (không sửa kế hoạch / gói / hợp đồng có sẵn).

**Vòng 52 (18/12/2026, 06:00–06:33, kiểm thử tự động trong phiên dev): kiểm lại vòng 51, chuỗi nhận hàng → hóa đơn → trả NCC một phần → giấy báo nợ, hủy vật tư.** Trả hàng, giấy báo nợ, tuổi nợ, R-08 và hủy vật tư chạy đúng. 4 mức cao (ô chọn hóa đơn trên phiếu chi trống hoàn toàn — bản sửa V51-01 làm hỏng; phiếu chi Séc ghi Có 1111 tiền mặt; Chi phí vật tư kỳ cộng giấy báo nợ thay vì trừ; đổi trạng thái một phần lô làm đổi cả lô, 17 cái còn dùng được bị đưa sang Chờ hủy không hỏi lại), 3 trung bình, 6 thấp. Chi tiết ở mục “Kết quả vòng 52”.

**Phản hồi của dev sau vòng 52 (18/12/2026): đã sửa V52-01 đến V52-12; V52-13 chưa làm.** V52-01: lỗi do bản sửa V51 (bộ lọc “còn nợ > 0” bị hiểu thành “bằng”). Bộ lọc cố định nay hiểu đúng toán tử. Ô hóa đơn trên phiếu chi lại hiện hóa đơn đã ghi sổ, còn nợ, đúng NCC (đã thử truy vấn bằng vai kế toán). V52-02: phiếu chi Séc ghi Có 1121 như chuyển khoản và có cảnh báo số dư; chỉ tiền mặt ghi 1111. Phiếu thử SC-PE-2026-02152 đã hủy, không cần sửa sổ. V52-03: Chi phí vật tư kỳ trừ giấy báo nợ (số lượng, tiền hàng, tổng gồm VAT); số hóa đơn không đếm giấy báo nợ. V52-04: chuyển một phần lô sang Chờ hủy bằng phiếu đổi trạng thái hoặc đề nghị hủy chỉ đưa phần đó vào kho Chờ hủy; phần còn ở kho dùng được không bị khóa. Hủy xong phần ở kho Chờ hủy thì lô trở lại trạng thái theo vị trí. Tab Đề xuất hủy chỉ lấy hàng đang nằm ở kho Chờ hủy, lô hết hạn hoặc lô thu hồi / khóa cả lô. Bấm “Lập đề nghị hủy” có hộp xác nhận liệt kê lô, kho, số lượng. Dữ liệu thử của vòng 52 (17 cái lô VTTH-SYR-5ML-202811-011 đã ở kho Chờ hủy) dev chưa trả về. V52-05: Lịch thanh toán trừ giấy báo nợ chưa cấn trừ vào số còn đề nghị được (hóa đơn đến hạn trước trừ trước, có dòng “đã trừ giấy báo nợ …”). Lập đề nghị từ lịch lấy số đã trừ. Đề nghị vượt công nợ ròng của NCC bị chặn, có nêu giấy báo nợ. V52-06: giấy báo nợ đã ghi sổ hiện nhãn “Giảm công nợ” ở đầu trang. V52-07: chuyển trạng thái lô không hợp lệ thì câu báo nêu các trạng thái được phép và cách làm (Biệt trữ / Tạm khóa trước, hoặc Hủy vật tư → Lập đề nghị hủy). Thấp: Séc hiện tiếng Việt ở trang xem; phần trăm dùng dấu phẩy; ô trên phiếu trả NCC đọc “SL trả dòng …”; báo cáo Giá trị hủy có kỳ cho đề nghị không có ngày hủy; người duyệt hiện họ tên (rê chuột thấy email). Chưa làm: V52-13 (đề nghị hủy: trạng thái “Đã hủy” trùng chữ với hủy chứng từ) — đổi giá trị trạng thái phải sửa dữ liệu đề nghị hủy có sẵn, dev chờ anh quyết. Giấy báo nợ hiện chỉ được trừ trên lịch / đề nghị, chưa có bút toán cấn trừ tự động với phiếu chi. Trọng tâm vòng 53: phiếu chi trực tiếp và theo đề nghị (ô chọn hóa đơn, câu “không có trong đề nghị thanh toán”); séc ghi 1121; trả NCC → lịch thanh toán / đề nghị đã trừ giấy báo nợ; chuyển một phần lô sang Chờ hủy rồi hủy, phần còn lại vẫn cấp phát được; Chi phí vật tư kỳ khi có giấy báo nợ.

**Vòng 51 (18/12/2026, 05:28–05:56, kiểm thử tự động trong phiên dev): kiểm lại vòng 50, thanh toán một phần qua hai đề nghị, tạm ứng, duyệt đề nghị thanh toán trên di động.** Thanh toán một phần chạy đúng; còn nợ, tuổi nợ, sổ cái 331, lịch thanh toán khớp từng bước; duyệt trên di động đạt. 0 mức cao, 2 trung bình (ô chọn hóa đơn trên phiếu chi liệt kê cả hóa đơn đã hủy / NCC khác, lỗi tiếng Anh; phương thức “Séc” không lưu được), 5 thấp. Chi tiết ở mục “Kết quả vòng 51”.

**Phản hồi của dev sau vòng 51 (18/12/2026): đã sửa V51-01 đến V51-07.** V51-01: ô chọn hóa đơn trên phiếu chi chỉ gợi ý hóa đơn đã ghi sổ, còn nợ, đúng NCC của phiếu. Nếu vẫn liên kết tới chứng từ đã hủy thì câu báo là “Dòng 2: SC-PI-… đã hủy — không chọn được; chọn chứng từ còn hiệu lực” thay câu tiếng Anh. Phiếu chi theo đề nghị vẫn do máy chủ kiểm, chỉ nhận hóa đơn của đề nghị. V51-02: lựa chọn “Séc” nay gửi đúng giá trị DocType nhận, lưu được. Thấp: Chi phí vật tư kỳ làm tròn % sao cho cộng đủ 100,0% và có dòng Tổng (đã kiểm trên trình duyệt: 12 nhóm cộng 100,0). Cấp duyệt hiện “Trưởng phòng” / “Giám đốc”. Cảnh báo số dư tài khoản ghi ₫. Phần trăm dùng dấu phẩy (37,9%). Đề nghị tạm ứng với hợp đồng không có điều khoản tạm ứng báo “Hợp đồng … không quy định tạm ứng”, còn vượt mức thì ghi số còn được tạm ứng có ₫. Phiếu chi theo đề nghị ẩn nút “Lấy hóa đơn chưa thanh toán của NCC”. Chưa làm: chưa có hợp đồng khung nào có tỷ lệ tạm ứng để thử luồng tạm ứng – khấu trừ. Dev không sửa hợp đồng có sẵn; nếu anh đồng ý, dev hoặc tester sẽ tạo một hợp đồng khung thử có tạm ứng. Trọng tâm vòng 52: Séc và ô chọn hóa đơn trên phiếu chi; thêm hóa đơn ngoài đề nghị (cần một NCC có hai hóa đơn còn nợ: lập hai hóa đơn, đề nghị chỉ chứa một). Sau đó chuyển sang mảng chưa rà kỹ gần đây: trả hàng NCC (giấy báo nợ, công nợ âm) và hủy vật tư hết hạn (đề nghị hủy → duyệt → xuất hủy), trên dữ liệu thử.

**Vòng 50 (18/12/2026, 04:53–05:21, kiểm thử tự động trong phiên dev): kiểm lại vòng 49, luồng thanh toán đầy đủ (giao 3 lần – 3 hóa đơn – lịch thanh toán – đề nghị thanh toán – phiếu chi – công nợ), Báo cáo tài chính.** Kiểm lại V49 gần như đạt hết; hóa đơn từng lần nhận “Khớp”; đề nghị → phiếu chi → hết nợ, bút toán và tuổi nợ khớp. 1 mức cao (phiếu chi lập từ đề nghị đã duyệt thêm được hóa đơn ngoài đề nghị, chi vượt số duyệt, kế toán tự duyệt), 2 trung bình (trình phiếu chi khi còn thay đổi chưa lưu; Chi phí vật tư kỳ trộn có / không VAT), 4 thấp. Chi tiết ở mục “Kết quả vòng 50”.

**Phản hồi của dev sau vòng 50 (18/12/2026): đã sửa V50-01 đến V50-07.** V50-01: phiếu chi lập theo đề nghị thanh toán đã duyệt chỉ chi được đúng các hóa đơn có trong đề nghị. Số chi cho từng hóa đơn không vượt số đề nghị còn được chi (trừ các phiếu chi trước). Số tiền chi phải bằng tổng phân bổ. Thêm hóa đơn ngoài đề nghị thì bị chặn: “Hóa đơn … không có trong đề nghị thanh toán … — hóa đơn khác cần lập đề nghị thanh toán riêng”. Mọi phiếu chi (kể cả không theo đề nghị) không chi được hóa đơn đang giữ thanh toán, còn chênh lệch hóa đơn điện tử hoặc phiếu nhận thiếu chứng từ, cùng điều kiện với Lịch thanh toán. V50-02: bấm Trình duyệt khi biểu mẫu còn thay đổi chưa lưu thì bị chặn, kèm câu “Còn thay đổi chưa lưu — bấm Lưu (và sửa lỗi nếu có) trước khi trình duyệt”. V50-03: Chi phí vật tư kỳ: số lớn và các dòng nhóm cùng tính tiền hàng chưa VAT, % cộng đủ 100%; dòng dưới ghi VAT và tổng gồm VAT. Thấp: lỗi phân bổ vượt ghi “Dòng 3 – hóa đơn …: phân bổ 60.000 ₫ vượt số còn nợ 49.500 ₫”. Tệp ủy nhiệm chi ghi số nguyên (181500). Quyết toán BHYT ghi đủ số. Nhóm tuổi nợ thống nhất “1–30 ngày” (quá hạn 1–30 ngày). Hộp thoại hủy chỉ dặn “Tạo bản sửa đổi” khi người dùng có quyền lập lại, và nút đóng là “Quay lại”. Trọng tâm vòng 51: thử lại phiếu chi theo đề nghị (thêm hóa đơn ngoài đề nghị, sửa số vượt, trình khi chưa lưu); thanh toán một phần (đề nghị chi một phần hóa đơn, hai phiếu chi); tạm ứng và khấu trừ tạm ứng; Chi phí vật tư kỳ đối chiếu số; giao diện di động cho người duyệt đề nghị thanh toán.

**Vòng 49 (18/12/2026, 04:21–04:49, kiểm thử tự động trong phiên dev): kiểm lại vòng 48, luồng mua có PO giao 3 lần – 3 hóa đơn – lịch thanh toán – công nợ.** Phần lớn mục V48 đạt; sổ cái 331, tuổi nợ, R-08 khớp. 1 mức cao (đơn mua có từ 2 phiếu nhập: hóa đơn từng lần vẫn “Lệch”, tạm giữ thanh toán, không lập được đề nghị thanh toán), 3 trung bình (hóa đơn vượt số đã nhận không bị chặn; phiếu QC của phiếu nhập đã hủy còn trong việc chờ; thủ kho không thấy cảnh báo thiếu chứng từ nhận hàng của phiếu mình lập), 4 thấp. Chi tiết ở mục “Kết quả vòng 49”.

**Phản hồi của dev sau vòng 49 (18/12/2026): đã sửa V49-01 đến V49-08; còn để lại 18 phiếu QC nháp cũ.** V49-01: hóa đơn lập từ một phiếu nhập nay đối chiếu với đúng phiếu nhập đó, không phải tổng mọi phiếu nhập của đơn mua. Giao 3 lần, mỗi lần một hóa đơn 60.000 ₫ thì từng hóa đơn đều “Khớp”, không phải giải trình, không bị tạm giữ thanh toán. Tổng các hóa đơn vẫn không được vượt đơn mua quá trần. V49-02: hóa đơn ghi số lượng vượt phiếu nhập thì câu báo lệch nêu rõ “Vượt số đã nhận: \<vật tư>: hóa đơn 20, phiếu nhập 15 (vượt 5)”; hóa đơn thành “Lệch” và phải giải trình. V49-03: hủy phiếu nhập thì xóa luôn các phiếu QC chưa đánh giá của nó; phiếu QC đã đánh giá thì giữ làm hồ sơ. Còn 18 phiếu QC nháp cũ của các vòng trước (phiếu nhập đã hủy, đều do tài khoản thử tạo): dev chưa xóa vì là dữ liệu kiểm thử, chờ anh đồng ý. V49-04: cảnh báo “Thiếu chứng từ nhận hàng” nay gửi trước tiên cho người lập phiếu nhập. Cảnh báo cũ SC-ALR-2026-00001926 giữ nguyên người nhận. Thấp: phiếu kiểm kê bỏ ký hiệu ₫ lặp; phiếu đếm đã hủy không còn nút “Tạo bản sửa đổi” (phiếu đếm sinh từ đợt); hộp thoại hủy phiếu nhập còn biên bản kiểm nhập báo chặn ngay, kèm tên biên bản; hộp thoại thao tác (Tạm ẩn, Phân công…) dùng nút “Quay lại”; lưu lại thì thông báo mới thay thông báo cũ. Trọng tâm vòng 50: lặp lại chuỗi giao 3 lần – 3 hóa đơn, rồi đi tiếp đề nghị thanh toán → duyệt → phiếu chi (nếu có) → công nợ, tuổi nợ, đối chiếu NCC, sổ cái; thử hóa đơn vượt số nhận và tổng vượt đơn mua; hủy phiếu nhập xem phiếu QC đi theo; cảnh báo thiếu chứng từ với thủ kho lập phiếu.

**Vòng 48 (18/12/2026, 03:37–04:12, kiểm thử tự động trong phiên dev): kiểm lại vòng 47 (hủy sai / đúng thứ tự, cảnh báo theo vai, số Tổng quan), luồng mua có PO từ đề nghị đến hóa đơn, di động kế toán / mua sắm.** Chặn hủy sai thứ tự và hủy ngược đúng thứ tự đều đúng; số cảnh báo khớp ở API, /alerts, Tổng quan, di động. 0 mức cao, 3 trung bình (hóa đơn của lần nhận một phần bị coi là lệch 3 chiều và tạm giữ thanh toán; trang chi tiết cảnh báo còn tiếng Anh và thủ kho sửa được cả cảnh báo đã xử lý; bảng phiếu đếm trong đợt kiểm kê không cập nhật tiến độ), 6 thấp. Chi tiết ở mục “Kết quả vòng 48”.

**Phản hồi của dev sau vòng 48 (18/12/2026): đã sửa V48-01 đến V48-09.** V48-01: hóa đơn của lần giao một phần nay so với phần đã nhận mà chưa lập hóa đơn (lần 2, lần 3 trừ các hóa đơn trước). Tổng các hóa đơn không được vượt đơn mua. Hóa đơn khớp phiếu nhập là “Khớp”, không phải giải trình, không trình Giám đốc, không tạm giữ thanh toán. V48-02: trang chi tiết cảnh báo chỉ đọc với mọi vai (trừ quản trị hệ thống, và chỉ với cảnh báo chưa xử lý). Xử lý / Tạm ẩn / Phân công vẫn qua nút như cũ. Máy chủ cũng chặn sửa: thủ kho không còn quyền ghi. Loại cảnh báo, loại chứng từ hiện tiếng Việt; “Lý do tạm ẩn”; câu báo lỗi không còn mã SC-E-…; cảnh báo và ghi chú mới không còn “Item … safety stock” / “Auto-resolved”. Cảnh báo cũ còn tiêu đề tiếng Anh thì để nguyên dữ liệu. V48-03: dòng phiếu trong bảng “Phiếu đếm theo kho” cập nhật sau mỗi lần nhập số đếm. Danh sách đợt có cột “Chờ đếm lại”. Ô dòng chênh lệch / giá trị thừa / thiếu chỉ hiện từ khi chốt đếm. Thấp: báo giá nháp quá hạn ghi “Hết hạn” ở đầu trang và khung Phê duyệt. Lưu phiếu so sánh có báo giá chưa duyệt / hết hạn thì có cảnh báo ngay. Đợt và phiếu kiểm kê đã hủy chỉ xem, không còn nút Trình duyệt / Lưu / Ghi sổ. Hủy phiếu nhập khi còn biên bản kiểm nhập: câu báo nêu tên biên bản cần hủy trước. Hộp thoại hủy biên bản kiểm nhập báo trước phiếu kho sẽ đảo, số lượng và kho đi / về. Bỏ lặp số tổng trên PO / PI. Ngày trong tiêu đề cảnh báo ghi dd/mm/yyyy. Hộp thoại Duyệt đổi nút “Hủy” thành “Quay lại”. Tạo PO từ yêu cầu vật tư thì mở luôn PO vừa tạo (nhiều PO: danh sách đã lọc). “Đến ngày” mặc định là hôm nay theo giờ máy (trước đây lấy giờ UTC nên trước 7h sáng ra hôm qua; sửa cả Báo cáo tài chính và Danh mục BHYT). Di động: kế toán / mua sắm / lãnh đạo mở vào tab Duyệt, tab Tiếp nhận chỉ hiện cho vai nhận hàng. Trọng tâm vòng 49: hóa đơn giao nhiều lần (2–3 phiếu nhập, mỗi lần một hóa đơn, thử vượt đơn mua) → đề nghị thanh toán → công nợ / đối chiếu NCC; trang cảnh báo với từng vai; kiểm kê có đếm lại xem bảng phiếu; tab di động theo vai.

**Vòng 47 (18/12/2026, 02:54–03:30, kiểm thử tự động trong phiên dev): kiểm lại vòng 46 (cảnh báo theo vai, thẻ Tổng quan, so sánh báo giá), hồi quy luồng nhập → kiểm nhập → chuyển kho → cấp phát khoa → kiểm kê → báo cáo, di động.** Phạm vi cảnh báo đúng với thủ kho / kế toán / khoa / Trưởng phòng VT; luồng chính chạy hết, số khớp sổ. 3 mức cao (hủy phiếu chuyển kho khi lô đã chuyển tiếp làm tồn âm; hủy được biên bản kiểm nhập / phiếu nhập khi hàng còn ở kho khoa; 6 vai vào trang Cảnh báo nhưng không đọc được cảnh báo nào), 2 trung bình, 5 thấp. Chi tiết ở mục “Kết quả vòng 47”.

**Phản hồi của dev sau vòng 47 (18/12/2026): đã sửa V47-01 đến V47-09, V47-10 sửa một phần.** V47-01 / V47-02: hủy phiếu kho hoặc biên bản kiểm nhập nay kiểm tồn theo đúng vật tư, kho và lô. Nếu hàng đã được chuyển, xuất hay cấp phát tiếp thì chặn, kèm câu “… lô … tại … : chứng từ nhập 5, nay chỉ còn 2 — hủy các chứng từ phát sinh sau trước, hoặc lập phiếu điều chỉnh”. Biên bản kiểm nhập kiểm trước khi đảo phiếu kho của nó. V47-03: các vai Mua sắm, Kiểm toán, QC, An toàn hóa chất, BHYT, Đấu thầu đã có quyền đọc cảnh báo, phạm vi vẫn theo vòng 46 (test.purchaser 12, test.auditor toàn viện). V47-04: ô “Cảnh báo đang mở” trên Tổng quan đếm theo phạm vi người xem (mua sắm 1, thủ kho 2, Trưởng phòng 11). Số liệu Tổng quan lưu tạm riêng theo phạm vi, không lẫn giữa các vai. V47-05: bảng tin di động hiện đúng các cảnh báo trong phạm vi như bản web. Thấp: trang chi tiết cảnh báo đã Việt hóa (nút Tạm ẩn, nhãn trường, lựa chọn mức độ / hành động, bỏ mã nội bộ trong chú thích). Số tiền dưới 1 triệu ghi đủ (7.500 ₫, không còn “8k”); phiếu kiểm kê ghi đủ số ở mọi ô. Ô chọn Kho ở Báo cáo kho xếp theo kho chính, kho tạm thụt vào ngay dưới (“↳ Đang chuyển (Kho …)”). Báo giá nháp đã quá hạn hiệu lực tự chuyển trạng thái “Hết hạn” và không còn nút Trình duyệt; phiếu so sánh nêu đủ mọi lý do (“chưa được duyệt, đã hết hiệu lực 17/12/2026”). V47-10: cột của đợt kiểm kê đổi tên thành “Chờ đếm lại” (là số dòng còn chờ đếm lại, nên về 0 khi xong). Chưa làm: chưa tái hiện được việc các ô Tiến độ để trống khi đang đếm (máy chủ cập nhật sau mỗi lần nhập số đếm), nhờ tester ghi lại bước nếu còn gặp. Với dữ liệu: 2 cái lô VTTH-SYR-5ML-202812-007 còn khóa tại Kho Khoa ICU, và các dòng âm có sẵn ở Kho Khoa Dược / Kho Trung chuyển, em chưa động vào, cần anh hoặc tester quyết cách xử lý. Trọng tâm vòng 48: hủy ngược chuỗi chứng từ theo đúng và sai thứ tự (chuyển kho, cấp phát, kiểm nhập, phiếu nhập); cảnh báo và số trên Tổng quan với từng vai; báo giá hết hạn; tiếp đó rà luồng mua hàng có PO (yêu cầu vật tư → đơn mua → nhận hàng → hóa đơn → thanh toán) trên dữ liệu thử.

**Vòng 46 (18/12/2026, 02:26–02:46, kiểm thử tự động trong phiên dev): kiểm lại vòng 45 (báo giá → so sánh → đơn mua), trung tâm cảnh báo theo vai, lịch sử sửa / kiểm toán, số liệu Tổng quan.** Các sửa V45 đạt (kể cả xóa nháp SC-BG-2026-01828 bằng nút). 0 cao, 4 trung bình (cảnh báo không giới hạn theo vai; so sánh vẫn nhận báo giá nháp / hết hạn và lấy làm mốc giá thấp nhất; thẻ Tổng quan mở danh sách không lọc; sắp xếp Mức độ đưa Nghiêm trọng xuống cuối), 5 thấp. Chi tiết ở mục “Kết quả vòng 46”.

**Phản hồi của dev sau vòng 46 (18/12/2026): đã sửa V46-01 đến V46-09, trừ phần ghi dưới.** V46-01: cảnh báo nay giới hạn ở máy chủ (cả danh sách và API): Trưởng phòng VT, Giám đốc, Kiểm toán, Quản trị thấy toàn viện; các vai khác chỉ thấy cảnh báo gửi cho mình / giao cho mình và cảnh báo chưa giao thuộc nghiệp vụ của vai (thủ kho: kho, lô, nhiệt độ, hóa chất, kiểm kê…; kế toán: hóa đơn, thanh toán, đối chiếu; mua sắm: đơn mua, hợp đồng, NCC…); Xử lý / Tạm ẩn cũng theo phạm vi đó. Khoa (test.ward) không còn đọc được cảnh báo không gửi cho mình qua API. V46-02 / V46-05: ghi sổ phiếu so sánh yêu cầu mọi báo giá trong phiếu đã duyệt và còn hiệu lực, câu báo nêu từng báo giá và đúng lý do (“chưa được duyệt” / “đã hết hiệu lực dd/mm/yyyy”); mốc giá thấp nhất chỉ tính từ báo giá hợp lệ; báo giá đã quá hạn hiệu lực không trình duyệt được. V46-03: thẻ Tổng quan mở danh sách đã lọc đúng điều kiện (có nhãn “Đang lọc: … — Bỏ lọc”): đơn mua đang chờ giao, đơn mua quá hạn giao, hợp đồng hết hạn trong 30 ngày, hóa đơn còn nợ, cảnh báo vật tư dưới tồn an toàn; “Lô hết hạn trong 30 ngày” mở báo cáo R-04 đặt sẵn 30 ngày; giá trị tồn kho mở Tồn kho hiện tại. V46-04: sắp xếp “Mức độ” đưa Nghiêm trọng lên đầu. Thấp: ô tiền gõ quá 2 chữ số lẻ có thông báo; nhãn “Tạm ẩn” đã quá hạn không còn hiện; tiêu đề cảnh báo cũ “Item … dưới safety stock” hiển thị tiếng Việt, bỏ lặp “HIS HIS”; thông báo so sánh dùng ₫; vai chỉ đọc không còn sửa được ô trong phần chi tiết dòng. Chưa làm: Lịch sử sửa ghi người thao tác thay (Frappe không lưu thông tin này trong bảng phiên bản — Lịch sử duyệt vẫn ghi); tệp trùng nội dung hiện tên tệp cũ (V46-07). Trọng tâm vòng 47: cảnh báo theo từng vai (thủ kho, kế toán, mua sắm, khoa) cả trên màn hình và API; so sánh có báo giá nháp / hết hạn; bấm từng thẻ Tổng quan và đối chiếu số bản ghi; sau đó rà toàn bộ luồng chính một lượt (nhập → cấp phát → kiểm kê → báo cáo) trên dữ liệu thử để tìm lỗi hồi quy.

**Vòng 45 (18/12/2026, 02:02–02:21, kiểm thử tự động trong phiên dev): kiểm lại vòng 44 (ô tiền gõ / dán, màn xem, nút theo vai), báo giá NCC → so sánh → đơn mua theo báo giá → hủy ngược.** Các sửa V44 đạt trên cả 5 loại chứng từ (CSDL, in, bằng chữ khớp). 0 cao, 2 trung bình (so sánh báo giá cho chọn và ghi sổ báo giá còn nháp; báo giá nháp kẹt không xóa được sau khi so sánh bị hủy), 4 thấp. Chi tiết ở mục “Kết quả vòng 45”.

**Phản hồi của dev sau vòng 45 (18/12/2026): đã sửa V45-01 đến V45-06, trừ phần ghi dưới.** V45-01: gửi phiếu so sánh báo giá chỉ được khi báo giá được chọn đã duyệt và còn hiệu lực; nếu báo giá được chọn không phải giá thấp nhất thì có cảnh báo nêu báo giá rẻ nhất, bắt buộc ghi lý do chọn, và chặn lý do ghi “giá thấp nhất” khi không đúng. V45-02: báo giá nháp chỉ còn bị phiếu so sánh đã hủy tham chiếu nay xóa được (tham chiếu trong phiếu đã hủy được gỡ, có ghi chú); SC-BG-2026-01828 xóa được bằng nút Xóa nháp. Thấp: ô tiền không nhận dấu trừ (số âm), gõ quá 2 chữ số thập phân thì báo “tối đa 2 chữ số thập phân”; bảng dòng của báo giá NCC (và các chứng từ dùng form tự sinh có SL, đơn giá, thành tiền) tính Thành tiền ngay khi nhập; ô chọn báo giá trên dòng đơn mua chỉ gợi ý báo giá đã duyệt của đúng NCC ở đầu phiếu; báo giá đang được dùng ở phiếu so sánh / đơn mua hiệu lực không còn nút Hủy, hiện “Không hủy được” kèm số chứng từ; nhãn đầu trang báo giá đã duyệt ghi “Đã duyệt”, phiếu so sánh ghi “Đã chọn báo giá”. Chưa làm: nút “Tạo đơn mua” từ phiếu so sánh đã gửi và cảnh báo khi đơn mua dùng báo giá khác báo giá đã chọn — cần BA xác nhận luồng; ô chọn báo giá trong bảng của phiếu so sánh vẫn liệt kê cả nháp (máy chủ chặn khi gửi). Trọng tâm vòng 46: lại luồng báo giá → so sánh → đơn mua với báo giá nháp / hết hạn / không phải giá thấp nhất; xóa báo giá nháp sau khi so sánh bị hủy; ô tiền với số âm và 3 chữ số lẻ; sau đó rà cảnh báo hệ thống (trung tâm cảnh báo, cảnh báo tồn tối thiểu / hạn dùng) và nhật ký kiểm toán trên dữ liệu thử.

**Vòng 44 (18/12/2026, 01:29–01:55, kiểm thử tự động trong phiên dev): kiểm lại vòng 43 (đơn giá lẻ, hợp đồng, tệp, quyết định), phụ lục hợp đồng và đơn mua theo hợp đồng khung.** V43 đạt khi gõ dấu phẩy; luồng phụ lục / đơn mua theo hợp đồng đúng số liệu. 1 mức cao (gõ dấu chấm ngăn nghìn “12.500” bị hiểu là 12,5 — sai 1000 lần), 3 trung bình, 6 thấp. Chi tiết ở mục “Kết quả vòng 44”.

**Phản hồi của dev sau vòng 44 (18/12/2026): đã sửa V44-01 đến V44-10, trừ V44-09.** V44-01: ô tiền nay gõ và dán dùng cùng một quy tắc (giống nhập Excel): có cả chấm và phẩy thì dấu đứng sau cùng là thập phân; chỉ có phẩy là thập phân; chỉ có chấm thì chấm trước nhóm 3 chữ số là ngăn nghìn (“12.500”, “1.234.567”), còn lại (“12.5”) là thập phân. Trong lúc gõ ô giữ nguyên chuỗi, rời ô thì định dạng lại. Dev đã thử gõ từng phím rồi rời ô: 12,5 → 12,5; 12.5 → 12,5; 1234,5 → 1.234,5; 12500 → 12.500; 12.500 → 12.500; 1.234 → 1.234; 1.234,5 → 1.234,5; 1.234.567 → 1.234.567. V44-02: màn xem chỉ đọc, bảng, báo cáo hợp đồng giữ phần lẻ tiền (tối đa 2 chữ số): 1.400,5 ₫. V44-03: “Tạo Yêu cầu vật tư” trên hợp đồng khung chỉ cho Trưởng phòng VT, thủ kho, khoa (máy chủ cũng kiểm quyền tạo yêu cầu vật tư). V44-04: phụ lục đã hiệu lực không còn nút Hủy (hiện “Không hủy được” kèm lý do); hợp đồng có phụ lục hiệu lực cũng không còn nút Hủy, lý do chỉ thẳng “lập phụ lục loại Thanh lý”. Thấp: phụ lục đổi giá cùng ngày hiệu lực đóng dòng giá cũ; báo cáo thực hiện hợp đồng ghi định nghĩa “đơn mua đã duyệt + lệnh giao đã duyệt” khớp cách tính; yêu cầu vật tư có mục “Đơn mua đã lập” kèm liên kết; gói thầu của kế hoạch đã hủy chỉ còn nút xem / in; vai chỉ xem không còn nút “Hoàn tác”. Đã xóa tệp mồ côi auto44\_fc.pdf. Chưa làm: V44-09 (tải tệp trùng nội dung hiện tên tệp cũ — hệ thống dùng lại tệp đã có; tệp mồ côi khi lưu lỗi vẫn riêng tư, chỉ người tải mở được). Trọng tâm vòng 45: gõ từng phím và dán các kiểu số vào ô tiền trên phiếu nhập / đơn mua / hóa đơn / báo giá / kết quả trúng thầu rồi lưu và in; màn xem các chứng từ có đơn giá lẻ; nút Hủy trên phụ lục / hợp đồng có phụ lục; sau đó rà báo giá NCC và so sánh báo giá, phụ lục gia hạn / thay hàng trên dữ liệu thử.

**Vòng 43 (18/12/2026, 01:00–01:21, kiểm thử tự động trong phiên dev): kiểm lại vòng 42, luồng đấu thầu từ kế hoạch lựa chọn nhà thầu đến hợp đồng khung rồi hủy ngược, vai Kiểm toán.** Các sửa V42 đạt; luồng đấu thầu chạy hết. 1 mức cao (ô đơn giá bỏ dấu thập phân: gõ 12,5 thành 125), 3 trung bình, 5 thấp. Chi tiết ở mục “Kết quả vòng 43”.

**Phản hồi của dev sau vòng 43 (18/12/2026): đã sửa V43-01 đến V43-09.** V43-01: ô tiền (đơn giá, giá trị…) nhận phần lẻ kiểu Việt Nam: dấu phẩy là thập phân (tối đa 2 chữ số), dấu chấm ngăn nghìn; gõ phím “.” khi chưa có phần lẻ được hiểu là dấu phẩy. Dev đã thử trên dòng phiếu nhập: “12,5” → 12,5; “12.5” → 12,5; “1234,5” → 1.234,5; “12500” → 12.500. V43-02: chứng từ nháp mà vai không có quyền sửa (vd hợp đồng khung với cán bộ đấu thầu) nay mở ở chế độ chỉ xem kèm dòng “Trưởng phòng VT / Quản lý hợp đồng hoàn thiện… rồi trình duyệt”. V43-03: màn xem chung hiện tệp đính kèm (ô đơn và ô nhiều tệp) thành liên kết mở được; màn hợp đồng khung liệt kê cả bản scan hợp đồng. V43-04: hộp “Nhập quyết định phê duyệt” có ô tải bản scan, lưu riêng tư và gắn vào kế hoạch. Thấp: tiền bằng chữ đọc phần lẻ (“Ba mươi bảy phẩy năm đồng”); kế toán xóa được nháp hóa đơn mua của mình; ngày hết hạn hợp đồng khung thống nhất trọn 12 tháng (ký 18/12/2026 → hết hạn 17/12/2027) cả trên form và máy chủ; bảng gói thầu trống hướng dẫn “lưu kế hoạch rồi bấm Thêm gói thầu”; gói thầu của kế hoạch đã hủy chỉ xem (SC-GT-2026-1807 vẫn không xóa được vì hợp đồng đã hủy còn liên kết — cơ chế chuẩn). Trọng tâm vòng 44: gõ đơn giá lẻ trên phiếu nhập, đơn mua, hóa đơn, báo giá, kết quả trúng thầu (lưu đúng, in đúng, bằng chữ đúng); cán bộ đấu thầu mở hợp đồng nháp; mở tệp trên màn xem kết quả / hợp đồng / kế hoạch bằng vai có và không có quyền; nhập quyết định kèm bản scan; sau đó rà phụ lục hợp đồng và yêu cầu vật tư từ hợp đồng khung trên dữ liệu thử.

**Vòng 42 (18/12/2026, 00:36–00:53, kiểm thử tự động trong phiên dev): tệp đính kèm theo quyền trên phiếu nhập / đơn mua / hóa đơn / đề nghị hủy, nhập Excel số kiểu Việt Nam, giao diện di động.** Các sửa V41 đạt (trừ ô Ảnh); di động sạch. 0 cao, 2 trung bình (ô Số HĐ NCC bắt buộc mà form không đánh dấu; PF-01 làm tròn đơn giá lẻ), 4 thấp. Chi tiết ở mục “Kết quả vòng 42”.

**Phản hồi của dev sau vòng 42 (18/12/2026): đã sửa V42-01 đến V42-06.** V42-01: ô “Số HĐ NCC” trên hóa đơn mua đánh dấu bắt buộc và được kiểm ngay trên form; lỗi thiếu trường từ máy chủ nay nêu đúng tên ô (vd “Chưa nhập ô bắt buộc: Số HĐ NCC”). V42-02: mẫu in hiện phần lẻ của tiền khi có (đơn giá 12,5 — thành tiền 37,5 — cộng 1.259.604,5), số nguyên vẫn in như cũ. V42-03: ô Ảnh của dòng đề nghị hủy, đề nghị mã vật tư, xác nhận nhận chuyển kho chỉ cho chọn tệp ảnh, máy chủ từ chối tệp không phải ảnh khi lưu. Thấp: nhãn “Thông tin hóa đơn”, “Ngày HĐ”, “Số HĐ NCC”, “Loại giao dịch”; di động không còn “(SL PO: 0)” trên phiếu nhập không có đơn mua; danh sách Chờ duyệt (máy tính và di động) hiện tên NCC kèm mã. Chưa làm: các bản ghi File trùng do lưu hỏng (tệp vẫn riêng tư, gắn đúng chứng từ). Ghi chú: tài khoản thử test.ward / test.storekeeper / test.pharmacy đang để phạm vi kho không giới hạn (cấu hình dữ liệu). Trọng tâm vòng 43: lưu hóa đơn thiếu Số HĐ NCC (ô tô đỏ / câu báo nêu tên ô); in PF-01 có đơn giá lẻ; chọn PDF vào ô Ảnh (không chọn được / bị chặn khi lưu); sau đó rà luồng đấu thầu (kế hoạch lựa chọn nhà thầu → gói thầu → kết quả → hợp đồng khung) trên dữ liệu thử bằng vai test.tender và test.manager.

**Vòng 41 (18/12/2026, 00:12–00:28, kiểm thử tự động trong phiên dev): tệp đính kèm riêng tư và phân quyền mở tệp, kiểm lại vòng 40, nhập Excel, in PF-01 / 02 / 03 / 09.** Ô đính kèm đơn đạt; các sửa V40 đạt. 2 mức cao (tệp ở ô nhiều tệp / ô ảnh dòng con không gắn vào chứng từ nên vai có quyền đọc vẫn bị chặn; nhập Excel đọc “12.500” thành 12,5), 1 trung bình, 6 thấp. Chi tiết ở mục “Kết quả vòng 41”.

**Phản hồi của dev sau vòng 41 (18/12/2026): đã sửa V41-01 đến V41-09.** V41-01: khi lưu (kể cả chứng từ đã ghi sổ có trường sửa sau ghi sổ), hệ thống gắn các tệp riêng tư ở ô “Tài liệu đính kèm (nhiều tệp)” và ở ô đính kèm / ảnh của dòng chi tiết vào chứng từ cha, nên người đọc được chứng từ mở được tệp (dev đã thử: tệp gắn phiếu nhập — test.accountant 200, test.ward 403). Patch đã gắn các tệp cũ ở ô nhiều tệp. Đã xóa 3 tệp mồ côi auto41\_pgh.pdf, auto41\_dr\_extra.pdf. V41-02: nhập Excel (lưới chứng từ và danh mục) đọc số gõ tay kiểu Việt Nam: “12.500”, “1.234.567” là hàng nghìn, “12,5” là thập phân, “1.234,5” / “1,234.5” theo dấu cuối; ô số thật trong Excel không đổi. V41-03: dòng TỔNG cột “Thực (chốt)” cộng theo số chốt (14). Thấp: phiếu kho có “Tải mẫu / Nhập từ Excel” (mã VT, ĐVT, SL, đơn giá nhập kho, lô); hộp nhập lưới ghi “Nhập dòng chi tiết từ Excel”, nút dùng biểu tượng tải lên; mẫu nhập danh mục bỏ mã đặc tả (— F22), “Disabled” thành “Ngừng sử dụng” (tệp mẫu cũ vẫn nhập được); xem trước hiện mã đặt tên (vd item\_code) và số trường có giá trị; PDF hỏng trả lỗi kiểm tra (417) thay 500; ô Ảnh chỉ cho chọn tệp ảnh; PF-09 chưa chọn hội đồng có 4 dòng chấm để điền tay. Trọng tâm vòng 42: tải tệp vào ô nhiều tệp của phiếu nhập / đơn mua / hóa đơn nháp và ảnh dòng đề nghị hủy, lưu, rồi mở bằng vai có / không có quyền đọc; nhập Excel có đơn giá “12.500” và “12,5” vào phiếu nhập và phiếu kho; xem trước nhập danh mục (không xác nhận); sau đó rà giao diện di động các vai Thủ kho / Khoa / Trưởng phòng VT (duyệt, tra cứu, nhận hàng, nhiệt độ).

**Vòng 40 (17–18/12/2026, 23:35–00:06, kiểm thử tự động trong phiên dev): kiểm lại vòng 39, chuyển kho hai bước nhận trên di động, kiểm kê đếm mù, vai Dược sĩ / An toàn hóa chất.** Các bản sửa V39 đạt; chuyển kho hai bước và đếm mù chạy hết luồng, số tồn đúng. 1 mức cao (tệp tải lên vẫn nằm công khai trên đĩa khi lưu lỗi, bỏ ngang hoặc trùng nội dung), 2 trung bình, 5 thấp. Chi tiết ở mục “Kết quả vòng 40”.

**Phản hồi của dev sau vòng 40 (18/12/2026): đã sửa V40-01 đến V40-08.** V40-01: ô đính kèm nay tải tệp thẳng vào thư mục riêng tư, không còn bước công khai, nên lưu lỗi, bỏ ngang hay trường bị bỏ qua cũng không để lại bản mở được khi chưa đăng nhập; khi lưu, hệ thống gắn tệp vào chứng từ để người đọc được chứng từ mở được tệp. Bản công khai còn sót trên đĩa sau khi chuyển riêng tư cũng bị xóa. Dev đã xóa các tệp thử auto40\_bb.pdf, auto40\_bb2.pdf (công khai) và hai bản auto40\_qd.pdf không gắn chứng từ. V40-02: phiếu kiểm kê hiện cột “Thực (chốt)” theo số chốt cuối (đếm lại / lần 3); tổng lệch giá trị tính theo số chốt, cùng đơn vị ₫. V40-03: “+ Tạo lô mới” mở hộp thoại tạo nhanh ngay trên phiếu, điền sẵn mã lô đã gõ và vật tư của dòng, không rời phiếu. Thấp: yêu cầu chuyển kho có ô “Cách chuyển” (để trống thì tự chọn) và “Kho đang chuyển”; màn xem hiện cách chuyển, kho đang chuyển, kết quả nhận; nhãn đầu trang theo bước (Đã duyệt / Đang chuyển / Đã nhận đủ / Nhận có chênh lệch). Bảng chọn tồn ghi “Chờ KCS”, “Khóa”; phiếu kiểm kê ghi “Phạm vi toàn bộ vật tư”; nhóm chức năng phiếu kho đổi tên “Xuất nhập chuyển kho”. Chứng từ đã ghi sổ bị chặn hủy theo thiết kế (kho nhận đã xác nhận, phiếu điều chỉnh của đợt kiểm kê…) không còn nút Hủy, thay bằng “Không hủy được” kèm lý do khi di chuột; với yêu cầu chuyển đã nhận, câu hướng dẫn chỉ cách lập yêu cầu chuyển ngược. Nút “Nhập” trên danh sách chỉ hiện khi vai có quyền nhập. Trang “Không có quyền truy cập” ghi tên chứng từ tiếng Việt. Còn để lại (dữ liệu thử, chặn hủy theo thiết kế): chuỗi chuyển kho SC-TR-2026-01771, đợt kiểm kê SC-DKK-2026-1786, lô TESTAUTO-V40-LOT1. Trọng tâm vòng 41: tải tệp vào các ô đính kèm (biên bản hủy, quyết định hội đồng, chứng từ nhận hàng, hóa đơn) rồi mở đường dẫn khi chưa đăng nhập (phải không mở được) và bằng vai khác có quyền đọc chứng từ (phải mở được); tạo nhanh lô trên phiếu kho; nút Hủy trên chứng từ bị chặn; sau đó rà nhập dữ liệu từ tệp Excel (danh mục vật tư, phiếu kho) và in các mẫu biểu chính (PF-01, PF-02, PF-03, PF-09) trên dữ liệu thử.

**Vòng 39 (17/12/2026, 22:54–23:29, kiểm thử tự động trong phiên dev): kiểm lại vòng 38, luồng mua tới nút hóa đơn, cấp phát cho khoa, hủy vật tư tới ghi sổ rồi hủy ngược.** Các bản sửa V38 đạt. 1 mức cao (thủ kho tự tạo được đơn mua nháp từ yêu cầu vật tư dù không có quyền), 4 trung bình, 5 thấp. Chi tiết ở mục “Kết quả vòng 39”.

**Phản hồi của dev sau vòng 39 (17/12/2026): đã sửa V39-01 đến V39-10, trừ phần ghi dưới.** V39-01: tạo đơn mua từ yêu cầu vật tư nay máy chủ kiểm quyền tạo Đơn mua (thủ kho, khoa… bị chặn kèm câu “chuyển đề nghị cho bộ phận mua sắm”); các nút “Tạo Đơn mua (PO)”, “Gộp nhiều đề nghị thành PO”, “Gợi ý PO” chỉ hiện với Mua sắm, Trưởng phòng VT, Kế toán. V39-02: không hủy được yêu cầu vật tư khi còn đơn mua (nháp hoặc đã phát hành) lập từ nó — báo số đơn cần xử lý trước. V39-03: tệp đính kèm của biên bản hủy, quyết định hội đồng, báo giá NCC, biên bản kiểm nhập, hóa đơn / đề nghị thanh toán / đối chiếu công nợ, kế hoạch và gói thầu, đợt kiểm kê, sự cố hóa chất / nhiệt độ được lưu riêng tư; patch đã chuyển 9 tệp cũ (gồm /files/auto39\_bb\_huy.pdf) sang riêng tư, đường dẫn công khai cũ không còn mở được. V39-04: đề nghị hủy lập từ /disposal tự suy lý do theo lô — chỉ “Hết hạn” khi lô đã quá hạn, KCS không đạt thì “Kém chất lượng”, còn lại “Khác”. V39-05: đề nghị hủy bị hủy chứng từ ghi “Hủy chứng từ”, đã ghi sổ tiêu hủy ghi “Đã tiêu hủy” (danh sách và đầu trang). Thấp: phiếu kho ghi “Xuất kho / Nhập kho / Chuyển kho” và “Yêu cầu cấp phát …”; phiếu đổi trạng thái lô không còn nút Hủy; câu chặn trình PO có dấu chấm, xuống dòng; hộp kết quả tạo PO hiện tên NCC; “Tạo phiếu nhập”, “Xếp hàng lên kệ” chỉ cho kho / Trưởng phòng VT; “Ghi nhận NCC xác nhận đủ”, “Đóng phần NCC không giao” chỉ cho Mua sắm / Trưởng phòng VT; “Điều chỉnh SL duyệt” chỉ cho người duyệt. Chưa làm: ô “Sang trạng thái” của phiếu đổi trạng thái lô vẫn liệt kê mọi trạng thái (máy chủ chặn khi Lưu); Giám đốc vẫn thấy Ghi sổ / Lưu trên đề nghị hủy đã duyệt (vai có quyền theo bảng quyền — cần BA xác nhận); khoa chưa có bước xác nhận nhận hàng khi cấp phát; phiếu cấp phát cho khoa không sinh bút toán (xuất nội bộ, theo thiết kế hiện tại — cần BA xác nhận). Lô thử TESTAUTO-V33-LOT1 còn 3 Cái ở kho Chờ hủy. Trọng tâm vòng 40: thủ kho / khoa không tạo được đơn mua; hủy yêu cầu vật tư khi còn PO (phải bị chặn); tải tệp vào biên bản hủy, quyết định hội đồng rồi mở đường dẫn khi chưa đăng nhập (phải không mở được); lập đề nghị hủy cho lô còn hạn / hết hạn; sau đó rà luồng chuyển kho hai bước (yêu cầu → xuất → nhận trên di động) và kiểm kê đếm mù trên dữ liệu thử.

**Vòng 38 (17/12/2026, 22:15–22:50, kiểm thử tự động trong phiên dev): hủy chuỗi trả NCC vòng 37, đối chiếu công nợ có giấy báo nợ, luồng mua đầy đủ yêu cầu vật tư → đơn mua → nhập → kiểm nhập → hóa đơn → đề nghị thanh toán → phiếu chi.** Các bản sửa V37 đạt; luồng mua chạy hết và hủy ngược sạch. 1 mức cao (xóa đơn mua nháp tạo từ yêu cầu vật tư làm đề nghị kẹt “Đã đặt mua”), 3 trung bình, 4 thấp. Chi tiết ở mục “Kết quả vòng 38”.

**Phản hồi của dev sau vòng 38 (17/12/2026): đã sửa V38-01 đến V38-08, trừ một điểm ghi dưới.** V38-01: xóa hoặc hủy đơn mua (kể cả nháp tạo từ nút “Tạo Đơn mua (PO)”) thì yêu cầu vật tư tự về “Đã duyệt” khi không còn dòng nào được đặt, nên lại hiện nút tạo / gộp PO và hiện ở màn gộp. V38-02: “Tạo Hoá đơn mua (PI)” và “Xếp hàng lên kệ” hiện khi biên bản kiểm nhập đã ký (Đạt / Đạt một phần), không chỉ “Accepted”. V38-03: dòng đơn mua thiếu nguồn bị chặn ngay khi bấm Trình duyệt, câu báo hướng dẫn chọn hợp đồng / báo giá hoặc đổi sang Khẩn cấp kèm lý do. V38-04: nút “Tạo Đơn mua (PO)” mở hộp báo trước rằng hệ thống tự chọn hợp đồng khung giá tốt nhất và chỉ cách tự chọn NCC (“Gộp nhiều đề nghị thành PO”); thủ mua / Trưởng phòng VT xóa được nháp đơn mua do mình lập. Thấp: nút “Phát hành đơn” chỉ hiện với vai có quyền ghi sổ đơn mua; mô tả tab Tiếp nhận trên di động sửa lại; bậc Giám đốc bật vì đơn khẩn cấp / ngoài hợp đồng ghi “bắt buộc theo loại đơn, không theo số tiền”; thống nhất tên “Phiếu chi”; hóa đơn “Lấy từ Phiếu nhập” điền kho, lô, tham chiếu dòng phiếu nhập / đơn mua; giấy báo nợ trong bảng tuổi nợ nằm ở “Chưa đến hạn”. Chưa làm: thẻ “Đơn mua đang chờ” trên Dashboard giữ nghĩa “đã phát hành, chờ giao” (đơn chờ duyệt nằm ở “Chờ tôi duyệt”) — cần BA quyết có tách thẻ hay không. Trọng tâm vòng 39: tạo PO từ đề nghị rồi xóa nháp và tạo lại; nút hóa đơn sau kiểm nhập; PO thiếu nguồn bị chặn khi trình; sau đó rà luồng cấp phát cho khoa (yêu cầu cấp phát → duyệt → xuất kho → khoa nhận) và luồng hủy vật tư hết hạn tới ghi sổ trên dữ liệu thử.

**Vòng 37 (17/12/2026, 21:45–22:10, kiểm thử tự động trong phiên dev): đợt kiểm kê có chênh lệch tới cuối, trả NCC + giấy báo nợ, chặn hủy phiếu nhập, BHYT, di động.** V36-01, 02/03, 06, 07, 08, 09 đạt; V36-05 một phần. 2 mức cao (báo cáo Công nợ NCC cộng giấy báo nợ thành tiền phải trả; phiếu trả và giấy báo nợ đã ghi sổ chặn hủy lẫn nhau), 2 trung bình, 5 thấp. Chi tiết ở mục “Kết quả vòng 37”.

**Phản hồi của dev sau vòng 37 (17/12/2026): đã sửa V37-01 đến V37-09, trừ hai điểm ghi dưới.** V37-01: báo cáo Công nợ NCC (Aging) tính giấy báo nợ là khoản âm, làm giảm tổng công nợ; biên bản đối chiếu công nợ NCC cũng xếp giấy báo nợ vào cột “Trả hàng” thay vì trừ vào “Mua trong kỳ”; số còn lại của giấy báo nợ luôn giữ âm khi tính lại thanh toán. V37-02: hủy được giấy báo nợ / hoàn tiền trước (phiếu trả không còn chặn), sau đó hủy phiếu trả rồi phiếu nhập — thứ tự đúng như câu báo hướng dẫn. Chuỗi thử SC-PI-2026-01674 → SC-PR-2026-01672 → SC-PR-2026-01664 nay hủy được trên giao diện. V37-03: phiếu điều chỉnh tồn do đợt kiểm kê đã hoàn tất sinh ra không hủy riêng được (hộp Hủy báo ngay), nút Hủy của đợt hoàn tất bị ẩn. Dev đã khôi phục điều chỉnh của đợt thử SC-DKK-2026-1658 bằng SC-SR-2026-01660-1 (bản sửa đổi của phiếu bị hủy); tồn lô TESTAUTO-V33-LOT1 về 3, đúng biên bản. V37-04: tab Tiếp nhận trên di động không còn hiện phiếu trả NCC; xác nhận nhận hàng có hộp hỏi lại. Thấp: phiếu đếm thuộc đợt hướng dẫn “phiếu điều chỉnh do đợt tự lập sau khi ký và duyệt”; lỗi quyền Frappe và “Value cannot be negative” hiện tiếng Việt; % lệch giữ dấu (thiếu là âm) ở mọi bảng; ô “Dòng phải đếm lại” chỉ tô vàng khi còn dòng chưa đếm lại; giờ ký biên bản dạng dd/mm/yyyy hh:mm; bảng Tồn sổ của đợt không hiện mã dòng nội bộ; câu chặn hủy phiếu nhập dùng số “4”, “2”. Chưa làm: “Ký biên bản” của đợt vẫn hiện email (cần tra họ tên ở màn xem chung); giấy báo nợ còn nháp mở ở dạng form nên tiêu đề chưa đổi. Trọng tâm vòng 38: hủy chuỗi trả NCC đã ghi sổ theo đúng thứ tự (giấy báo nợ → phiếu trả → phiếu nhập) và kiểm công nợ, sổ cái; biên bản đối chiếu công nợ NCC có giấy báo nợ; thử hủy phiếu điều chỉnh của đợt kiểm kê (phải bị chặn); di động Tiếp nhận; sau đó rà luồng mua hàng từ đề xuất mua → đơn mua → nhận hàng → hóa đơn → đề nghị thanh toán → phiếu chi trên dữ liệu thử.

**Vòng 36 (17/12/2026, 21:04–21:34, kiểm thử tự động trong phiên dev): phiếu trả NCC tới cuối, duyệt thay phiếu đổi trạng thái lô, kiểm kê có điều chỉnh, quyết toán BHYT.** V35-01 và V35-07 đạt. 3 mức cao (hủy phiếu nhập khi lô đã chuyển đi làm tồn âm; đợt kiểm kê có chênh lệch không ký được biên bản vì không có chỗ ghi nguyên nhân; phiếu điều chỉnh tồn ghi sổ được trước khi hội đồng ký), 6 trung bình, 6 thấp. Chi tiết ở mục “Kết quả vòng 36”.

**Phản hồi của dev sau vòng 36 (17/12/2026): đã sửa 3 mục cao và V36-04..12; V36-13 một phần, V36-14 sửa chữ, V36-15 chưa làm.** V36-01: hủy phiếu nhập giờ kiểm tồn của từng lô tại kho nhập — hàng đã chuyển / xuất / trả thì báo rõ lô, kho, số còn và yêu cầu hủy chứng từ phát sinh sau trước; phiếu nhập còn phiếu trả NCC đang hiệu lực cũng không hủy được. Dev đã dọn tồn âm lô VTTH-SYR-5ML-202812-002 bằng SC-SE-2026-01651 (trả 3 về kho nhập) và SC-SE-2026-01654 (bù 1), cả hai ghi rõ lý do; hai kho nay đều 0. V36-02: hộp “Hội đồng ký biên bản” có ô chọn nguyên nhân chênh lệch, ghi cho các dòng chênh chưa có nguyên nhân. V36-03: phiếu đếm thuộc đợt kiểm kê không còn nút / không lập riêng phiếu điều chỉnh tồn — điều chỉnh do đợt tự lập sau khi ký và duyệt; nếu phiếu đếm đã có điều chỉnh cũ thì đợt không điều chỉnh lần hai. V36-04: hủy phiếu điều chỉnh tồn không còn bị phiếu đếm chặn (phiếu đếm về “Đã đếm”, hủy tiếp được); nút “Xóa nháp” của đợt chỉ hiện khi còn “Lập kế hoạch”. V36-05: giấy báo nợ trả hàng nay ghi rõ “Giấy báo nợ NCC — giảm công nợ”, số còn lại âm, danh sách hiện tổng âm; khi ghi sổ hạch toán Nợ 331 / Có 152, Có 1331 (trước đây sẽ hạch toán như hóa đơn mua, làm TĂNG công nợ); chứng từ hệ thống sinh dưới tên người không có quyền sửa thì kế toán trình duyệt thay được; hủy phiếu trả xóa luôn giấy báo nợ còn nháp, giấy báo nợ đã ghi sổ thì phải hủy trước. Đã xóa giấy báo nợ nháp SC-PI-2026-01636 của phiếu trả đã hủy. V36-06: ô lô khi cấp phát người bệnh chỉ gợi ý lô còn tồn tại kho của dòng, đạt KCS, không khóa; đổi kho thì lô cũ bị xóa nếu kho mới không có lô phù hợp. V36-07: cán bộ BHYT có mục “Quyết toán BHYT” (chỉ tab BHYT); máy chủ nay kiểm vai cho mọi báo cáo tài chính (trước đây ai đăng nhập cũng gọi được API) và kiểm quyền đọc khi xem chi tiết chứng từ. V36-08: phiếu nhập gốc liệt kê các phiếu trả đã lập. V36-09: đếm lần 2 ở bảng chi tiết cũng chặn người đếm lần 1. Thấp: phiếu trả dùng chữ “Phiếu trả NCC”, “Ghi xuất trả NCC”, “Vật tư trả NCC”, ẩn ô Nhận vượt; Việt hóa trạng thái phiếu trả, “Lập giấy báo nợ NCC”, “Ghi nhận NCC hoàn tiền”, “Trưởng phòng VT từ chối”, “Đạt / Không đạt tất cả”, “Phiếu kiểm kê”, “Vật tư điều chỉnh”, gợi ý ngưỡng, CSV BHYT; số trong câu báo dạng “8”, “6”; “Sai lệch kiểm đếm” thống nhất; “Mở đợt” hỏi xác nhận; tiêu đề trang báo cáo không còn hứa “bấm một dòng”. Chưa làm: dấu % lệch (form dương / bảng nhập nhanh âm) và số “Đã đếm” trong bảng phiếu đếm của đợt (V36-12, 13); ô “Kho đang chứa” của phiếu đổi trạng thái lô (V36-15). Trọng tâm vòng 37: đi lại đợt kiểm kê có chênh lệch tới ký → duyệt → phiếu điều chỉnh tự sinh; trả NCC → ghi sổ giấy báo nợ bằng kế toán, kiểm công nợ NCC giảm; thử hủy phiếu nhập sau khi đã chuyển kho (phải bị chặn); Quyết toán BHYT bằng test.bhyt; cấp phát người bệnh chọn lô.

**Vòng 35 (17/12/2026, 20:28–20:54, kiểm thử tự động trong phiên dev): kiểm lại vòng 34, trả hàng NCC, hóa đơn / đề nghị thanh toán, cấp phát người bệnh, vai Kế toán và Mua sắm.** V34-01..06, 08 đạt; V34-07 chưa đạt, V34-09 một phần. 2 mức cao (phiếu trả NCC không chọn được phiếu nhập gốc / lô; báo cáo tồn kho giá trị có dòng SL 0 còn giá trị), 6 trung bình, 9 thấp. Chi tiết ở mục “Kết quả vòng 35”.

**Phản hồi của dev sau vòng 35 (17/12/2026): đã sửa V35-01 đến V35-17, trừ các mục ghi dưới.** V35-01: phiếu nhập đã ghi sổ có nút “Lập phiếu trả NCC” — tạo phiếu trả nháp gồm các lô của phiếu đó còn tồn, tự điền kho đang tồn, lô nội bộ, đơn giá gốc; phiếu trả không qua KCS; máy chủ kiểm đúng NCC, đúng lô của phiếu gốc, SL trả không vượt SL đã nhập trừ phần đã trả; bảng có cột “Lô”, nhãn “SL trả”. V35-02: từ nay xuất hết tồn thì giá trị về 0; báo cáo “Tồn kho — giá trị” bỏ các dòng SL 0 và nêu riêng “Chênh lệch giá trị ở dòng đã hết hàng” (dữ liệu cũ) để kế toán lập điều chỉnh — tồn + chênh lệch vẫn khớp sổ kho. V35-03: cột hành động trong bảng theo dõi thu hồi chỉ hiện với người có quyền sửa. V35-04: ô Hội đồng hủy chỉ hiện hội đồng loại Hủy đang hiệu lực, kèm tên. V35-05: ủy nhiệm chi chỉ Kế toán (cả máy chủ); “Lập biên bản kiểm nhập”, “Bổ sung chứng từ” chỉ kho / QC / hội đồng / Trưởng phòng VT. V35-06: người lập xóa được nháp phiếu nhập / phiếu trả và cấp phát người bệnh của mình. V35-07: khi không còn ai khác giữ vai trò của bậc (ngoài người lập / người trình), Trưởng phòng VT duyệt thay, khối duyệt ghi rõ và thông báo được gửi cho Trưởng phòng VT. V35-08: cấp phát người bệnh hiện Mã lượt khám, có Ghi chú, không thẻ BHYT thì tỷ lệ 0%. Thấp: dấu \* cột Đơn giá khi Nhập kho; bảng con khóa thì ô cũng khóa (đề nghị hủy đã duyệt); câu báo “đã được duyệt — nội dung đã khóa”; người lập không còn thấy “Trả về người lập”; nhãn Phiếu kho / Có hóa chất; CSV Hạn dùng / Không rõ lô; vị trí thu hồi tiếng Việt; ô chưa đếm lần 2 / 3 và % lệch để trống; “còn N ngày”; phiếu trả ẩn “Cần KCS”; form tạo mới khi không có quyền lập chỉ đọc; “Đề nghị trả” tự điền bằng “Còn nợ”. Chưa làm / giữ thiết kế: nút Hủy cấp phát người bệnh chỉ Trưởng phòng VT (người lập không tự hủy chứng từ đã ghi sổ); chênh lệch giá trị cũ cần bút toán điều chỉnh do kế toán quyết định. Trọng tâm vòng 36: đi trọn phiếu trả NCC từ phiếu nhập thử tới ghi sổ (tồn, sổ kho, giấy báo nợ), phiếu đổi trạng thái lô do Trưởng phòng VT duyệt thay, kiểm lại V35-03..17; sau đó kiểm kê có điều chỉnh tồn tới cuối và báo cáo BHYT.

**Vòng 34 (17/12/2026, 19:44–20:16, kiểm thử tự động trong phiên dev): kiểm lại vòng 33, đề nghị hủy tới cuối, đếm mù, báo cáo kho và tài chính, di động.** 7/9 mục V33 đạt hoặc đạt phần chính; còn V33-07 (chữ tiếng Anh trên thu hồi) và trạng thái phiếu bù (V33-08). 3 mức cao (đề nghị hủy đã duyệt không ghi sổ được; thủ kho tự đổi KCS của lô; phiếu Nhập kho giá 0 ₫ rồi giá trị tăng khi chuyển), 8 trung bình, 7 thấp. Chi tiết ở mục “Kết quả vòng 34”.

**Phản hồi của dev sau vòng 34 (17/12/2026): đã sửa V34-01 đến V34-18, trừ các mục ghi dưới đây.** Mức cao: V34-01 — đề nghị hủy đã duyệt nay mở riêng các trường thực hiện (Hội đồng hủy, Ngày hủy, Địa điểm, Số chứng từ CTNH, Biên bản hủy đã ký, Giấy phép, Đơn vị xử lý) để thủ kho / Trưởng phòng VT nhập và Lưu mà không mất lượt duyệt; các trường khác vẫn khóa; nút Ghi sổ hiện cho người có quyền. V34-02 — “Trạng thái KCS” trên form Lô chỉ đọc, máy chủ chặn sửa tay; chỉ đổi qua biên bản kiểm nhập hoặc phiếu đổi trạng thái lô. V34-03 — phiếu Nhập kho bắt buộc đơn giá > 0; chuyển / xuất kho luôn lấy giá bình quân phần đang tồn của kho nguồn (kể cả lớp giá 0), không nhận giá gõ tay. Trung bình: V34-04 Excel thẻ kho cần chọn vật tư (nút mờ, máy chủ báo rõ); V34-05 danh sách Chờ nhận bỏ phiếu đã xác nhận, phiếu kho phát sinh sau không đưa yêu cầu về Chờ nhận, đã sửa SC-TR-2026-01166; V34-06 di động: vai Khoa không thấy tab Hàng NCC, Bảng tin chỉ hiện cảnh báo gửi cho mình; V34-07 vai chỉ xem (Kiểm toán) không thấy và không chạy được nút hành động, nút của Thông báo thu hồi cần quyền sửa; V34-08 bảng chi tiết phiếu kiểm kê để trống ô chưa đếm, che SL HT khi đếm mù, nhập ở bảng này cũng tính đã đếm; V34-09 CSV báo cáo tài chính tiêu đề và giá trị tiếng Việt; V34-11 SC-BUTU-2026-01564 nay “Nhận có chênh lệch”. Thấp: Việt hóa thu hồi, loại chuyển kho, tuổi nợ, nhóm BHYT; R-03 / R-04 có Excel, R-04 có thông báo khi trống, Excel R-02 có dòng Cộng; /my-approvals chuyển về /approvals; không còn “-0”; thông báo chốt đếm rõ ràng, “Thủ kho đếm” ghi người đếm đầu tiên, nhãn đợt kiểm kê theo giai đoạn; thủ kho xóa được nháp phiếu kho của mình; Giám đốc xem được phiếu kho / yêu cầu chuyển. Chưa làm / cần BA: V34-10 test.ward thấy phiếu khoa khác do phạm vi tài khoản này đang là “mọi khoa” (BA đã xác nhận trước), tab Nhiệt độ cũng theo phạm vi đó; V34-16 dòng SL 0 còn giá trị ở Kho Khoa Dược là dữ liệu mẫu ghi lùi ngày; nút Hủy phiếu kho cho thủ kho và quyền Tạo đề nghị hủy của Giám đốc giữ theo thiết kế; người duyệt yêu cầu chuyển sinh từ phiếu bù hiện là người ghi sổ phiếu bù (tự duyệt trong cơ số). Trọng tâm vòng 35: kiểm lại V34-01..09 (đi trọn đề nghị hủy tới Ghi sổ trên lô tự tạo, nhập kho có giá rồi chuyển đi xem giá), sau đó nhận / trả hàng NCC (phiếu trả NCC), hóa đơn và thanh toán, cấp phát cho người bệnh.

**Vòng 33 (17/12/2026, 19:09–19:37, kiểm thử tự động trong phiên dev): kiểm lại vòng 32, đi tủ trực, nhận chuyển kho có chênh lệch, thu hồi lô, mẫu in.** Các mục V32 kiểm lại được đều đạt. Không có lỗi mức cao; 4 mức trung bình (phiếu bù nháp cũ không tính lại, yêu cầu chuyển từ phiếu bù hiện trạng thái duyệt mâu thuẫn, phiếu kiểm kê hai nơi báo lệch khác nhau, phiếu nhập in tính cả hàng không đạt) và 5 mức thấp. Chi tiết ở mục “Kết quả vòng 33”.

**Phản hồi của dev sau vòng 33 (17/12/2026, 21:10): đã sửa V33-01 đến V33-09.** V33-01: bấm “Bù tủ” mà đã có nháp thì nháp được tính lại theo tồn tủ hiện tại và ghi chú ngày tính lại; máy chủ vốn đã chặn ghi sổ khi SL bù vượt (tối đa − tồn). V33-02: bù trong cơ số đã duyệt giữ thiết kế tự duyệt; yêu cầu chuyển sinh từ phiếu bù nay ghi “Đã duyệt”, không còn “Cần Trưởng phòng VT duyệt: Có”, lịch sử duyệt nêu lý do (đã sửa cả phiếu cũ). V33-03: bảng nhập đếm và khung tổng quan báo cùng số lệch; ô chưa đếm để trống; “In phiếu ẩn SL hệ thống” chỉ áp cho bản in, đếm mù trên màn hình dùng Đợt kiểm kê. V33-04: bản in phiếu nhập kho ghi SL thực nhập theo SL đạt kiểm nhập, thêm cột Không đạt, tổng tiền chỉ hàng đạt, in cả lô nội bộ và lô NCC (cần BA xác nhận mẫu C30-HD). V33-05: “Xử lý phần thiếu” chỉ hiện với Trưởng phòng VT. V33-06: chứng từ bị chặn hủy theo thiết kế báo ngay khi bấm Hủy. V33-07: Việt hóa thông báo thu hồi, các nút và câu báo tiếng Anh. V33-08: phiếu bù nhận thiếu / hỏng ghi “Nhận có chênh lệch”; bản in phiếu chuyển ghi hỏng, thiếu. V33-09: người lập xóa được nháp Yêu cầu cấp phát, Phiếu kiểm kê của chính mình. Chưa làm: “Net 30” trên mẫu in đơn đặt hàng là dữ liệu điều khoản của NCC mẫu. Trọng tâm vòng 34: kiểm lại V33-01..09, rồi duyệt đề nghị hủy tới cuối trên lô tự tạo, đợt kiểm kê có đếm mù (trên kho thử), báo cáo kho và báo cáo tài chính, màn hình di động.

**Phản hồi của dev sau vòng 29 (17/12/2026, 18:10): đã sửa V29-01, V29-02, V29-03, mời kiểm vòng 30.** Hủy phiếu chi trả hóa đơn về Chờ thanh toán (hóa đơn SC-PI-2026-00787 đã về đúng); biên bản ký xong cập nhật kiểm tra QC và ẩn nút Lập biên bản; form hóa đơn tính tiền ngay; Thao tác thay có nút Đổi tài khoản. Trọng tâm vòng 30: kiểm lại V29-01..03, V27-04 (hóa đơn lệch trong ngưỡng, ô Giải trình chênh lệch), V24-02 (Điều chỉnh SL duyệt), rồi Kết quả trúng thầu, hóa đơn điện tử XML, đối chiếu công nợ NCC, xuất bút toán. V26-01 và V28-01 nay chặn cả ở máy chủ: thử bằng Thao tác thay với người duyệt. Từ giờ dev đọc tài liệu khoảng 20 phút một lần; mỗi vòng mới sẽ được sửa và trả lời tại đây.

## Phạm vi và điều kiện thử

Mọi bước tái hiện bên dưới dùng cùng điều kiện này, trừ khi ghi khác.

| Hạng mục | Giá trị |
| --- | --- |
| Địa chỉ | `https://blockishly-unvowed-anglea.ngrok-free.dev/supplycore` |
| Phiên bản | v0.2.0 (ghi ở góc dưới trái) |
| Tài khoản | Administrator |
| Trình duyệt | Chrome trên Windows, vùng hiển thị rộng khoảng 1.120 px, cao khoảng 1.090 px |
| Tài liệu đối chiếu | SupplyCore – Đặc tả nghiệp vụ chi tiết cho Dev (F01–F38), bản 14/12/2026 |
| Cấu hình lúc thử | Chặn nhập kho khi thiếu chứng từ bắt buộc: Tắt. Bắt buộc hồ sơ NCC khi đặt hàng: Tắt. Ngưỡng duyệt PO: 50.000.000 đ. Trần mua thêm: 30% |

Luồng đã đi: tạo Đơn mua hàng từ Hợp đồng khung → Trình duyệt → Duyệt → Tạo Phiếu nhập → Gửi duyệt → Lập biên bản kiểm nhập. Ngoài ra đã xem Tổng quan, Tồn kho, Cấu hình hệ thống, Chờ tôi duyệt, form Yêu cầu cấp phát, Trung tâm cảnh báo và ô tìm kiếm chung.

Chứng từ sinh ra trong lần thử, dev có thể mở để xem lịch sử:

| Chứng từ | Trạng thái hiện tại | Ghi chú |
| --- | --- | --- |
| SC-PO-2026-01361 | Đã hủy | Lập từ hợp đồng SC-FC-2026-00804, 2 dòng, 4.750.000 đ; lịch sử duyệt còn nguyên |
| SC-PR-2026-01363 | Đã hủy | Phiếu nhập cho đơn trên, kho đích Kho Khoa Dược |
| 7 cảnh báo | Đang mở | 3 thẻ thiếu chứng từ SC-PR-2026-01363, 3 thẻ vượt ngưỡng hóa chất VTPT-COND-70, 1 thẻ gửi email đơn thất bại |

Hợp đồng SC-FC-2026-00804 đã về lại 40,4% còn lại sau khi hủy đơn. Tồn kho sau khi hủy phiếu nhập chưa được kiểm tra lại.

## Lỗi lệch BA

Có 8 lỗi đã xác nhận trên app và 4 điểm cần dev xác minh trong mã nguồn. Mỗi lỗi ghi mục BA liên quan, bước tái hiện, kết quả mong đợi theo BA và kết quả thực tế.

| Mã | Lỗi | Mục BA | Mức độ |
| --- | --- | --- | --- |
| B-01 | Người lập tự duyệt được chứng từ của mình | F02-BR01, F02-AC02, F03-BR02 | Cao |
| B-02 | Form cấp phát lưu và hiện họ tên người bệnh | F31-BR01, F31-AC03 | Cao |
| B-03 | Không lập được biên bản kiểm nhập vì chưa có hội đồng, không có lối đi tiếp | F05, F21 | Cao |
| B-04 | Hàng nhập nằm ở kho đích, không vào kho Chờ kiểm nhập | F23 luồng chính bước 2 | Trung bình |
| B-05 | Mỗi cảnh báo hiện 3 thẻ trùng nhau | Phụ lục C | Trung bình |
| B-06 | Số liệu Tổng quan mâu thuẫn với cảnh báo đang mở | F10, Phụ lục C (auto\_resolve) | Trung bình |
| B-07 | Giờ ghi trên chứng từ chậm khoảng 1,5 giờ | Mục 0.3 điểm 9 | Trung bình |
| B-08 | Nhãn ghi “chặn nhập kho” khi công tắc chặn đang Tắt | F20, F11-E4 | Thấp |

### B-01. Người lập tự duyệt được chứng từ của mình

**Bước tái hiện**

1. Đăng nhập Administrator. Vào Dự trù & gọi hàng → Đơn mua hàng → Tạo mới.
2. Bấm “Lấy từ Hợp đồng khung / Yêu cầu vật tư”, chọn một hợp đồng còn số lượng.
3. Nhập Ngày giao DK, chọn Kho cho từng dòng, bấm Lưu.
4. Bấm Trình duyệt, rồi bấm Duyệt, xác nhận trong hộp “Duyệt chứng từ”.

**Mong đợi:** hệ thống từ chối với thông báo “Người lập không được tự duyệt” (F02-AC02).

**Thực tế:** duyệt thành công. Lịch sử duyệt của SC-PO-2026-01361 ghi “Trình duyệt · bậc 1 — Administrator” và “Duyệt · bậc 1 — Administrator” cách nhau 1 phút. Trang Chờ tôi duyệt cũng liệt kê SC-DNTT-2026-01202 và SC-VEN-2026-01216 do chính Administrator lập.

**Ghi chú:** cần thử lại bằng tài khoản thường có vai trò QL để loại trừ khả năng Administrator được miễn. BA không cho ngoại lệ mặc định nào.

**Cập nhật vòng 2 (10:12):** trên Đơn mua hàng lỗi đã hết. Sau khi trình duyệt SC-PO-2026-01376, khối Phê duyệt ghi “Người lập không được tự duyệt chứng từ của mình” và không còn nút Duyệt. Yêu cầu chuyển kho vẫn tự duyệt được, xem R-02.

### B-02. Form cấp phát lưu và hiện họ tên người bệnh

**Bước tái hiện**

1. Mở `/supplycore/doc/SC Dispensing Request/new`.
2. Bấm vào ô “Bệnh nhân (Patient-Specific)”.

**Mong đợi:** SupplyCore không có trường nào lưu họ tên người bệnh; chỉ lưu mã lượt khám (F31-BR01).

**Thực tế:** danh sách hiện họ tên đầy đủ kèm mã BN010, BN009, BN008, BN007 và có lựa chọn “+ Tạo mới Patient”.

**Ghi chú:** F31 thuộc Đợt 3, có thể chưa làm. Nếu vậy cần ẩn ô này trước khi đưa cho bệnh viện dùng thử.

### B-03. Không lập được biên bản kiểm nhập, không có lối đi tiếp

**Bước tái hiện**

1. Vào Nhận hàng & chứng từ → “Chờ kiểm nhập: lập biên bản hội đồng”.
2. Tích một phiếu nhận có kho là Kho Khoa Dược, bấm “Lập biên bản (1)”.

**Mong đợi:** hội đồng kiểm nhập hiệu lực tự gợi ý (F05-AC01), hoặc khi tắt chế độ hội đồng thì một người ký được (F21-E6).

**Thực tế:** báo “Chưa có hội đồng kiểm nhập hiệu lực cho kho Kho Khoa Dược” rồi dừng. Danh mục Hội đồng đang có 0 bản ghi, nên 13 phiếu nhận đang nằm ở Chờ kiểm nhập không phiếu nào xử lý được.

**Đề xuất:** seed sẵn một hội đồng kiểm nhập cho dữ liệu demo; thông báo lỗi kèm nút “Tạo hội đồng” dẫn tới form SC Council.

### B-04. Hàng nhập nằm ở kho đích, không vào kho Chờ kiểm nhập

**Bước tái hiện**

1. Từ một đơn mua đã duyệt có kho dòng hàng là Kho Khoa Dược, bấm “Tạo Phiếu nhập (PR)”.
2. Nhập số lô, hạn dùng, Lưu, bấm Gửi duyệt.
3. Mở Kho → Tồn kho, lọc vật tư vừa nhập.

**Mong đợi:** phiếu nhận ghi nhập vào kho Chờ kiểm nhập; biên bản đạt mới chuyển sang kho chính (F23 luồng chính bước 2 và 3).

**Thực tế:** lô VTPT-COND-70-202812-001 có trạng thái Chờ kiểm nhập và không tính vào tồn khả dụng (đúng F23-AC01), nhưng dòng tồn nằm ở Kho Khoa Dược. Kho Khoa Dược không có kho con Chờ kiểm nhập.

**Ghi chú:** cần dev xác nhận đây là chủ ý (trạng thái theo bảng lô-kho) hay thiếu bước chuyển kho tạm cho kho loại khoa.

### B-05. Mỗi cảnh báo hiện 3 thẻ trùng nhau

**Bước tái hiện**

1. Mở Cảnh báo (`/supplycore/alerts`), bộ lọc Đang mở.

**Mong đợi:** không tạo cảnh báo trùng cho cùng đối tượng khi cảnh báo cũ còn mở (Phụ lục C).

**Thực tế:** “Thiếu chứng từ nhận hàng SC-PR-2026-01363” hiện 3 thẻ giống hệt, mỗi thẻ một người nhận. “Vượt ngưỡng tồn trữ hóa chất VTPT-COND-70”, “Sự cố hóa chất” và “Tủ lạnh vắc xin 01” cũng vậy. 19 cảnh báo đang mở thực chất là khoảng 10 sự việc.

**Đề xuất:** một cảnh báo cho một đối tượng, danh sách người nhận nằm trong thẻ.

### B-06. Số liệu Tổng quan mâu thuẫn với cảnh báo đang mở

**Bước tái hiện**

1. Mở Tổng quan, xem ô “Vật tư dưới tồn an toàn”.
2. Mở Cảnh báo, tìm các thẻ “dưới safety stock”.
3. Mở Kho → Tồn kho, lọc DTRC-NACL09.

**Mong đợi:** ba nơi cho cùng một kết luận; cảnh báo tự đóng khi điều kiện hết (cơ chế auto\_resolve).

**Thực tế:** Tổng quan ghi 0 vật tư. Cảnh báo có 3 thẻ đang mở cho VTTH-COTTON, DTRC-NACL09, DTRC-GLU5. Thẻ DTRC-NACL09 ghi “tồn 0.0 < safety 60.0” trong khi Tồn kho có 96 + 90 + 2.

### B-07. Giờ ghi trên chứng từ chậm khoảng 1,5 giờ

**Bước tái hiện**

1. Lưu một chứng từ bất kỳ, đọc dòng “Cập nhật” dưới tiêu đề và giờ trong Lịch sử duyệt.
2. So với đồng hồ máy tính.

**Mong đợi:** giờ theo múi Asia/Ho\_Chi\_Minh (mục 0.3 điểm 9).

**Thực tế:** chứng từ lưu lúc khoảng 09:58 ngày 16/12/2026 được ghi 08:25. Tổng quan cùng lúc hiện “cập nhật 09:51” theo giờ máy người dùng. Độ lệch không tròn giờ nên nhiều khả năng do đồng hồ máy chủ, không phải múi giờ.

**Ảnh hưởng:** hạn SLA duyệt 24 giờ, khóa kỳ và tác vụ 06:00 đều tính theo giờ này.

**Cập nhật vòng 2:** chứng từ lưu lúc 10:12 được ghi đúng 10:12. Lệch giờ chỉ gặp ở vòng 1, nên cần kiểm tra đồng hồ máy chủ có bị trôi rồi tự đồng bộ lại không (hay gặp khi chạy trong máy ảo hoặc WSL).

### B-08. Nhãn ghi “chặn nhập kho” khi công tắc chặn đang Tắt

**Bước tái hiện**

1. Cấu hình hệ thống → Mua sắm: để “Chặn nhập kho khi thiếu chứng từ bắt buộc (F20)” ở Tắt.
2. Tạo phiếu nhập cho vật tư hóa chất, không tích chứng từ nào, Lưu, Gửi duyệt.

**Mong đợi:** khi Tắt thì chỉ cảnh báo, không chặn (cùng nguyên tắc F11-E4), và chữ trên màn hình nói đúng điều đó.

**Thực tế:** phiếu gửi thành công (đúng cấu hình), nhưng nhãn đỏ vẫn ghi “Thiếu 3 chứng từ chặn nhập kho” cả trước và sau khi gửi.

**Đề xuất:** khi công tắc Tắt, đổi nhãn thành “Thiếu 3 chứng từ bắt buộc (chưa chặn)”.

### Điểm cần dev xác minh trong mã nguồn

| Mã | Quan sát | Mục BA | Cần kiểm tra |
| --- | --- | --- | --- |
| V-01 | Lấy dòng từ hợp đồng khung thì cột Nguồn trên lưới để trống; đơn vẫn lưu, trình duyệt và duyệt được | F17-BR01, F17-AC03 | Server có tự gán sc\_source\_type = Hợp đồng và sc\_fc\_item không; ô Đơn giá có bị khóa không (trên form nháp ô này sửa được) |
| V-02 | Duyệt đơn mua là hệ thống tự gửi email cho NCC; lần thử gửi thất bại và sinh cảnh báo Nghiêm trọng | F19 luồng chính bước 5 | Gửi tự động hay phải do MH bấm Gửi; dữ liệu demo đang dùng địa chỉ giống thật (info@traphaco.com.vn), cần đổi trước khi cấu hình máy chủ thư |
| V-03 | Đề nghị thanh toán SC-DNTT-2026-01202 đang chờ bậc 1/2 là vai trò SupplyCore Accountant | F03-BR03 (SC Payment Request: KTT, GĐ) | Rule mặc định có đúng KTT rồi GĐ không |
| V-04 | Phân hệ Kho có ô “Sổ kho (SLE)” kèm nút tạo mới | Mục 0.3 điểm 3 | Người dùng có tạo trực tiếp SC Stock Ledger Entry được không; nếu không thì bỏ nút |

## Vấn đề dễ dùng

Có 13 vấn đề, không vấn đề nào đòi đổi quy tắc nghiệp vụ trong BA; phần sửa nằm ở bố cục, chữ hiển thị và cách báo lỗi.

| Mã | Vấn đề | Màn hình | Mức độ |
| --- | --- | --- | --- |
| U-01 | Lưới dòng hàng 13 cột, ô nhập rộng khoảng 30 px | Đơn mua hàng | Cao |
| U-02 | Thông báo lỗi tự tắt, báo từng lỗi một, không chỉ ô lỗi | Mọi form | Cao |
| U-03 | “Đã gửi”, “Gửi duyệt”, “HD” gây hiểu nhầm | Đơn mua, Phiếu nhập | Trung bình |
| U-04 | Thuật ngữ kỹ thuật và tiếng Anh lẫn trong giao diện | Nhiều màn hình | Trung bình |
| U-05 | Định dạng ngày và số không thống nhất | Nhiều màn hình | Trung bình |
| U-06 | Danh sách chọn kho dài, kho tạm xếp trước | Đơn mua, Tổng quan, Tồn kho | Trung bình |
| U-07 | Bố cục vỡ ở màn hình rộng khoảng 1.100 px | Tổng quan, danh sách, form | Trung bình |
| U-08 | Gửi phiếu nhập xong không có bước tiếp theo | Phiếu nhập | Trung bình |
| U-09 | Lấy từ hợp đồng điền sẵn toàn bộ số lượng còn lại, tổng tiền hiện 0 | Đơn mua hàng | Trung bình |
| U-10 | Hộp xác nhận không nhất quán, hủy không hỏi lý do | Mọi chứng từ | Trung bình |
| U-11 | Bấm “Tạo Phiếu nhập” là sinh bản ghi ngay; số lô NCC đã nhập không hiện lại | Phiếu nhập | Thấp |
| U-12 | Form dài, lặp nội dung; phân hệ Kho 18 ô | Đơn mua, Kho | Thấp |
| U-13 | Ô nhập trong lưới không có nhãn; tiêu đề tab chung chung | Mọi form | Thấp |

### U-01. Lưới dòng hàng trên Đơn mua hàng không đọc được

**Bước tái hiện**

1. Mở Đơn mua hàng → Tạo mới ở cửa sổ rộng khoảng 1.100 px.
2. Bấm “Lấy từ Hợp đồng khung / Yêu cầu vật tư”, chọn một hợp đồng.
3. Cuộn xuống khối “Chi tiết (2)”.
4. Bấm vào ô Kho của một dòng và gõ “Kho Khoa D”.

**Thực tế:** lưới có 13 cột trên một hàng. Ô Mã VT rộng 64 px (hiện “Cồ”), ô SL 29 px, ô Đơn giá 30 px, ô Kho 46 px. Chữ gõ vào ô Kho không nhìn thấy; chọn xong ô vẫn trông như trống. Cột “NCC hẹn” chỉ đọc lại rộng 152 px.

**Đề xuất:** khi tạo đơn chỉ hiện Mã VT, ĐVT, SL, Đơn giá, Kho, Còn lại; đưa Nguồn, Báo giá, Hợp đồng, Tùy chọn, Lý do khẩn cấp vào phần mở rộng của dòng; ẩn hai cột NCC xác nhận và NCC hẹn cho tới khi đơn đã gửi. Lưới trên Phiếu nhập (7 cột) đang dùng tốt, có thể lấy làm mẫu.

### U-02. Thông báo lỗi dễ bị lỡ

**Bước tái hiện**

1. Trên đơn mua vừa lấy từ hợp đồng, chưa chọn Kho, bấm Lưu.
2. Trên phiếu nhập nháp chưa nhập hạn dùng, bấm Gửi duyệt, bấm OK.

**Thực tế:** lỗi hiện ở thẻ nổi góc trên phải rồi tự tắt sau khoảng 6 giây. Trang không cuộn tới ô lỗi (lưới nằm dưới màn hình), ô thiếu không được tô đỏ. Mỗi lần chỉ báo một lỗi. Nội dung kèm mã kỹ thuật: “SC-E-PR-MISSING-EXPIRY: Các dòng \[1, 2\] chưa nhập Hạn dùng…”. Thẻ nổi còn che nút Lưu, Hoàn tác ở đầu trang.

**Đề xuất:** giữ thẻ lỗi cho tới khi người dùng đóng; liệt kê mọi lỗi một lần; cuộn tới và tô đỏ ô đầu tiên bị lỗi; bỏ mã kỹ thuật khỏi câu hiển thị (vẫn ghi vào log).

### U-03. “Đã gửi”, “Gửi duyệt”, “HD” gây hiểu nhầm

**Bước tái hiện**

1. Mở một đơn mua đã duyệt: nhãn trạng thái ở đầu trang ghi “Đã gửi”, trong khi bước “Gửi NCC” ở khối Quy trình phê duyệt chưa được tích.
2. Mở một phiếu nhập nháp, bấm “Gửi duyệt”: hộp xác nhận nói “Gửi bản ghi này vào quy trình duyệt?”, nhưng bấm OK là phiếu ghi sổ kho ngay, không qua bậc duyệt nào.
3. Xem lưới dòng trên phiếu nhập: cột hạn dùng tên “HD”; bảng bên dưới gọi là “HSD”.

**Đề xuất:** dùng “Đã ghi sổ” (hoặc “Đã xác nhận”) cho trạng thái submit, để dành “Đã gửi NCC” cho việc gửi đơn; đổi nút trên phiếu nhập thành “Ghi nhập kho”; thống nhất “Hạn dùng” hoặc “HSD”. Cột QC ở chỗ ghi “QC”, chỗ ghi “KCS”: chọn một.

### U-04. Thuật ngữ kỹ thuật và tiếng Anh lẫn trong giao diện

**Nơi gặp và chữ đang hiện**

| Màn hình | Chữ đang hiện | Gợi ý |
| --- | --- | --- |
| Đơn mua hàng, khối lấy nguồn | “Lấy dữ liệu từ doc upstream”; “Đã lấy 2 dòng + 4 trường” | “Lấy từ hợp đồng hoặc yêu cầu vật tư”; “Đã điền 2 dòng hàng từ hợp đồng” |
| Đơn mua hàng đã duyệt | “Approved” | “Đã duyệt” |
| Tồn kho | “Pending” | “Chờ QC” |
| Yêu cầu cấp phát | “Routine”; “Bệnh nhân (Patient-Specific)” | “Thường quy”; bỏ phần trong ngoặc |
| Ô chọn kho, bệnh nhân | “+ Tạo mới Warehouse”, “+ Tạo mới Patient” | “+ Tạo kho mới” |
| Cảnh báo | Tiêu đề tab “Alert Center”; mã “SCR-13”; “Item … dưới safety stock”; “Framework Contract … sắp hết hạn” | Tiếng Việt, bỏ mã màn hình |
| Cấu hình | “(F01-BR01)”, “(F20)”, “(F11-E4)”; “PO Sent to Supplier quá X ngày chưa confirm → email reminder”; “Ngưỡng Executive duyệt FC”; “Safety stock mặc định” | Bỏ mã đặc tả; viết tiếng Việt |
| Ô phân hệ | Tên DocType dưới mỗi ô: “SC Item”, “SC Purchase Receipt”… | Ẩn với người dùng thường |
| Đầu mỗi form | “SC PURCHASE ORDER”, “SC DISPENSING REQUEST” | Ẩn hoặc thay bằng tên phân hệ |
| Chờ tôi duyệt | “SupplyCore Accountant”, “SupplyCore Council Member” | Tên vai trò tiếng Việt theo bảng 0.4 của BA |

### U-05. Định dạng ngày và số không thống nhất

**Bước tái hiện**

1. Mở form Đơn mua hàng: ô ngày hiện 12/16/2026 (tháng/ngày/năm).
2. Mở danh sách Đơn mua hàng: cột Ngày hiện 15/12/2026.
3. Mở một phân hệ: cột Cập nhật hiện 2026-12-15 14:07.
4. Mở Dự trù & gọi hàng: cột Năm hiện “2.027”.
5. Mở Cảnh báo: “-2,000,000.00”, “tồn 50.0 < safety 100.0”. Mở Cấu hình: 50000000 không có dấu ngăn.

**Đề xuất:** một hàm định dạng dùng chung: ngày dd/mm/yyyy ở mọi nơi kể cả ô nhập; số nguyên có dấu chấm ngăn nghìn; năm không định dạng như số; số lượng không hiện “.0”.

### U-06. Danh sách chọn kho dài, kho tạm xếp trước

**Bước tái hiện**

1. Trên đơn mua, bấm ô Kho của một dòng; hoặc mở bộ lọc kho ở Tổng quan và Tồn kho.

**Thực tế:** khoảng 40 mục. Đứng đầu là Tủ trực Khoa ICU 01, Kho Cách ly QC, rồi 20 kho tạm (Đang chuyển, Chờ hủy, Biệt trữ, Chờ kiểm nhập); kho chính nằm cuối. Đơn mua cho chọn cả kho tạm làm kho nhận và bắt chọn kho cho từng dòng.

**Đề xuất:** trên đơn mua và phiếu nhập chỉ liệt kê kho có sc\_is\_usable = 1; bộ lọc nhóm kho tạm dưới kho cha; thêm ô “Kho nhận” ở phần đầu đơn để áp cho mọi dòng. Việc này khớp F23-BR01.

### U-07. Bố cục vỡ ở màn hình rộng khoảng 1.100 px

**Bước tái hiện**

1. Thu cửa sổ Chrome còn khoảng 1.100 px, mở Tổng quan.
2. Mở danh sách Đơn mua hàng và Tồn kho.
3. Mở một phiếu nhập nháp, sửa một ô bất kỳ.

**Thực tế:** lời chào “Chào buổi sáng, Administrator” bị bộ lọc đè, mỗi chữ rơi một dòng. Mã SC-PO-2026-01026 gãy 4 dòng, tên vật tư gãy 4 dòng, bảng tràn ngang mất cột bên phải. Tiêu đề chứng từ bị cắt thành “Phiếu nhập S…”. Khi form chuyển sang trạng thái chưa lưu, thanh nút đổi chiều cao làm cả trang nhảy xuống khoảng 17 px.

**Đề xuất:** cho mã chứng từ không xuống dòng; ở màn hình hẹp đưa bộ lọc Tổng quan xuống dưới lời chào; giữ chiều cao thanh nút cố định.

### U-08. Gửi phiếu nhập xong không có bước tiếp theo

**Bước tái hiện**

1. Gửi một phiếu nhập. Xem đầu trang sau khi gửi.

**Thực tế:** đơn mua đã duyệt có khối “Hành động khả dụng” (Tạo Phiếu nhập…), còn phiếu nhập đã gửi thì không có gì dẫn tới Kiểm tra QC hay Lập biên bản kiểm nhập. Người dùng phải tự biết vào Nhận hàng & chứng từ → Chờ kiểm nhập.

**Đề xuất:** thêm khối “Hành động khả dụng” trên phiếu nhập: “Lập biên bản kiểm nhập”, “Bổ sung chứng từ”.

### U-09. Lấy từ hợp đồng điền sẵn toàn bộ số lượng còn lại

**Bước tái hiện**

1. Tạo đơn mua, lấy từ hợp đồng SC-FC-2026-00804 (lúc thử còn 100 và 50).
2. Xem phần xem trước cuối form trước khi lưu.

**Thực tế:** số lượng mỗi dòng được điền bằng đúng phần còn lại của hợp đồng (100 và 50). Vì ô SL chỉ rộng 29 px nên khó nhận ra. Lưu và duyệt là hợp đồng hết 100% số lượng. Trước khi lưu, phần xem trước ghi Thành tiền “—” và Tổng “0 ₫” dù đã có số lượng và đơn giá.

**Đề xuất:** để trống SL hoặc hiện rõ “Còn lại: 100” cạnh ô; tính tổng ngay khi nhập.

### U-10. Hộp xác nhận không nhất quán, hủy không hỏi lý do

**Bước tái hiện**

1. Bấm Duyệt trên đơn mua: hiện hộp thoại riêng của app có ô Ý kiến.
2. Bấm Gửi duyệt trên phiếu nhập, hoặc Hủy trên chứng từ đã gửi: hiện hộp thoại mặc định của trình duyệt (“Hủy bản ghi này?”).

**Thực tế:** hai kiểu hộp thoại khác nhau. Hủy một đơn mua đã duyệt hoặc phiếu nhập đã ghi sổ chỉ cần bấm OK, không hỏi lý do.

**Đề xuất:** dùng một kiểu hộp thoại của app; khi hủy chứng từ đã ghi sổ bắt nhập lý do và nêu hậu quả (ví dụ “Sẽ trả 150 đơn vị về hợp đồng SC-FC-…”).

### U-11. “Tạo Phiếu nhập” sinh bản ghi ngay; số lô NCC không hiện lại

**Bước tái hiện**

1. Trên đơn mua đã duyệt bấm “Tạo Phiếu nhập (PR)”.
2. Nhập Số lô NCC “TEST-L1”, hạn dùng, gửi phiếu.

**Thực tế:** vừa bấm là có phiếu nháp SC-PR-… đã lưu, kèm thẻ “Đã thực hiện: Tạo Phiếu nhập (PR)”. Bấm nhầm sẽ để lại phiếu nháp. Sau khi gửi, bảng dòng chỉ hiện mã lô nội bộ (VTPT-COND-70-202812-001), không thấy số lô NCC đã nhập.

**Đề xuất:** mở form chưa lưu, chỉ sinh số khi bấm Lưu; hiện cả số lô NCC cạnh mã lô nội bộ.

### U-12. Form dài, lặp nội dung; phân hệ Kho 18 ô

**Bước tái hiện**

1. Mở Đơn mua hàng → Tạo mới, cuộn hết trang.
2. Mở phân hệ Kho.

**Thực tế:** form tạo đơn có khối “Gửi đơn và phản hồi NCC” gồm 8 ô chỉ đọc chưa dùng tới, rồi lặp lại toàn bộ đơn ở phần xem trước bên dưới. Phân hệ Kho bày 18 ô chứng từ ngang hàng, từ Lô, Sổ kho tới Nhóm nguy hại GHS. Trang Chờ tôi duyệt có 20 nút lọc, 18 nút trống.

**Đề xuất:** ẩn khối phản hồi NCC cho tới khi đơn đã gửi; phần xem trước chỉ hiện sau khi lưu; ở phân hệ Kho tách “Việc hằng ngày” và “Danh mục, cấu hình”; ẩn nút lọc không có chứng từ.

### U-13. Ô nhập trong lưới không có nhãn; tiêu đề tab chung chung

**Bước tái hiện**

1. Mở phiếu nhập nháp bằng trình đọc màn hình hoặc xem cây truy cập trong DevTools.
2. Mở vài chứng từ ở nhiều tab trình duyệt.

**Thực tế:** ô trong lưới dòng hàng không có tên truy cập (ô số lô, hạn dùng, nút xóa dòng đều trống tên; ô tích chứng từ có tên “on”). Mọi chứng từ có tiêu đề tab “Chi tiết — SupplyCore”, mọi phân hệ là “Phân hệ — SupplyCore”.

**Đề xuất:** gắn aria-label theo tên cột và số dòng; tiêu đề tab theo số chứng từ, ví dụ “SC-PO-2026-01361 — Đơn mua hàng”.

## Kết quả vòng 2

Vòng 2 đi thêm đơn mua vượt số lượng, mẫu in PF-05, chuyển kho hai bước và xác nhận nhận hàng, vẫn bằng tài khoản Administrator. Có 7 lỗi mới, 7 mục BA đạt thêm và 3 điểm cần xác minh.

| Mã | Lỗi | Mục BA | Mức độ |
| --- | --- | --- | --- |
| R-01 | Bảng “Chọn tồn kho nguồn” hiện số tồn sai | F28, F23 | Cao |
| R-02 | Yêu cầu chuyển kho do người lập tự duyệt, không qua bộ máy F03 | Mục 0.3 điểm 4, F02-BR01 | Cao |
| R-03 | Ô Đơn giá của dòng theo hợp đồng sửa được, lưu thì lặng lẽ trả về giá hợp đồng | F17-AC03 | Trung bình |
| R-04 | Nhãn “Biệt trữ” hiện trên mọi dòng tồn của lô ở mọi kho | F23-E1 | Trung bình |
| R-05 | Form chuyển kho bị bản đồ và bảng tồn đẩy xuống, điền sẵn toàn bộ số tồn | F28 | Trung bình |
| R-06 | Phiếu xác nhận nhận hàng hiển thị dữ liệu thô | F28 | Thấp |
| R-07 | Tìm theo lô phải gõ đủ mã; thông báo lỗi lẫn tiếng Anh | — | Thấp |

### R-01. Bảng “Chọn tồn kho nguồn” hiện số tồn sai

**Bước tái hiện**

1. Luân chuyển nội bộ → Tạo yêu cầu chuyển kho. Chọn Kho nguồn = Kho Trung chuyển.
2. Xem bảng “Chọn tồn kho nguồn” hiện ra ở đầu trang.
3. Tích dòng DTRC-RL lô DTRC-RL-202806-001, bấm “Điền 1 dòng vào chi tiết”, chọn Kho đích = Kho Khoa Nhi, sửa SL yêu cầu = 5, Lưu, Gửi duyệt.
4. Bấm “Xuất kho (tạo phiếu chuyển)”.

**Mong đợi:** bảng chỉ liệt kê lô đang có ở kho nguồn với đúng số tồn khả dụng.

**Thực tế:** bảng liệt kê 21 dòng, cột SL tồn ghi 100 cho mọi dòng. Màn hình Tồn kho cùng lúc ghi Kho Trung chuyển có DTRC-RL lô 002 là 70, DTRC-GLU5 lô 002 là 30, và không có DTRC-RL lô 001. Bước 4 bị chặn: “Không đủ tồn khả dụng cho DTRC-RL lô DTRC-RL-202806-001 tại kho Kho Trung chuyển: cần 5.0, còn 0.0”. Người dùng chỉ biết sai sau khi yêu cầu đã được duyệt.

**Đề xuất:** bảng lấy số từ cùng nguồn với màn hình Tồn kho (tồn theo lô-kho, đã trừ kho tạm); kiểm tra đủ tồn ngay khi lưu yêu cầu.

### R-02. Yêu cầu chuyển kho do người lập tự duyệt

**Bước tái hiện**

1. Tạo một Yêu cầu chuyển kho, Lưu, bấm Gửi duyệt.
2. Xem khối “Quy trình phê duyệt” và ô “Cần manager”.

**Mong đợi:** mọi bước duyệt đi qua bộ máy F03 (mục 0.3 điểm 4); người lập không duyệt chứng từ của mình (F02-BR01).

**Thực tế:** SC-TR-2026-01378 chuyển ngay sang Đã duyệt, ghi “Duyệt chuyển kho — Administrator” cùng phút với lúc lập, dù ô “Cần manager” ghi Có. Chứng từ không có khối Phê duyệt và Lịch sử duyệt như Đơn mua hàng, tức vẫn dùng cơ chế duyệt cũ.

### R-03. Ô Đơn giá của dòng theo hợp đồng sửa được

**Bước tái hiện**

1. Tạo đơn mua từ hợp đồng SC-FC-2026-00804. Ở dòng Cồn 70 độ sửa Đơn giá từ 25.000 thành 30.000.
2. Lưu, rồi xem lại dòng.

**Mong đợi:** ô Đơn giá chỉ đọc khi dòng có nguồn Hợp đồng (F17-AC03).

**Thực tế:** ô cho gõ 30.000. Lưu thành công, không có thông báo; đơn giá trên đơn đã lưu là 25.000. Quy tắc F17-BR02 được giữ ở server, nhưng người dùng không biết số mình gõ đã bị bỏ.

**Đề xuất:** khóa ô trên giao diện, hoặc báo “Đơn giá lấy theo hợp đồng: 25.000”.

### R-04. Nhãn “Biệt trữ” hiện trên mọi dòng tồn của lô

**Bước tái hiện**

1. Chuyển 5 chai DTRC-RL lô DTRC-RL-202806-002 từ Kho Trung chuyển sang Kho Khoa Nhi.
2. Ở Hàng chuyển đến chờ nhận, xác nhận Thực nhận 4, Hỏng 1.
3. Mở Tồn kho, tìm lô DTRC-RL-202806-002.

**Mong đợi:** chỉ 1 chai hỏng mang trạng thái Biệt trữ; trạng thái ghi theo lô-kho (F23-E1).

**Thực tế:** số liệu đúng (Tồn khả dụng 94, Tồn chờ xử lý 1), nhưng cả 4 dòng tồn của lô, gồm 65 chai ở Kho Trung chuyển, 25 chai ở Tủ trực Khoa ICU 01 và 4 chai ở Kho Khoa Nhi, đều mang nhãn “Đạt” kèm “Biệt trữ”. Người xem sẽ hiểu cả lô bị khóa.

**Đề xuất:** nhãn trên từng dòng lấy trạng thái của đúng lô-kho đó; trạng thái xấu nhất chỉ hiện ở trang chi tiết lô.

### R-05. Form chuyển kho bị đẩy xuống, điền sẵn toàn bộ số tồn

**Bước tái hiện**

1. Tạo yêu cầu chuyển kho, chọn Kho nguồn, rồi bấm ngay vào ô Kho đích.
2. Tích một dòng tồn và bấm “Điền 1 dòng vào chi tiết”.
3. Mở phiếu chuyển kho vừa sinh và bấm Gửi duyệt.

**Thực tế:** vừa chọn Kho nguồn, bảng tồn 10 dòng chèn vào đầu trang, cả form tụt xuống khoảng 700 px nên cú bấm kế tiếp trượt sang ô khác. Dòng được điền có SL yêu cầu = 100, bằng cả số tồn ghi trong bảng. Trên phiếu chuyển kho, bản đồ chỉ đường và bảng tồn chiếm trọn màn hình đầu; phải cuộn mới thấy dòng hàng. Gửi phiếu xuất xong, app báo “Chuyển sang xếp hàng lên kệ...” dù hàng đang đi sang kho Đang chuyển.

**Đề xuất:** đặt bảng chọn tồn dưới phần Kho hoặc mở trong hộp thoại; để trống SL yêu cầu; thu gọn bản đồ mặc định.

### R-06. Phiếu xác nhận nhận hàng hiển thị dữ liệu thô

**Bước tái hiện**

1. Mở SC-NCK-2026-01385 (đã ghi nhận, Thực nhận 4, Hỏng 1).

**Thực tế:** cột SL hỏng ghi “Có” thay vì 1; cột SL thiếu trống. “Lúc nhận” ghi “2026-12-16 10:18:48.659568”. Mục “stock entries” ghi nguyên chuỗi `["SC-SE-2026-01386", "SC-SE-2026-01389"]`.

### R-07. Tìm theo lô phải gõ đủ mã; thông báo lỗi lẫn tiếng Anh

**Bước tái hiện**

1. Ở Tồn kho, gõ “DTRC-RL-202806” vào ô Lô, Enter: không có kết quả. Gõ đủ “DTRC-RL-202806-002”: ra 4 dòng.
2. Mở phiếu xuất chuyển SC-SE-2026-01379, bấm Hủy.

**Thực tế:** ô Lô chỉ khớp mã đầy đủ. Thông báo ở bước 2: “…không hủy phiếu xuất chuyển Cannot delete or cancel because SC Stock Entry SC-SE-2026-01379 is linked with SC Transfer Receipt SC-NCK-2026-01385”. Lỗi thiếu tồn ghi “(loại trừ QC Pending/Rejected/Blocked)”.

### Mục BA đạt thêm ở vòng 2

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| F17-AC01 | Đặt 150 khi hợp đồng còn 100, Lưu | Bị chặn: “Vật tư VTPT-COND-70: hợp đồng HD-2026-TPC-002 còn 100, đặt 150” |
| F17-BR01 (đóng V-01) | Xem bản in đơn SC-PO-2026-01376, kể cả dòng để trống cột Nguồn | Cả hai dòng có Nguồn mua = Hợp đồng và dòng hợp đồng |
| F17-BR02 | Sửa đơn giá thành 30.000 rồi Lưu | Đơn lưu với 25.000 theo hợp đồng (xem R-03 về cách báo) |
| F04-BR01, BR02 | Mở mẫu PF-05 của đơn nháp | Có chữ chìm “NHÁP”; “Bốn triệu bảy trăm năm mươi nghìn đồng”; số hợp đồng trên từng dòng |
| F28 luồng hai bước, AC02 | Chuyển 5, nhận 4, hỏng 1 | Phiếu xuất đi Kho Trung chuyển → Kho Trung chuyển - Đang chuyển; sau xác nhận: Kho Trung chuyển 70 → 65, Kho Khoa Nhi +4, 1 chai vào Kho Cách ly QC |
| F28-BR01 | Nhập Thực nhận 5, Hỏng 2 | Bị chặn: “Dòng 1: nhận + hỏng vượt SL gửi (5)” |
| Hủy phiếu nhập trả tồn | Đếm lại Tồn kho sau khi hủy SC-PR-2026-01363 | Từ 51 bản ghi, 30 lô về 49 bản ghi, 28 lô |

Mẫu PF-05 còn ba chỗ trống: cột Hãng / Nước SX không có dữ liệu, “Địa điểm giao” ghi “— Hà Đông, Hà Nội” thiếu tên kho, và chưa có dòng cơ quan chủ quản.

### Điểm cần xác minh thêm

| Mã | Quan sát | Mục BA |
| --- | --- | --- |
| V-05 | Phiếu dự trù nháp SC-DTK-2026-01108 (Khoa Nội tổng hợp, năm 2027) có 0 dòng; BA yêu cầu phiếu nháp có sẵn vật tư đã dùng 12 tháng | F18-AC01 |
| V-06 | Trang di động `/supplycore/m/receiving` có 4 mục: Tra cứu, Duyệt, Tiếp nhận, Bảng tin; chưa thấy nhận chuyển kho và ghi nhiệt độ. Trang Tiếp nhận báo “Không có phiếu nhập chờ” trong khi có 13 phiếu chờ kiểm nhập | Mục 0.3 điểm 7 |
| V-07 | Phiếu xác nhận nhận hàng không hủy được (“xử lý chênh lệch bằng điều chỉnh”); hàng hỏng vào Kho Cách ly QC chứ không vào kho Biệt trữ của kho nhận | F28-E2 |

### Chứng từ vòng 2 để lại trên hệ thống

| Chứng từ | Trạng thái | Ghi chú |
| --- | --- | --- |
| SC-PO-2026-01376 | Đã xóa | Đơn nháp đang chờ duyệt, xóa sau khi thử |
| SC-TR-2026-01377 | Đã hủy | Yêu cầu chuyển lô không có ở kho nguồn (R-01) |
| SC-TR-2026-01378, SC-SE-2026-01379, SC-SE-2026-01386, SC-SE-2026-01389, SC-NCK-2026-01385 | Đã ghi sổ, không hủy được | 5 chai DTRC-RL lô DTRC-RL-202806-002 rời Kho Trung chuyển: 4 chai ở Kho Khoa Nhi, 1 chai ở Kho Cách ly QC |

## Kết quả vòng 3

Vòng 3 chạy luồng mua hàng → kiểm nhập bằng hai tài khoản và xác nhận phần lớn quy tắc duyệt, phân quyền hoạt động đúng. Có 6 vấn đề mới, 8 mục BA đạt thêm, và 12 vấn đề cũ đã được sửa.

### Tài khoản và chứng từ dùng trong vòng 3

| Hạng mục | Giá trị |
| --- | --- |
| Tài khoản lập | `test.nguoilap@sc.local`, vai trò Purchaser, Storekeeper, Warehouse Officer, Ward Staff, Accountant, sau thêm Executive; phạm vi mọi kho, mọi khoa; cửa sổ rộng khoảng 700 px |
| Tài khoản duyệt | Administrator, cửa sổ rộng khoảng 1.100 px |
| SC-PO-2026-01396 | Đơn mua 10 + 5 từ hợp đồng SC-FC-2026-00804, tài khoản thử lập, Administrator duyệt; đã ghi sổ |
| SC-PR-2026-01398 | Phiếu nhập cho đơn trên, lô UX-L1 (hạn 31/12/2028) và UX-L2 (hạn 15/02/2027); đã ghi sổ, chờ kiểm nhập |
| SC-HD-2026-1404 | Hội đồng kiểm nhập thử, Administrator lập, tài khoản thử duyệt bậc Giám đốc; Hiệu lực. Tệp đính kèm QD-TEST-UX-01.pdf là tệp giả để thử |
| BBKN-2026-0001 | Biên bản kiểm nhập, đang Chờ xác nhận hội đồng, 1/3 đã xác nhận |

### Vấn đề mới

| Mã | Vấn đề | Mục BA | Mức độ |
| --- | --- | --- | --- |
| T-01 | Chủ tịch bấm xác nhận khi chưa đủ người thì bị từ chối với câu “Mới 2/3 thành viên xác nhận”, không nói ai còn thiếu và Chủ tịch phải ký sau cùng | F21-AC01 | Trung bình |
| T-02 | Tài khoản không có quyền vẫn thấy ô và nút “Gắn mã” GTIN; bấm mới báo “Không có quyền gắn mã vạch cho vật tư” | F22-E1 | Thấp |
| T-03 | Ở cửa sổ 700 px, tiêu đề chứng từ bị các nút đè; nhãn phân hệ rơi mỗi chữ một dòng | — | Trung bình |
| T-04 | Lưới “Kết quả theo dòng” của biên bản kiểm nhập có 14 cột, phải cuộn ngang | F21 | Trung bình |
| T-05 | Phiếu nhập đã ghi sổ vẫn chưa có khối “Hành động khả dụng” dẫn sang lập biên bản (U-08 chưa sửa); màn hình Chờ kiểm nhập vẫn ghi “Thiếu chặn” trong khi phiếu ghi “chưa chặn” | F21 | Thấp |
| T-06 | Danh sách vai trò có 15 vai trò, thiếu Chief Accountant, Tender Officer, Council Member, Integration theo bảng 0.4 | Mục 0.4 | Cần xác minh |

**T-01, bước tái hiện**

1. Tạo hội đồng kiểm nhập 3 thành viên (Chủ tịch, Thư ký, Ủy viên), duyệt cho Hiệu lực.
2. Ở Chờ kiểm nhập, chọn một phiếu nhận, bấm Lập biên bản, nhập kết quả, Lưu, bấm “Gửi hội đồng xác nhận”.
3. Thư ký bấm “Xác nhận biên bản” → Xác nhận.
4. Đăng nhập tài khoản Chủ tịch, bấm “Xác nhận biên bản” → Xác nhận.

**Thực tế:** bước 4 báo “Mới 2/3 thành viên xác nhận” và ô Đã xác nhận của Chủ tịch vẫn trống. Hệ thống chặn đúng theo F21-AC01, nhưng người dùng không biết phải chờ ai. **Đề xuất:** “Chủ tịch ký sau cùng. Còn thiếu xác nhận của: Test Manager (Ủy viên)”; ẩn nút với Chủ tịch cho tới khi đủ người.

**T-02, bước tái hiện:** đăng nhập tài khoản chỉ có vai trò thủ kho, mở phiếu nhập nháp, dán `(01)08936012345678(17)270200(10)AB123` vào ô quét, bấm Quét, chọn vật tư, bấm “Gắn mã”.

**T-03, bước tái hiện:** thu cửa sổ còn khoảng 700 px, mở SC-PO-2026-01396.

### Mục BA đạt thêm ở vòng 3

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| F02-BR01 | Administrator lập hội đồng rồi tự xem khối Phê duyệt | Ghi “Người lập không được tự duyệt chứng từ của mình”, không có nút Duyệt |
| F03 luồng chính | Tài khoản thử trình đơn 475.000 đ; Administrator mở Chờ tôi duyệt | Đơn hiện ở bậc 1/1 “Trưởng phòng vật tư / Trưởng khoa Dược”, hạn 24 giờ; duyệt xong đơn tự ghi sổ |
| F03-BR03 (hội đồng) | Trình duyệt hội đồng | Bậc Giám đốc, SLA 48 giờ; tài khoản có vai trò Executive duyệt được |
| F05-AC01 | Lập biên bản cho phiếu nhận kho Kho Khoa Dược | Hội đồng SC-HD-2026-1404 tự điền, 3 thành viên điền sẵn |
| F21-AC01 | Ghi sổ biên bản khi mới 1/3 xác nhận | Bị chặn: “Mới 1/3 thành viên xác nhận” |
| F21-AC03 | Dòng có hạn dùng 15/02/2027 | Ô “Hạn đủ” không tích; chọn Đạt thì báo “hạn dùng còn dưới 180 ngày. Chọn Đạt có điều kiện, ghi lý do và xin Trưởng phòng VT duyệt” |
| F22-E1 | Quét mã có GTIN chưa gắn vật tư | Báo “GTIN 08936012345678 chưa gắn vật tư nào” kèm ô gắn mã; tài khoản thủ kho bị từ chối gắn |
| F02 (quyền đọc User) | Tài khoản thử tìm “Admin” trong ô chọn thành viên hội đồng | Không có kết quả; tài khoản thường không đọc được danh sách người dùng |

### Vấn đề vòng 1 và 2 đã thấy sửa trên app

| Mã | Trạng thái lúc 10:41–10:56 |
| --- | --- |
| B-01 | Đã sửa trên Đơn mua hàng và Hội đồng |
| B-05 | Số cảnh báo đang mở giảm từ 22 xuống 11 đến 13; cần mở lại trang Cảnh báo để chắc đã hết trùng |
| B-08 | Nhãn đổi thành “Thiếu 2 chứng từ bắt buộc (chưa chặn)” |
| U-01, U-09 | Lưới đơn mua còn 6 cột: Vật tư, ĐVT, SL, Còn lại HĐ, Đơn giá, Thành tiền; SL để trống, có cột Còn lại HĐ |
| U-02 | Lỗi liệt kê mọi ô thiếu (“Còn 2 ô bắt buộc chưa điền: Dòng 1: SL, Dòng 2: SL”), cuộn tới ô và viền đỏ |
| U-03 | Nút trên phiếu nhập là “Ghi nhập kho”; trạng thái là “Đã ghi sổ” |
| U-04 | “Đã điền 2 dòng hàng từ hợp đồng khung”, “+ Tạo kho mới”, nhãn phân hệ tiếng Việt thay tên DocType, vai trò tiếng Việt ở Chờ tôi duyệt |
| U-05 | Ô ngày nhập và hiện theo dd/mm/yyyy |
| U-06 | Có ô “Kho nhận” ở phần đầu đơn, áp cho mọi dòng |
| U-10 | Ghi sổ dùng hộp thoại của app: “Ghi sổ BBKN-2026-0001?” |
| U-12 | Form tạo đơn không còn khối “Gửi đơn và phản hồi NCC” |
| U-13 | Ô trong lưới có nhãn (“SL nhận dòng 1”); tiêu đề tab theo số chứng từ |

Các mục còn lại (B-02, B-03 về dữ liệu mẫu, B-04, B-06, U-07, U-08, U-11, R-01 đến R-07) chưa được kiểm lại ở vòng 3.

## Kết quả vòng 4 (16/12/2026): phạm vi kho, duyệt nhiều bậc, đề nghị thanh toán

Thử bằng hai tài khoản: Administrator (lập, chỉnh quyền) và test.nguoilap@sc.local (vai trò Accountant, Executive, Manager, Purchaser, Storekeeper, Ward Staff, Warehouse Officer). Cửa sổ trình duyệt của tài khoản thử rộng khoảng 700 px.

### Lỗi lệch BA

**P-01. Người chỉ có quyền ở kho nhận không thấy yêu cầu chuyển kho gửi tới kho mình (F02-BR04, F02-AC03). Mức: cao.**

Cách tái hiện:

1. Administrator vào Người dùng & Quyền, bấm Phạm vi ở dòng test.nguoilap@sc.local, bỏ “Mọi kho” và “Mọi khoa”, chỉ chọn Kho Khoa Nhi và Khoa Nhi, Lưu phạm vi.
2. Administrator tạo Yêu cầu chuyển kho từ Kho Trung chuyển tới Kho Khoa Nhi (đã thử với SC-TR-2026-01405, 3 chai DTRC-RL lô DTRC-RL-202806-002), bấm Trình duyệt.
3. Đăng nhập test.nguoilap (có vai trò Manager và Storekeeper), mở Chờ tôi duyệt và mở thẳng `/supplycore/doc/SC Transfer Request/SC-TR-2026-01405`.

Thực tế: trang báo “Không tìm thấy SC Transfer Request SC-TR-2026-01405”; danh sách Chờ tôi duyệt không có chứng từ này. Phiếu đã nhận xong SC-TR-2026-01378 (cùng tuyến) cũng báo không tìm thấy. Khi Administrator trả phạm vi về “mọi kho · mọi khoa” thì cùng tài khoản thấy chứng từ và duyệt được ngay, nên nguyên nhân là bộ lọc phạm vi kho chỉ xét kho xuất.

Mong đợi theo BA: chứng từ hai kho hiển thị cho người có quyền ở kho xuất hoặc kho nhận; người ở kho nhận thấy phiếu, không có nút Xuất, có nút Xác nhận nhận. Hệ quả hiện tại: thủ kho khoa không thể xác nhận nhận hàng chuyển tới kho mình nếu không được cấp thêm quyền ở kho xuất.

**P-02. Bậc 1 của Đề nghị thanh toán là “Kế toán” chứ không phải Kế toán trưởng (F03-BR03, F34). Mức: trung bình.**

Cách tái hiện: mở SC-DNTT-2026-01202 khi đang Chờ duyệt; khung Phê duyệt ghi bậc 1 “Kế toán · SLA 24 giờ”, bậc 2 “Giám đốc (GĐ) · SLA 48 giờ”. Tài khoản chỉ có vai trò Accountant duyệt được bậc 1. BA yêu cầu KTT kiểm soát rồi GĐ duyệt. Liên quan T-06 (danh sách vai trò chưa có Kế toán trưởng).

**P-03. Chứng từ đang Chờ duyệt vẫn hiện nhãn “Nháp” và nút Lưu, Xóa nháp cho người duyệt. Mức: trung bình.**

Cách tái hiện: người duyệt (không phải người lập) mở SC-DNTT-2026-01202 hoặc một Yêu cầu chuyển kho đang Chờ duyệt. Thanh tiêu đề hiện “Nháp · Hoàn tác · Lưu · Xóa nháp” cạnh khung Phê duyệt ghi “Chờ duyệt”. Người duyệt dễ hiểu nhầm là chứng từ chưa trình, và có thể sửa hoặc xóa chứng từ của người khác trong lúc duyệt. Đề xuất: khi đã trình duyệt thì nhãn trạng thái là “Chờ duyệt” (hoặc tên bậc), khóa sửa, ẩn nút xóa với người không lập. Chưa bấm thử Xóa nháp trên chứng từ của người khác nên chưa biết máy chủ có chặn hay không.

### Vấn đề dễ dùng

- **P-04.** Lịch thanh toán: dòng hóa đơn đã đề nghị đủ bị khóa ô chọn nhưng cột Ghi chú để trống và không có chú thích khi rê chuột. Nên ghi rõ “Đã nằm trên SC-DNTT-…”.
- **P-05.** Thông báo vượt còn nợ viết “Hóa đơn SC-PI-2026-00783: đề nghị 5.000.000,00 > còn nợ 4.125.000,00”: dùng mã nội bộ thay cho số hóa đơn của NCC đang hiện trên lưới, và số có đuôi “,00” khác cách hiển thị ở các ô. Ô Tổng đề nghị không tính lại khi sửa dòng (vẫn 4.125.000 lúc dòng đã là 5.000.000).
- **P-06.** Khi phạm vi bị giới hạn, lỗi quyền hiện tên kỹ thuật (“Không có quyền đọc SC Purchase Receipt”, “Không tìm thấy SC Transfer Request”) thay cho tên tiếng Việt của chứng từ; hai trường hợp cùng bản chất lại báo hai kiểu khác nhau.
- **P-07.** Tổng quan của tài khoản thử ghi “Theo vai trò của tôi (Quản trị Hệ thống)” dù tài khoản không có vai trò quản trị; lời chào chỉ hiện “(UX)” thay cho tên đầy đủ. Ô ngày trong hộp Phạm vi vẫn theo dạng mm/dd/yyyy.
- **P-08.** Trang Thanh toán & công nợ, bảng Gần đây còn chữ tiếng Anh (“3-WAY”, “Match”, “Not Applicable”, cột “PR”) và hiện mã NCC (SC-SUP-00672) trong khi trang danh sách hiện tên NCC.
- **P-09.** Form Tạo Đề nghị hủy hiện sẵn cả nhóm “Thực hiện hủy (sau khi duyệt)” gồm 9 trường ngay lúc lập. Đính chính ở vòng 7: nhận định này sai và đã rút lại. Nhìn trực tiếp form thì nhóm này không hiện lúc lập; dev không cần sửa.

### Đạt

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| F02-AC01 | Tài khoản thử chỉ có Kho Khoa Nhi mở Tồn kho, Tổng quan, danh sách Phiếu nhập, mở thẳng SC-PR-2026-01027 | Tồn kho 1 dòng ở Kho Khoa Nhi, bộ lọc kho chỉ có Kho Khoa Nhi, giá trị tồn 140,0k, Phiếu nhập 0 bản ghi, phiếu ngoài phạm vi bị từ chối đọc |
| F03-BR02 | Tài khoản thử duyệt bậc 1 của SC-DNTT-2026-01202 rồi mở lại | Nút Duyệt biến mất, hiện “Anh/chị vừa duyệt bậc trước — bậc này cần người khác”; danh sách chuyển sang “Chờ GĐ” |
| F03 trên chuyển kho | Administrator trình SC-TR-2026-01405, tài khoản thử duyệt | Bậc “Quản lý (QL) · SLA 24 giờ”, duyệt xong tự ghi sổ, hiện nút “Xuất kho (tạo phiếu chuyển)” |
| F34-BR01 | Lịch thanh toán, chọn INV-KNNKmo (còn nợ 4.125.000), Lập đề nghị, sửa Đề nghị trả thành 5.000.000, Lưu | Bị chặn với thông báo vượt còn nợ |
| F34-BR02, F34-AC01 (mức giao diện) | Lịch thanh toán, hóa đơn INV-Yfqxyj đã đề nghị đủ 8.250.000 | Cột “Còn đề nghị được” = 0, ô chọn bị khóa. Chưa thử gọi thẳng máy chủ |
| F34 luồng (2) | Lập đề nghị từ Lịch thanh toán | Hồ sơ tự gom 3 dòng (hóa đơn, phiếu nhập, biên bản giao nhận), dòng thiếu chứng từ bỏ trống ô “Có” |
| Hủy chứng từ | Hủy SC-TR-2026-01405 | Hộp thoại nêu hệ quả và bắt nhập lý do hủy (U-10 đã sửa đủ) |

### Đã thấy sửa so với vòng trước

- R-01: bảng chọn tồn nguồn trên Yêu cầu chuyển kho hiện đúng tồn từng lô (30, 100, 90, 65…).
- R-02: Yêu cầu chuyển kho đi qua nút Trình duyệt và bộ máy duyệt F03; người lập không tự duyệt được.
- U-11: form tạo mới (Đề nghị hủy) không còn sinh bản nháp ngay khi mở, ghi “Bản ghi mới — điền form và lưu”.
- Ô chọn kho đưa kết quả khớp chính xác lên đầu.

### Dữ liệu thử của vòng này

- SC-TR-2026-01405: đã duyệt rồi hủy, không đổi tồn kho.
- SC-DNTT-2026-01406: bản nháp, đã xóa.
- SC-DNTT-2026-01202 (do Administrator lập ngày 15/12, không phải chứng từ thử): tài khoản thử đã duyệt bậc 1, hiện ở “Chờ GĐ”. Thao tác này không hoàn tác được từ giao diện.
- Phạm vi của test.nguoilap@sc.local đã trả về “mọi kho · mọi khoa”.

## Kết quả vòng 5 (16/12/2026, trưa): dự trù, kiểm kê, nhiệt độ kho, đấu thầu

Administrator dùng cửa sổ rộng khoảng 1.100 px; tài khoản thử test.nguoilap@sc.local dùng cửa sổ khoảng 700 px.

### Lỗi lệch BA

**Q-01. Nút “Thêm gói thầu” trên Kế hoạch lựa chọn nhà thầu luôn báo lỗi (F14). Mức: cao.**

Cách tái hiện:

1. Administrator vào Đấu thầu & HĐ khung, bấm “Tạo kế hoạch lựa chọn nhà thầu”, nhập Tên kế hoạch, Năm 2027, Tổng giá trị kế hoạch 1.000.000, Lưu.
2. Bấm “Thêm gói thầu” trong Hành động khả dụng, nhập Tên gói, bấm Xác nhận.

Thực tế: góc dưới hiện “Error: Data missing in table: Phần / lô”, hộp thoại không đóng, bảng Gói thầu vẫn 0 dòng. Hộp thoại chỉ hỏi tên gói trong khi gói thầu bắt buộc có ít nhất một phần lô, nên nút này không thể thành công. Kế hoạch SC-KHLCNT-2026-1360 lập sáng 16/12 cũng đang có 0 gói. Đường vòng hiện tại: vào danh sách Gói thầu, Tạo mới, tự chọn Kế hoạch và nhập phần lô.

Mong đợi: tạo được gói từ kế hoạch (hộp thoại mở thẳng form gói đã điền sẵn kế hoạch, hoặc cho lưu gói chưa có phần lô ở trạng thái nháp); thông báo bằng tiếng Việt.

**Q-02. Kế hoạch có phần lô chưa có căn cứ giá vẫn trình duyệt được (F14-AC03). Mức: cao.**

Cách tái hiện:

1. Với kế hoạch ở Q-01, tạo Gói thầu mới: chọn Kế hoạch, Mã gói, Tên gói, thêm một dòng Phần / lô (Phần 1, vật tư DTRC-GLU5, SL 100, đơn giá 5.000), để cột Căn cứ giá ở “— Chọn —”, không thêm dòng nào ở bảng Tài liệu căn cứ giá, Lưu.
2. Mở lại kế hoạch, bấm Trình duyệt.

Thực tế: báo “Đã trình duyệt”, kế hoạch chuyển Chờ duyệt (đã thử với SC-KHLCNT-2026-1408 và SC-GT-2026-1409). Mong đợi theo BA: chặn và nêu phần lô thiếu căn cứ giá.

**Q-03. Không xóa được kế hoạch và gói thầu nháp vì hai chứng từ chặn lẫn nhau. Mức: trung bình.**

Cách tái hiện: sau khi kế hoạch ở Q-02 bị từ chối (trạng thái Bị từ chối), Administrator bấm Xóa nháp trên gói SC-GT-2026-1409 rồi trên kế hoạch SC-KHLCNT-2026-1408.

Thực tế: gói báo “Không hủy được Gói thầu SC-GT-2026-1409 vì đã có SC Tender liên kết — hủy chứng từ đó trước. Plan SC-KHLCNT-2026-1408”; kế hoạch báo câu tương tự trỏ ngược về gói. Bấm “Xóa dòng” ở bảng Gói thầu của kế hoạch rồi Lưu thì dòng vẫn còn. Người dùng không có cách nào xóa một kế hoạch lập nhầm đã có gói. Thông báo còn lẫn tên kỹ thuật (“SC Tender”, “Plan”, “Package”) và dùng chữ “hủy” cho thao tác xóa.

**Q-04. Không thấy cảnh báo bỏ đo nhiệt độ (F25-AC02). Mức: trung bình, cần dev xác nhận.**

Cách tái hiện: mở Kho, Nhiệt độ, độ ẩm kho lúc 11:35 ngày 16/12. Cả hai điểm đo (Kho chính khu A, Tủ lạnh vắc xin 01) ghi “hôm nay 0 lần”; lần đo gần nhất trên biểu đồ là 15:00 ngày 14/12. Mở Trung tâm cảnh báo bằng Administrator và bằng tài khoản thử: chỉ có cảnh báo ngoài ngưỡng cũ (9,4 °C, sự cố SC-SCMT-2026-01145), không có cảnh báo bỏ đo nào cho ngày 15/12 và sáng 16/12. BA yêu cầu có cảnh báo khi quá giờ đo mà chưa có bản ghi. Chưa xem được giờ đo cấu hình của từng điểm và job có chạy hay không.

**Q-11. Lưới Dự trù của khoa thiếu cột “Theo định mức” (F18, F30-AC02). Mức: thấp.** Các cột hiện có: Vật tư, ĐVT, SD kỳ trước, Tồn khoa, Dự trù, Chênh %, Giải trình, Duyệt, Lý do điều chỉnh, Thành tiền. BA có trường norm\_qty tự tính từ số ca dự kiến nhân định mức; form có bảng “Số ca dự kiến theo dịch vụ” nhưng kết quả tính không hiện trên dòng vật tư. Chưa thử nhập số ca để xem số có ra ở chỗ khác không.

### Vấn đề dễ dùng

- **Q-05.** Ô chọn liên kết luôn đặt dòng “+ Tạo … mới” lên đầu danh sách, kể cả khi có kết quả khớp đúng: gõ “Khoa Dược” ở ô Khoa thì dòng đầu là “+ Tạo khoa phòng mới ‘Khoa Dược’”; gõ “DTRC-GLU5” ở ô Vật tư thì dòng đầu là “+ Tạo vật tư mới ‘DTRC-GLU5’”. Người quen bấm Enter hoặc bấm dòng đầu sẽ tạo trùng danh mục. Nên đưa kết quả khớp lên trước và chỉ hiện dòng tạo mới khi không có kết quả, với người có quyền tạo.
- **Q-06.** Dự trù của khoa: thêm một dòng vật tư rồi Lưu thì SD kỳ trước và Tồn khoa vẫn 0, Chênh % hiện 100. Phải bấm “Cập nhật số liệu tham chiếu” mới ra 6, 143 và 66,7. Nên tự lấy số ngay khi chọn vật tư.
- **Q-07.** Dự trù của khoa ở trạng thái nháp có nút “Ghi sổ”, bấm vào qua hộp xác nhận rồi mới bị từ chối “Phiếu dự trù được duyệt qua bảng tổng hợp (hoặc duyệt bổ sung)”. Nên ẩn nút này.
- **Q-08.** Số trong thông báo lỗi viết ba kiểu khác nhau và khác với lưới: “30.0%” và “66.7%” (dự trù), “(2,000,000)” (gói thầu), “5.000.000,00” (đề nghị thanh toán), trong khi lưới hiện “66,7” và “2.000.000”.
- **Q-09.** Phiếu kiểm kê còn chữ tiếng Anh và ký hiệu nội bộ: “All Items”, “Reconciled”, “Tổng items”, “Items lệch”, “Reload”, cột “ICS”, “L2”, “L3”. Dòng tóm tắt ghi “Đã L2: 0 · L3: 3” trong khi cột SL đếm L3 của cả ba dòng đều là 0, có vẻ giá trị mặc định 0 bị tính là đã đếm.
- **Q-10.** Form Gói thầu: chọn vật tư xong ĐVT và Thành tiền vẫn trống cho tới khi Lưu; ô chọn Kế hoạch chỉ hiện mã (SC-KHLCNT-2026-1408), không hiện tên; các trường bắt buộc Hình thức lựa chọn, Loại hợp đồng và Nguồn vốn (ở kế hoạch) có sẵn giá trị mặc định nên dễ lưu nhầm mà không chọn.

### Đạt

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| F18-AC02 | Tài khoản thử lập dự trù Bổ sung cho Khoa Dược, DTRC-GLU5 dự trù 10 so với kỳ trước 6, không giải trình, bấm “Trưởng khoa duyệt và gửi phòng VT” | Bị chặn: “Vượt kỳ trước trên 30.0% phải giải trình: DTRC-GLU5 (66.7%)” |
| F18 phiếu nháp không có dòng (V-05) | Mở SC-DTK-2026-01105 | Đã có lời giải thích vì sao phiếu chưa có dòng và cách thêm |
| F26-AC01 | Tài khoản thử mở SC-ICS-2026-01163 đang đếm | Ghi “Đếm mù — mở khi chốt đếm”, lưới không có cột tồn sổ |
| F25-AC01 (mức giao diện) | Chọn Tủ lạnh vắc xin 01 (2–8 °C), nhập 9,5, chưa nhập hành động | Hiện “Ngoài ngưỡng 2–8 °C — bắt buộc ghi hành động”, nút Ghi bị khóa. Không bấm ghi nên chưa kiểm phần cảnh báo và sự cố |
| F14-AC01 | Kế hoạch 1.000.000, lưu gói có phần lô 100 × 20.000 | Bị chặn: “Tổng giá các gói (2,000,000) vượt giá trị kế hoạch SC-KHLCNT-2026-1408 (1,000,000)” |
| F02-BR01 trên kế hoạch LCNT | Administrator trình SC-KHLCNT-2026-1408 rồi mở lại | Không có nút Duyệt, ghi “Người lập không được tự duyệt chứng từ của mình” |
| Từ chối trong F03 | Tài khoản thử bấm Từ chối | Bắt nhập lý do; chứng từ chuyển “Bị từ chối”, có nút “Trình lại” |
| F16-AC02 | Mở hợp đồng khung đã ghi sổ SC-FC-2026-00728 | Bảng dòng hợp đồng chỉ đọc, có nút “Lập phụ lục” |

Ghi nhận thêm: trên Kế hoạch LCNT, người duyệt thấy nhãn “Chờ duyệt” và không có nút Lưu, Xóa nháp. Đây là cách hiển thị đúng; P-03 (nhãn “Nháp” kèm nút Lưu, Xóa nháp) vẫn còn ở Đề nghị thanh toán, Yêu cầu chuyển kho và Dự trù của khoa. Màn hình Nhiệt độ, độ ẩm kho gọn và dễ hiểu, nên giữ.

### Dữ liệu thử của vòng này

- SC-DTK-2026-01407 (dự trù Bổ sung Khoa Dược): bản nháp, đã xóa.
- SC-KHLCNT-2026-1408 “TEST UX - KHLCNT thử nghiệm (xóa được)”: đang Bị từ chối, không xóa được từ giao diện (Q-03).
- SC-GT-2026-1409 “TEST UX gói 1 (xóa được)”: bản nháp thuộc kế hoạch trên, không xóa được từ giao diện (Q-03).
- Không ghi lần đo nhiệt độ nào, không nhập số đếm vào phiếu kiểm kê.

## Kết quả vòng 6 (16/12/2026, chiều): thay thành viên hội đồng, ký và ghi sổ biên bản kiểm nhập

Ba tài khoản tham gia: Administrator (Chủ tịch), test.nguoilap@sc.local (Thư ký, đã xác nhận từ sáng), test.quanly2@sc.local (tài khoản mới, vai trò Manager, Executive, Council Member; thay cho test.manager@sc.local).

### Vấn đề

**S-01. Thay một thành viên hội đồng phải nhập lại cả hội đồng, và biên bản đang dở không tự theo hội đồng mới (F05-BR05, F21). Mức: trung bình.**

Cách tái hiện:

1. Mở hội đồng đã ghi sổ SC-HD-2026-1404. Chỉ có nút Hủy; không có thao tác lập quyết định sửa đổi từ hội đồng cũ như BA mô tả (“thay đổi bằng Amend”).
2. Tạo hội đồng mới cùng loại Kiểm nhập (SC-HD-2026-1410), nhập lại toàn bộ thông tin, tệp quyết định và ba thành viên, trình duyệt, người khác duyệt.
3. Mở biên bản đang chờ xác nhận BBKN-2026-0001.

Thực tế: hội đồng cũ tự chuyển “Thay thế” (đúng), nhưng biên bản vẫn trỏ hội đồng cũ và giữ thành viên cũ. Phải tự đổi ô Hội đồng kiểm nhập sang hội đồng mới; đổi xong danh sách Thành viên tham dự không nạp lại, phải sửa tay từng dòng. Đề xuất: thêm nút “Lập quyết định thay thế” sao chép từ hội đồng cũ; khi biên bản nháp trỏ tới hội đồng đã bị thay thế thì nhắc và cho nạp lại thành viên, giữ các xác nhận còn hợp lệ.

**S-02. Phiếu trả NCC sinh tự động hiện như một phiếu nhập và mất số lô (F21-AC02). Mức: trung bình.**

Cách tái hiện: sau khi Chủ tịch ký BBKN-2026-0001 (5 chai VTPT-IODINE không đạt), mở chứng từ ở ô “Phiếu trả NCC” là SC-PR-2026-01417.

Thực tế: tiêu đề “Phiếu nhập SC-PR-2026-01417”, nút “Ghi nhập kho”, cột “SL nhận”, nhóm “Thông tin nhập kho”; ô Số lô NCC của dòng để trống dù hàng trả thuộc lô VTPT-IODINE-202702-002. Người dùng dễ hiểu là nhập thêm 5 chai. Đề xuất: tiêu đề và nút theo nghĩa trả hàng (“Phiếu trả NCC”, “Ghi xuất trả”, “SL trả”), điền sẵn số lô và lý do trả từ biên bản. Chưa bấm ghi sổ phiếu này nên chưa biết tồn kho đổi theo chiều nào.

**S-03. Biên bản sau khi ghi sổ hiện tên trường kỹ thuật. Mức: thấp.** Mở BBKN-2026-0001 ở trạng thái Đã ghi sổ thấy: “naming series: BBKN-.YYYY.-.####”, “min members required: 3”, cột “SUBSTITUTE FOR” và “CONFIRMED ON”, Nhà cung cấp hiện mã SC-SUP-00672. Bản in PF-06 thì đúng và đủ.

**S-04. Chủ tịch ký là ghi sổ luôn nhưng hộp thoại không báo trước. Mức: thấp.** Hộp “Xác nhận và ký biên bản (Chủ tịch)” chỉ hỏi Ý kiến (Đồng ý hoặc Bảo lưu). Bấm Xác nhận xong biên bản chuyển Đã ghi sổ, sinh hai phiếu kho và một phiếu trả NCC. Nên ghi rõ trong hộp thoại: ký xong sẽ ghi sổ, bao nhiêu vào kho khả dụng, bao nhiêu vào biệt trữ.

Ghi nhận thêm: dòng VTPT-COND-70 có “Đủ chứng từ: Không” và bản in ghi MSDS, COA “chưa có” nhưng vẫn kết luận Đạt và vào kho khả dụng. Điều này khớp với công tắc chặn chứng từ đang tắt trong Cấu hình (xem mục F20 ở vòng 1), không phải lỗi mới. Tài khoản mới tạo có Phạm vi “Chưa gán” cho tới khi quản trị mở hộp Phạm vi và lưu; nên cho chọn phạm vi ngay trong form tạo.

### Đạt

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| F05-BR05 | Mở hội đồng đã ghi sổ SC-HD-2026-1404 | Không sửa được thành viên |
| F05-BR02 | Lưu hội đồng kiểm nhập thiếu chức danh | Cảnh báo, không chặn: “thiếu chức danh theo TT 22/2011 Điều 15: Trưởng phòng TCKT, Thống kê” |
| F05 luồng (3) | Duyệt hội đồng mới cùng loại, cùng phạm vi | Hội đồng cũ tự chuyển trạng thái “Thay thế” |
| F02-BR01 trên hội đồng | Administrator lập và trình SC-HD-2026-1410 | Ghi “Người lập không được tự duyệt chứng từ của mình”; test.quanly2 duyệt được |
| F21-E1 | Trên biên bản, đổi dòng 3 sang test.quanly2 và điền “Thay cho” = test.manager khi test.quanly2 chưa thuộc hội đồng | Bị chặn: “test.quanly2@sc.local không thuộc hội đồng SC-HD-2026-1404” |
| F21-E2 | test.quanly2 chọn “Bảo lưu ý kiến”, để trống nội dung rồi bấm Xác nhận | Bị chặn: “Ghi nội dung ý kiến bảo lưu”; nhập nội dung thì xác nhận được, ý kiến lưu trên dòng thành viên |
| F21-AC01 | Mở biên bản bằng Chủ tịch khi mới 1/3 và khi đã 2/3 thành viên khác xác nhận | Nút “Xác nhận và ký biên bản (Chủ tịch)” chỉ xuất hiện khi hai thành viên còn lại đã xác nhận |
| F21-AC02 | Chủ tịch ký; dòng 1 đạt 10, dòng 2 không đạt 5 | 10 chai VTPT-COND-70 lô 202812-002 ở Kho Khoa Dược, trạng thái Đạt; 5 chai VTPT-IODINE lô 202702-002 ở “Kho Khoa Dược - Biệt trữ”, Không đạt; có nháp phiếu trả NCC 5 chai |
| F21-AC04 | In PF-06 | Đủ họ tên, chức danh, vai trò, ngày xác nhận của ba thành viên và dòng “Ý kiến bảo lưu” |

### Đã thấy sửa so với vòng trước

- T-06: danh sách vai trò đã có Chief Accountant (Kế toán trưởng), Tender Officer, Council Member, Chemical Safety. Có thêm tài khoản ketoan.truong@bv.local. Chưa thử lại P-02 (bậc duyệt Kế toán trưởng trên Đề nghị thanh toán).
- R-04: lô VTPT-COND-70-202812-002 ở Kho Khoa Dược chỉ còn nhãn “Đạt”, không còn nhãn “Biệt trữ” trên mọi dòng của lô.

### Dữ liệu thử của vòng này

- Tài khoản mới test.quanly2@sc.local (vai trò Manager, Executive, Council Member; phạm vi mọi kho, mọi khoa).
- Hội đồng SC-HD-2026-1410 “HĐ kiểm nhập thử UX 2” đang Hiệu lực; SC-HD-2026-1404 chuyển Thay thế.
- BBKN-2026-0001 đã ký và ghi sổ; phiếu kho phát sinh SC-SE-2026-01411 và SC-SE-2026-01414.
- Tồn kho thay đổi: 10 chai VTPT-COND-70 vào Kho Khoa Dược (khả dụng), 5 chai VTPT-IODINE vào Kho Khoa Dược - Biệt trữ.
- SC-PR-2026-01417: nháp phiếu trả NCC, để nguyên.

## Kết quả vòng 7 (16/12/2026, 14:20–14:35): hủy vật tư, cấp phát, gộp yêu cầu vật tư

Thử bằng Administrator, cửa sổ rộng khoảng 1.100 px. Không lưu chứng từ nào trong vòng này.

### Vấn đề

**V7-01. Gộp yêu cầu vật tư gợi ý NCC và hợp đồng mà bước tạo PO từ chối (F19-AC01). Mức: cao.**

Cách tái hiện:

1. Vào Dự trù & gọi hàng, mở “Gộp yêu cầu vật tư” (`/supplycore/po-consolidation`).
2. Tick bốn dòng đầu: DTRC-GLU5, DTRC-NACL09 (SC-MR-2026-00729), DTRC-RL và VTPT-COND-70 (SC-MR-2026-00730). Cột NCC đã điền sẵn B. Braun Vietnam cho ba dòng đầu (HĐ gợi ý SC-FC-2026-00809) và Công ty CP Traphaco cho dòng thứ tư (SC-FC-2026-00727). Dòng tóm tắt ghi “Đã chọn 4 dòng → sẽ tạo 2 đơn hàng”.
3. Bấm “Tạo PO”.

Thực tế: không đơn nào được tạo. Thông báo “Chưa lưu được” gồm: ba dòng ghi chú đơn giá lấy theo hợp đồng (38.000, 30.000, 35.000 thay cho giá đã nhập); “Vật tư ngoài nhóm hàng NCC SC-SUP-00677 được phép cung cấp: DTRC-GLU5 (Glucose), DTRC-NACL09 (Nước muối sinh lý), DTRC-RL (Ringer Lactate)”; và “Vật tư VTPT-COND-70: hợp đồng HD-2026-TPC-002 còn 90, đặt 150”.

Ba điểm cần sửa:

- Màn hình gợi ý một NCC và hợp đồng mà chính quy tắc của PO không cho đặt (NCC không được phép cung cấp nhóm hàng đó). Hoặc dữ liệu hợp đồng SC-FC-2026-00809 đã được duyệt sai với nhóm hàng của NCC, hoặc phần gợi ý chưa kiểm tra điều kiện này. Nên kiểm tra ngay khi gợi ý và đánh dấu dòng không đặt được.
- Cột “Đặt lần này” mặc định 150 trong khi hợp đồng chỉ còn 90, và màn hình không hiện số còn lại của hợp đồng. Nên hiện số còn lại và mặc định bằng số nhỏ hơn.
- Một đơn lỗi làm cả hai đơn không tạo được. Thông báo dồn ghi chú và lỗi chặn vào một khối, các dòng dính liền nhau (“…đã nhậpDòng 2…”), dùng mã NCC thay cho tên, và hiện ở góc màn hình rồi tự tắt.

**V7-02. Ô chọn kho đưa ra cả kho con không dùng được. Mức: thấp.** Ô “Kho cấp” của Yêu cầu cấp phát liệt kê Kho Khoa Dược - Biệt trữ, - Chờ hủy, - Chờ kiểm nhập, - Đang chuyển; chọn kho Biệt trữ thì tới lúc Lưu mới bị chặn. Bộ lọc “Kho nhận” của Gộp yêu cầu vật tư có hơn 40 lựa chọn vì gồm mọi kho con. Nên ẩn các kho con này ở những ô chỉ nhận kho dùng được.

**V7-03. Bấm lần đầu vào thẻ trong nhóm “Màn hình chức năng” không mở trang. Mức: trung bình, cần dev kiểm tra.** Ở ba trang phân hệ (Thanh toán & công nợ, Kho, Dự trù & gọi hàng), lần bấm đầu tiên vào thẻ “Lịch thanh toán”, “Nhiệt độ, độ ẩm kho”, “Hủy vật tư: đề xuất, giá trị hủy”, “Gộp yêu cầu vật tư” đều không chuyển trang; bấm lại lần hai thì mở. Bốn trên bốn lần thử đều như vậy, nhưng các lần bấm do công cụ tự động thực hiện nên cần một người bấm tay để xác nhận.

**V7-04. Form Đề nghị hủy không chỉ cách đưa hàng vào kho Chờ hủy. Mức: thấp.** Lập đề nghị bằng tay cho lô chưa nằm ở kho Chờ hủy thì bị chặn đúng quy tắc, nhưng thông báo không nói phải làm gì tiếp (lập từ danh sách Đề xuất hủy hay dùng Phiếu đổi trạng thái lô).

### Đạt

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| F24-BR01 | Tạo Đề nghị hủy, Kho Chờ hủy = Kho Khoa Dược - Chờ hủy, dòng VTPT-IODINE lô VTPT-IODINE-202702-002 SL 5 (lô đang ở kho Biệt trữ), Lưu | Bị chặn: “Dòng 1: VTPT-IODINE lô VTPT-IODINE-202702-002 chỉ còn 0 ở Kho Khoa Dược - Chờ hủy” |
| F24-AC01 (xem danh sách) | Mở Hủy vật tư, tab Đề xuất hủy | Có lô bị thu hồi DTRC-RL-202703-002, 200 chai, 3.000.000 ₫. Chưa lập đề nghị từ danh sách vì sẽ chuyển 200 chai dữ liệu mẫu sang kho Chờ hủy |
| F23 (hàng biệt trữ không được dùng) | Tạo Yêu cầu cấp phát, Kho cấp = Kho Khoa Dược - Biệt trữ, VTPT-IODINE SL 1, Lưu | Bị chặn với lời giải thích rõ: “…là kho Biệt trữ: hàng chưa được phép dùng. Đổi trạng thái lô bằng Phiếu đổi trạng thái lô hoặc biên bản kiểm nhập.” |
| F19 xem trước khi gộp | Tick 4 dòng thuộc 2 NCC, 2 đề nghị | Dòng tóm tắt nêu đúng 2 đơn theo NCC và kho nhận, số vật tư mỗi đơn |
| F17-AC01 qua đường gộp | Đặt 150 khi hợp đồng còn 90 | Bị chặn, nêu số còn lại |

### Đính chính

P-09 (vòng 4) sai: nhóm “Thực hiện hủy (sau khi duyệt)” không hiện trên form tạo Đề nghị hủy. Lần trước nhận định dựa trên phần chữ của trang, trong đó có cả trường đang ẩn.

## Kết quả vòng 8 (16/12/2026, 14:35–14:50): tủ trực, quy tắc duyệt

Thử bằng Administrator. Không lưu chứng từ nào.

### Vấn đề

**V8-01. Ô chọn liên kết không chọn được bằng bàn phím. Mức: trung bình.**

Cách tái hiện: mở Tạo Phiếu bù tủ trực (`/supplycore/doc/SC Cabinet Replenishment/new`), bấm vào ô Tủ trực, gõ “Tủ trực Khoa ICU 01”, chờ danh sách gợi ý, bấm phím mũi tên xuống rồi Enter. Lặp lại với ô Kho cấp.

Thực tế: không dòng nào được chọn, ô trở về trống. Phải bấm chuột vào dòng gợi ý. Với form nhập nhiều dòng (PO, dự trù, biên bản) điều này làm chậm người nhập liệu rõ rệt. Đề xuất: mũi tên lên xuống để di chuyển, Enter để chọn, Esc để đóng.

**V8-02. Ô Vật tư trên Phiếu bù tủ trực lập tay không nhận chữ gõ. Mức: trung bình, cần dev kiểm tra.**

Cách tái hiện: trên form ở V8-01, chọn Tủ trực Khoa ICU 01 và Kho Trung chuyển, Hình thức “Tay”, bấm “+ Thêm dòng”, bấm vào ô Vật tư của dòng 1 và gõ “COND”.

Thực tế: ô có con trỏ nhưng không hiện chữ và không mở danh sách gợi ý (ba lần thử). Vì vậy chưa thử được F29-AC02 (cấp vật tư ngoài cơ số vào tủ thì chặn). Các lần gõ do công cụ tự động thực hiện nên cần một người thử tay để xác nhận. Có thể ô này chờ chọn “Cơ số áp dụng” trước; nếu đúng vậy thì cần hiện lời nhắc.

**V8-03. Nhiều danh sách hiện mã kỹ thuật. Mức: thấp.** Bảng Cảnh báo ở trang Báo cáo & cảnh báo có cột LOẠI ghi “inspection\_rejected”, “receipt\_doc\_missing”, “po\_send\_failed”, “low\_stock”. Danh sách Quy tắc duyệt có cột CHỨNG TỪ ghi “SC Transfer Request”, “SC Payment Request”… và vai trò duyệt ghi “SupplyCore Chief Accountant”.

**V8-04. Phiếu bù tủ trực có vài mặc định chưa hợp lý. Mức: thấp.** Phiếu tự sinh SC-BUTU-2026-01198 liệt kê cả hai dòng SL bù bằng 0. Form lập tay để trống ô Ngày bắt buộc (các form khác mặc định hôm nay) và tick sẵn “Đổi lô sắp hết hạn (≤ 60 ngày) cùng lần bù”.

V7-03 (bấm lần đầu vào thẻ “Màn hình chức năng” không mở trang): gặp thêm lần thứ năm với thẻ “Tủ trực tại khoa” trên trang Luân chuyển nội bộ, khi trang đã tải xong hơn 30 giây.

### Đạt

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| F29-AC01 | Mở Tủ trực tại khoa và phiếu bù nháp SC-BUTU-2026-01198 | Cơ số 20, tồn 8 thì SL bù 12; 30 và 25 thì 5; 10 và 2 thì 8 |
| F29 màn hình | Tủ trực tại khoa | Hiện tồn so với cơ số, min–max, nhãn “Dưới tối thiểu”, “Dưới cơ số”, “Đủ cơ số” rõ ràng; nên giữ |

### Đã thấy sửa so với vòng trước

- P-02: quy tắc duyệt Đề nghị thanh toán nay là bậc 1 SupplyCore Chief Accountant (24 giờ), bậc 2 SupplyCore Executive (48 giờ). Chưa chạy lại một đề nghị mới qua quy tắc này.

### Mục BA chưa kiểm tính tới hết vòng 8

| Nhóm | Mục chưa kiểm | Ghi chú |
| --- | --- | --- |
| Danh mục | F06, F07, F08, F09, F10 | Cần tạo hoặc sửa vật tư thử; F10 có đợt rà soát SC-VEN-2026-01216 đang chờ duyệt |
| Nhà cung cấp | F11, F12, F13 | Công tắc chặn theo giấy tờ NCC đang tắt nên F11-AC01 cần bật cấu hình để thử |
| Đấu thầu | F15, F16-AC01, F16-AC03 | Cần nhập kết quả trúng thầu và lập phụ lục |
| Mua hàng | F19-AC02, F19-AC03 | Liên kết xác nhận của NCC; đang vướng V7-01 |
| Kho | F24-AC02 đến AC04, F26-AC02, F26-AC03, F27, F29-AC02, F29-AC03 | Luồng hủy sẽ chuyển 200 chai dữ liệu mẫu; khóa kỳ ảnh hưởng toàn hệ thống |
| Định mức, chi phí | F30, F32 |  |
| Kế toán | F33, F35, F36, F34-AC02 | F33 cần tệp XML hóa đơn mẫu |
| Báo cáo | F38, các báo cáo R-01 đến R-15 |  |
| Mẫu in | Ngoài PF-05 và PF-06 |  |
| Đối chiếu bản demo | Tệp SupplyCore\_demo.html | Chưa so từng màn hình với ứng dụng |

## Kết quả vòng 9 (16/12/2026, 14:40–15:00): hủy vật tư, đổi trạng thái lô

Administrator lập chứng từ; test.quanly2@sc.local duyệt. Trong lúc thử quyền, test.quanly2 được hạ tạm xuống chỉ còn vai trò Storekeeper rồi trả lại như cũ.

### Vấn đề

**W-01. Hàng ở Kho Cách ly QC không hủy được và không đổi được trạng thái (F23, F24-AC01). Mức: cao.**

Cách tái hiện A: vào Kho, mở “Hủy vật tư: đề xuất, giá trị hủy”, tick lô bị thu hồi DTRC-RL-202703-002 (200 chai, Kho Cách ly QC), bấm “Lập đề nghị hủy (1 lô · 3.000.000 ₫)”. Thực tế: báo “Kho None chưa có kho Chờ hủy”, không tạo được đề nghị.

Cách tái hiện B: Tạo Phiếu đổi trạng thái lô, Lô = VTPT-COND-70-202703-001, Kho đang chứa = Kho Cách ly QC, Sang trạng thái = Khả dụng, Lưu. Thực tế: báo “Chưa có kho Bình thường cho None”.

Nguyên nhân có vẻ là Kho Cách ly QC là kho biệt trữ đứng riêng, không gắn kho chính, nên hệ thống không tìm được kho Chờ hủy hay kho Bình thường tương ứng. Hệ quả: toàn bộ hàng đang nằm ở kho này bị kẹt, kể cả lô thu hồi duy nhất trong danh sách đề xuất hủy. Cần sửa dữ liệu kho (gắn kho chính) hoặc cho chọn kho đích, và thay chữ “None” bằng tên kho cùng hướng dẫn xử lý. Ngoài ra lô VTPT-COND-70-202712-001 ở kho này có trạng thái lô là Khả dụng dù nằm trong kho biệt trữ (báo “Không được chuyển Khả dụng → Khả dụng”).

**W-02. Đề nghị hủy theo hình thức Trả NCC ghi “Đã hủy” khi hàng chưa rời kho, và sinh phiếu trả trùng (F24-E1). Mức: trung bình.**

Cách tái hiện: chuyển lô không đạt VTPT-IODINE-202702-002 (5 chai) sang Chờ hủy bằng SC-DTL-2026-01419; lập Đề nghị hủy BBH-2026-0001, Lý do Kém chất lượng, Hình thức Trả NCC; trình duyệt, người khác duyệt, ATHC xác nhận, Ghi sổ.

Thực tế: trạng thái chứng từ là “Đã hủy”, Tổng tiền ghi 0 (dòng chi tiết 225.000), không có phiếu xuất; Tồn kho vẫn còn 5 chai ở Kho Khoa Dược - Chờ hủy, nhãn “Chờ hủy”. Hệ thống sinh thêm nháp phiếu trả SC-PR-2026-01423 trong khi biên bản kiểm nhập đã sinh nháp SC-PR-2026-01417 cho cùng 5 chai; nháp cũ trỏ tới kho Biệt trữ nơi hàng không còn. Đề xuất: với Trả NCC thì trạng thái nên là “Chờ trả NCC” cho tới khi phiếu trả ghi sổ; dùng lại hoặc hủy nháp phiếu trả đã có.

**W-03. Phiếu đổi trạng thái lô không có bước duyệt riêng (F23, bảng “Ai duyệt”). Mức: trung bình, cần dev xác nhận.** Administrator lập SC-DTL-2026-01419 (Biệt trữ sang Chờ hủy) rồi tự Ghi sổ ngay; form không có khung Phê duyệt hay nút Trình duyệt. BA yêu cầu Trưởng phòng VT duyệt chuyển này và QC duyệt các chuyển khác. Chưa thử được với tài khoản chỉ có vai trò Thủ kho trên một chuyển hợp lệ vì vướng W-01, nên chưa biết máy chủ có kiểm vai trò khi ghi sổ hay không. Sau khi ghi sổ, ô Số lượng hiện 0 dù đã chuyển cả 5 chai.

**W-04. Nút hiện cho người không có quyền. Mức: thấp.** test.quanly2 (không có vai trò An toàn hóa chất) vẫn thấy nút “ATHC xác nhận” trên BBH-2026-0001; bấm vào mới bị từ chối. Người duyệt cũng thấy nút “Xóa nháp” trên đề nghị đã duyệt.

### Đạt

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| F24-E3 | Đề nghị hủy VTPT-IODINE (hóa chất nguy hiểm), Hình thức Tiêu hủy tại chỗ, Lưu | Bị chặn: “Hóa chất nguy hiểm không tiêu hủy tại chỗ khi chưa có giấy phép” |
| F24-AC04 | Ghi sổ BBH-2026-0001 khi chưa có ATHC xác nhận | Bị chặn: “Hủy hóa chất cần cán bộ an toàn hóa chất xác nhận” |
| Quyền ATHC | test.quanly2 bấm “ATHC xác nhận” | Bị từ chối: “Chỉ cán bộ an toàn hóa chất xác nhận” |
| F02-BR01 trên đề nghị hủy | Administrator lập và trình, test.quanly2 duyệt | Người lập không có nút Duyệt; duyệt xong hiện “Đã duyệt — chờ ghi sổ” |
| F23 chuyển trạng thái không hợp lệ | Tài khoản chỉ có vai trò Thủ kho chuyển lô Chờ hủy sang Khả dụng | Bị chặn: “Không được chuyển Chờ hủy → Khả dụng” |
| F23 chuyển Biệt trữ sang Chờ hủy | SC-DTL-2026-01419 | Hàng chuyển sang Kho Khoa Dược - Chờ hủy bằng SC-SE-2026-01420, nhãn lô đổi thành Chờ hủy |

### Đã thấy sửa so với vòng trước

- S-02 (một phần): phiếu trả NCC nay có tiêu đề “Phiếu trả NCC” và nút “Ghi xuất trả NCC”. Tiêu đề tab trình duyệt vẫn là “Phiếu nhập” và ô Số lô NCC vẫn trống.

### Dữ liệu thử của vòng này

- SC-DTL-2026-01419 (đã ghi sổ) và phiếu kho SC-SE-2026-01420: 5 chai VTPT-IODINE lô 202702-002 chuyển từ Kho Khoa Dược - Biệt trữ sang Kho Khoa Dược - Chờ hủy.
- BBH-2026-0001 (đã ghi sổ, trạng thái Đã hủy); nháp phiếu trả NCC SC-PR-2026-01423 để nguyên.
- Vai trò của test.quanly2@sc.local đã trả về Manager, Executive, Council Member.

## Kết quả vòng 10 (16/12/2026, 15:00–15:17): khóa kỳ kho, chặn theo giấy tờ NCC

Administrator lập chứng từ và đổi cấu hình; test.quanly2@sc.local duyệt đơn mua. Tài liệu đối chiếu: đặc tả F01–F38 bản 14/12/2026, mục F11 và F27.

### Vấn đề

**V10-01. Lệnh chặn theo giấy tờ NCC chỉ hiện sau khi đã duyệt, và đơn bị chặn không có lối ra (F11-AC01, F11-E1). Mức: trung bình.**

Cách tái hiện:

1. Cấu hình hệ thống, tab Mua sắm: bật “Bắt buộc hồ sơ NCC khi đặt hàng”, Lưu.
2. Administrator tạo Đơn mua hàng từ hợp đồng SC-FC-2026-00804 (Công ty CP Traphaco, đang thiếu hai giấy tờ bắt buộc), SL 1 cho mỗi dòng, Lưu, Trình duyệt.
3. test.quanly2 mở đơn, bấm Duyệt.
4. Mở lại đơn bằng cả hai tài khoản.

Thực tế: bước 2 lưu và trình duyệt được, không có cảnh báo nào về giấy tờ NCC. Người duyệt cũng không thấy cảnh báo trước khi duyệt. Duyệt xong mới hiện “Đã duyệt nhưng chưa submit được: NCC SC-SUP-00672 thiếu hoặc hết hạn giấy tờ bắt buộc: Công bố đủ điều kiện mua bán TBYT, Giấy chứng nhận đăng ký doanh nghiệp. Sửa lỗi rồi bấm Submit.” Đơn SC-PO-2026-01425 nằm ở “Đã duyệt — chờ ghi sổ”; cả người lập và người duyệt chỉ có nút “Submit kích hoạt”, không có Từ chối, Xóa hay Hủy. Đơn chỉ đi tiếp được khi NCC bổ sung giấy tờ hoặc quản trị tắt công tắc.

Đề xuất: kiểm tra giấy tờ NCC ngay khi chọn NCC và khi Lưu, Trình duyệt (chặn hoặc cảnh báo theo công tắc); hiện cảnh báo này trong khung Phê duyệt cho người duyệt; đơn đã duyệt mà chưa phát hành được phải có nút trả về người lập hoặc hủy.

**V10-02. Đơn mua đã duyệt hiện lời nhắc của hợp đồng, một thao tác mang bốn tên. Mức: trung bình.** Trên SC-PO-2026-01425 sau khi duyệt có khung “Hợp đồng đã được duyệt — đã khoá sửa. HĐ đã qua đủ 3-tier (Kế toán → Quản lý → Lãnh đạo). Bấm Submit kích hoạt để kích hoạt, hoặc Từ chối để gửi lại Kế toán điều chỉnh.” Đây là đơn mua, chỉ qua một bậc Quản lý, và không có nút Từ chối. Cùng một bước được gọi là “Submit kích hoạt” (nút), “chờ ghi sổ” (nhãn đầu trang), “chờ kích hoạt” (thẻ trong đơn) và “Phát hành đơn” (hộp xác nhận). Khối “Quy trình phê duyệt” còn liệt kê bước “Lãnh đạo duyệt” cho đơn 70.000 ₫, dưới ngưỡng 50 triệu. Thông báo chặn dùng mã SC-SUP-00672 thay cho tên NCC. Đề xuất: dùng một tên “Phát hành đơn” ở mọi chỗ, viết lại khung nhắc cho đúng đơn mua, chỉ hiện các bước duyệt mà đơn thực sự phải qua.

**V10-03. Mở lại kỳ không ghi lại ai mở và mở lúc nào (F27-E1). Mức: trung bình.** Sau khi mở lại KY-2026-1424 lúc 15:04, chứng từ chỉ có Người khóa, Lúc khóa và Lý do mở lại. Lịch sử sửa vẫn một dòng duy nhất của lúc khóa 15:02. BA yêu cầu mở lại phải ghi log. Đề xuất: thêm Người mở lại, Lúc mở lại, và ghi mỗi lần khóa lại, mở lại thành một dòng lịch sử.

**V10-04. Form Khóa kỳ kho còn thiếu vài chỗ dẫn người dùng. Mức: thấp.**

- Chọn Loại kỳ “Tháng” không tự điền Từ ngày, Đến ngày; người dùng gõ tay cả hai.
- Bản nháp đã hiện các ô Người khóa, Lúc khóa, Lý do mở lại, là các ô hệ thống tự điền.
- Hộp xác nhận dùng câu chung “Sau bước này chứng từ có hiệu lực và không sửa được”, không nói sẽ khóa kỳ nào, bao nhiêu kho, và mọi chứng từ trong kỳ sẽ bị chặn.
- Khi để trống kho (nghĩa là mọi kho), chứng từ đã khóa ghi “Kho (0) — Chưa có dòng nào”. Nên ghi “Tất cả kho”.

**V10-05. Giá trị tồn cuối âm khi số lượng tồn bằng 0 (F27-BR02). Mức: trung bình, cần dev kiểm tra.** Báo cáo R-02 kỳ 01/12–16/12/2026, dòng VTTH-GAUZE-5 tại Kho Khoa Dược: nhập chuyển 50, cấp phát 2, xuất khác 48, tồn cuối 0, giá trị cuối −24.000 ₫. Các dòng còn lại không có giá trị âm. Có vẻ phần xuất được tính theo một đơn giá khác đơn giá nhập chuyển.

**V10-06. Thông báo “Chưa lưu được” trên Phiếu nhập trộn cảnh báo với lỗi chặn. Mức: thấp.** Lưu phiếu nhập không có đơn mua cho Traphaco: một khung đỏ gồm lời nhắc “PR chưa có PO tham chiếu… (PO ↔ GR ↔ Invoice)… trước khi submit”, dòng “Lưu ý: NCC SC-SUP-00672 đang thiếu hoặc hết hạn giấy tờ” và “Error: Data missing in table: Items”. Người dùng không biết dòng nào đang chặn. Lời nhắc bảo nhập “Lý do không có PO” nhưng form lúc tạo không thấy ô này. Ô trên form tên “Kho đến”, lỗi lại ghi “Kho đích”.

**V10-07. Cảnh báo gửi email đơn thất bại vẫn mở sau khi đơn đã hủy. Mức: thấp.** Cảnh báo Nghiêm trọng “Gửi email đơn SC-PO-2026-01425 cho NCC thất bại” còn ở trạng thái Đang mở dù đơn đã hủy lúc 15:15. Liên quan B-06 (cảnh báo không tự đóng).

**V10-08. Dữ liệu giấy tờ NCC mẫu không hợp lệ. Mức: thấp, cần dev kiểm tra.** NCC SC-SUP-00672 có giấy “Công bố đủ điều kiện mua bán TBYT” ngày cấp 15/12/2026, hết hạn 30/11/2026 (hết hạn trước ngày cấp), và cả ba giấy tờ không có tệp dù cột Tệp bắt buộc. BA yêu cầu ngày hết hạn sau ngày cấp và bắt buộc tệp đính kèm. Vòng 11 đã thử nhập tay: form chặn cả ngày hết hạn trước ngày cấp lẫn thiếu tệp, nên lỗi nằm ở dữ liệu mẫu.

Ghi nhận thêm ở Thẻ kho R-01: cột Diễn giải còn chữ “Transfer Request SC-TR-…”, và phiếu nhận hàng chuyển kho SC-SE-2026-01179 ghi diễn giải “Đổi trạng thái lô”.

### Đạt

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| F27-AC01 | Khóa kỳ 01/11–30/11/2026 (KY-2026-1424), tạo Phiếu nhập ngày 30/11/2026, Lưu | Bị chặn: “Kỳ 01/11/2026 – 30/11/2026 đã khóa (KY-2026-1424) — không ghi, sửa, hủy chứng từ ngày 30/11/2026. Ghi chứng từ điều chỉnh vào kỳ hiện tại hoặc đề nghị kế toán trưởng mở lại kỳ.” |
| F27-E1 | Bấm “Mở lại kỳ”, để trống lý do; rồi nhập lý do | Để trống bị từ chối: “Vui lòng nhập Lý do mở lại”. Có lý do thì trạng thái thành Mở lại, hiện nút “Khóa lại kỳ”; lưu phiếu nhập ngày 30/11 không còn bị chặn vì kỳ |
| F27-AC02 | Chạy R-02 cho 01/11–30/11 và 01/12–16/12/2026 | Tồn cuối tháng 11 bằng tồn đầu tháng 12 ở mọi dòng vật tư-kho; tổng giá trị 50.000.000 ₫ ở cả hai. Cả 51 dòng tháng 12 đều khớp đầu + nhập − xuất = cuối |
| F27-AC03 | Chạy R-01 cho lô DTRC-RL-202806-002, 01/01–16/12/2026 | Nhập 170, xuất 75, tồn cuối 95. Tồn kho của lô: 65 + 25 + 4 + 1 = 95 |
| F11-AC01 | Bật công tắc, test.quanly2 duyệt SC-PO-2026-01425 rồi bấm Phát hành đơn | Không phát hành được, thông báo nêu đúng hai giấy tờ thiếu (xem V10-01 về thời điểm chặn) |
| F11-E4 | Tắt công tắc, Administrator bấm Phát hành đơn | Phát hành được, kèm cảnh báo vàng nêu hai giấy tờ thiếu |
| F11-E1 (cảnh báo khi nhận hàng) | Lưu Phiếu nhập cho Traphaco | Có dòng “Lưu ý: NCC … đang thiếu hoặc hết hạn giấy tờ” kèm tên giấy tờ |

### Đã thấy sửa so với vòng trước

- Q-05: ô chọn NCC đưa kết quả khớp lên trước, dòng “+ Tạo nhà cung cấp mới” nằm dưới.
- V7-02 trên Đơn mua hàng: ô Kho nhận chỉ còn kho chính, không liệt kê kho con Biệt trữ, Chờ hủy.
- Đơn mua hàng hiển thị đúng cho người duyệt: nhãn “Chờ duyệt”, không có nút Lưu, Xóa nháp. P-03 chưa kiểm lại trên Đề nghị thanh toán, Yêu cầu chuyển kho và Dự trù của khoa.
- V-02 (dữ liệu): email của Traphaco nay là địa chỉ `.example`, không còn giống địa chỉ thật.
- U-03: đơn đã phát hành ghi “Đã duyệt — chưa gửi NCC”.
- U-10: hộp Hủy đơn nêu “Trả 2 đơn vị về hợp đồng SC-FC-2026-00804” và bắt nhập lý do.

### Dữ liệu thử của vòng này

- KY-2026-1424: khóa lúc 15:02, mở lại lúc 15:04, đang ở trạng thái Mở lại nên không chặn chứng từ nào. Chưa hủy.
- Công tắc “Bắt buộc hồ sơ NCC khi đặt hàng”: bật lúc 15:08, tắt lại lúc 15:14; tải lại trang Cấu hình xác nhận đang Tắt.
- SC-PO-2026-01425 (70.000 ₫): lập, duyệt, phát hành rồi hủy. Email gửi NCC thất bại nên không có thư nào ra ngoài; còn một cảnh báo đang mở (V10-07).
- Không lưu phiếu nhập nào.

### Chưa kiểm trong F11 và F27

- F11-AC02 (cảnh báo giấy tờ sắp hết hạn, không tạo trùng), F11-AC03 (người tạo giấy tờ không tự xác minh), F11-AC04 (đổi tài khoản ngân hàng thì chặn đề nghị thanh toán).
- F27: sửa và hủy chứng từ cũ trong kỳ đã khóa, khóa kỳ với bút toán kế toán (BR04), quyền khóa kỳ của tài khoản không phải Kế toán trưởng, mẫu in PF-07 và PF-17.
- Các nhóm khác giữ nguyên như bảng cuối mục “Kết quả vòng 8”.

## Kết quả vòng 11 (16/12/2026, 15:21–15:36): giấy tờ NCC, duyệt NCC mới, đánh giá NCC

Thử bằng Administrator trên một NCC thử (SC-SUP-01427, đã xóa sau khi thử). Tài liệu đối chiếu: đặc tả F01–F38 bản 14/12/2026, mục F11, F12, F13. Vì chỉ dùng Administrator, V11-01 và V11-02 cần thử lại bằng tài khoản Mua hàng để loại trừ khả năng quản trị được miễn; BA không cho ngoại lệ mặc định nào.

### Lỗi lệch BA

**V11-01. NCC vừa tạo đã ở trạng thái “Đã duyệt”, không qua thẩm định (F12 luồng chính, F12-AC01, F12-BR01). Mức: cao.**

Cách tái hiện:

1. Nhà cung cấp, bấm “Tạo nhà cung cấp”, nhập Tên, Mã số thuế, Email, Điện thoại, Địa chỉ, Lưu.
2. Xem khối “Phê duyệt NCC” trên bản ghi vừa lưu.
3. Mở Tạo Đơn mua hàng, gõ tên NCC đó vào ô NCC.

Thực tế: Trạng thái NCC = “Đã duyệt”, Ngày duyệt = hôm nay, Ngày đánh giá lại = +12 tháng, trong khi Hồ sơ thẩm định trống và Tình trạng hồ sơ = “Thiếu”. NCC hiện ngay trong ô chọn NCC của đơn mua. Ô chọn này còn có dòng “+ Tạo nhà cung cấp mới”, nên người lập đơn tạo được một NCC “Đã duyệt” ngay trong lúc đặt hàng. Chứng từ Thẩm định NCC tồn tại và có quy tắc duyệt đúng, nhưng đứng rời: khi SC-TDNCC-2026-01428 đang Chờ duyệt, NCC vẫn ghi “Đã duyệt”.

Mong đợi theo BA: NCC mới ở trạng thái Đề nghị, chuyển Đang thẩm định khi có chứng từ thẩm định, chỉ thành Đã duyệt khi chứng từ đó được duyệt xong; đơn mua, báo giá, hợp đồng chỉ chọn được NCC Đã duyệt.

**V11-02. Người tải giấy tờ lên tự xác minh được giấy tờ đó (F11-AC03, F11-BR02). Mức: cao.**

Cách tái hiện:

1. Trên form NCC, bảng Giấy tờ: thêm một dòng (loại giấy tờ, số, ngày cấp, hết hạn, tệp PDF), Lưu.
2. Mở “Hồ sơ NCC: xác minh, sắp hết hạn” (`/supplycore/supplier-docs`) bằng chính tài khoản đó, bấm “Xác minh” ở dòng vừa tạo.

Thực tế: báo “Đã xác minh”, dòng giấy tờ chuyển Đã xác minh và “Giấy tờ còn thiếu” của NCC được tính lại. Chính màn hình này ghi ở đầu trang “Người tải giấy tờ lên không tự xác minh được (F11-BR02)”. Mong đợi: hệ thống từ chối.

**V11-03. Tạm ngừng, mở lại NCC và xác minh giấy tờ không để lại lịch sử; mở lại không cần lý do (F12-BR03). Mức: trung bình.** Trên SC-SUP-01427 đã lần lượt xác minh giấy tờ (15:27), Tạm ngừng có lý do (15:28) và Mở lại (15:30). Lịch sử sửa chỉ có một dòng “+ supplier\_documents” lúc 15:26. Hộp “Mở lại NCC” không bắt nhập lý do, không qua bước duyệt, và mở lại xong thì ô Lý do tạm ngừng bị xóa trắng. BA yêu cầu mọi lần chuyển trạng thái ghi log và lý do. Cùng dạng với V10-03: các thao tác bấm từ “Hành động khả dụng” không ghi vào Lịch sử sửa.

**V11-04. Không thấy cảnh báo giấy tờ NCC sắp hết hạn hoặc đã hết hạn (F11-AC02). Mức: trung bình, cần dev xác nhận.** Màn hình Hồ sơ NCC cho thấy giấy “Công bố đủ điều kiện mua bán TBYT” của Imexpharm còn 15 ngày và của Traphaco đã quá hạn 16 ngày, ngưỡng báo trước là 60 ngày. Trung tâm cảnh báo lúc 15:36 có 15 cảnh báo đang mở, không cái nào về giấy tờ NCC. Chưa biết job hằng ngày đã chạy hay chưa.

**V11-05. Tiêu chí Chất lượng trên phiếu đánh giá dùng sai mẫu số (F13). Mức: trung bình.** Phiếu SC-DGNCC-2026-01218 sau khi bấm “Tính lại từ dữ liệu”: tiêu chí Giao đủ số lượng ghi “nhận 215 / đặt 365”, tiêu chí Chất lượng ghi “không đạt 5 / nhận 365” và cho 98,6 điểm. BA tính 1 − SL không đạt / SL nhận, tức 1 − 5/215 = 97,7. Có vẻ tiêu chí Chất lượng đang chia cho số lượng đặt.

### Vấn đề dễ dùng

**V11-06. Thẩm định NCC trình duyệt được khi chưa kiểm gì. Mức: thấp.** SC-TDNCC-2026-01428 có cả 6 dòng checklist ở “Chưa kiểm”, chưa chọn nhóm hàng được phép, hồ sơ giấy tờ còn “Thiếu”, Kiến nghị = “Đề nghị duyệt”; bấm Trình duyệt vẫn qua, không có cảnh báo. Nên nhắc người lập khi còn dòng chưa kiểm hoặc chưa có nhóm hàng. Nhãn phân hệ ở đầu form ghi “HỢP ĐỒNG”.

**V11-07. Các điểm nhỏ trên form NCC và màn hình liên quan. Mức: thấp.**

- Tải một tệp PDF hỏng: dưới ô Tệp hiện nguyên văn “pypdf.errors.PdfReadError: startxref not found”.
- Lưu khi thiếu tệp: báo chung “Thiếu trường bắt buộc. Vui lòng kiểm tra các ô có dấu \* trên form”, không nêu ô Tệp và không tô đỏ. Lỗi ngày cấp, ngày hết hạn báo từng lỗi một và không cuộn tới bảng Giấy tờ ở cuối trang.
- NCC đang “Đã duyệt” nhưng nhãn đầu trang ghi “Nháp” và có nút “Xóa nháp”.
- Còn chữ kỹ thuật: “Blacklist (chặn tạo PO mới)”, “+ supplier\_documents” trong Lịch sử sửa.
- Ở Hồ sơ NCC, nút lọc “Tất cả” chỉ đếm giấy tờ chờ xác minh; giấy đã xác minh biến mất khỏi danh sách. 25 giấy tờ mẫu không có tệp nhưng vẫn có nút Xác minh.
- Phiếu đánh giá nháp chấm sẵn 5/5 cho tiêu chí chấm tay “Phối hợp, hậu mãi”; nên để trống cho tới khi có người chấm.

### Đạt

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| F11, ràng buộc ngày cấp | Nhập ngày cấp 20/12/2026, Lưu | Bị chặn: “Dòng 1: ngày cấp không được sau hôm nay” |
| F11, ràng buộc ngày hết hạn | Ngày cấp 01/12/2026, hết hạn 30/11/2026, Lưu | Bị chặn: “Dòng 1: ngày hết hạn phải sau ngày cấp” |
| F11, tệp bắt buộc | Lưu dòng giấy tờ chưa có tệp | Bị chặn (xem V11-07 về câu báo) |
| F11 luồng chính bước 4 | Xác minh giấy “Giấy chứng nhận đăng ký doanh nghiệp” | “Giấy tờ còn thiếu” của NCC bỏ loại giấy này, còn “Công bố đủ điều kiện mua bán TBYT” |
| F12-E3, F12-BR01 | Tạm ngừng NCC thử, mở Tạo Đơn mua hàng, tìm NCC đó; rồi Mở lại và tìm lại | Khi Tạm ngừng: “Không có kết quả”. Sau khi mở lại: NCC hiện trong danh sách |
| F12, tạm ngừng có lý do | Bấm “Tạm ngừng NCC” | Hộp thoại có ô Lý do đánh dấu bắt buộc; lý do lưu vào NCC. Chưa thử để trống |
| F12 luồng chính bước 3 | Lưu và trình duyệt Thẩm định NCC | Quy tắc “Duyệt NCC”: bậc 1 Quản lý (48 giờ), bậc 2 Giám đốc (72 giờ); người lập không tự duyệt được; hồ sơ giấy tờ F11 tự điền vào chứng từ |
| F13-E1 | Mở Đánh giá nhà cung cấp theo kỳ | 10 phiếu nháp của NCC có dưới 3 phiếu nhận đều ghi “Không đủ dữ liệu”, “Không xếp hạng” |
| F13-AC01 (công thức) | Tính lại phiếu SC-DGNCC-2026-01218 | 4/7 dòng đúng hẹn cho 57,1 điểm; tổng 75,2 xếp hạng B, đúng thang A ≥ 85, B 70–84 |

Màn hình Đánh giá nhà cung cấp ghi rõ trọng số và thang xếp hạng ngay dưới tiêu đề, cột “Số liệu” trên phiếu cho thấy điểm lấy từ đâu; nên giữ.

### Dữ liệu thử của vòng này

- SC-SUP-01427 “TEST UX NCC thử nghiệm (xóa được)” và SC-TDNCC-2026-01428: tạo để thử, đã xóa. Tệp giả GT-TEST-UX-01.pdf đã tải lên máy chủ theo NCC này.
- SC-DGNCC-2026-01218 (phiếu đánh giá nháp của Traphaco, có sẵn từ 15/12): đã bấm “Tính lại từ dữ liệu”. Trước: 2 phiếu nhận, 73,4 điểm, Không đủ dữ liệu. Sau: 3 phiếu nhận, 75,2 điểm, hạng B.
- Không sửa NCC và giấy tờ mẫu nào khác.

### Chưa kiểm trong F11, F12, F13

- F11-AC04 (đổi tài khoản ngân hàng thì chặn đề nghị thanh toán): chưa thử vì phải nhập số tài khoản ngân hàng. Form có ô “Kế toán đã xác nhận tài khoản” và lời nhắc tương ứng.
- F12-AC02 (nhận hàng cho đơn đang mở của NCC tạm ngừng), F12-AC03 (cảnh báo tới ngày đánh giá lại), F12-E1 (tạo nhanh NCC từ kết quả trúng thầu).
- F13-AC02 (phiếu hạng D sinh đề xuất tạm ngừng), F13-E2 (loại trừ dòng có lý do).
- Luồng duyệt hai bậc của Thẩm định NCC chưa chạy tới cuối.

## Kết quả vòng 12 (16/12/2026, 15:52–16:07): danh mục vật tư, mã dùng chung, đề nghị mã mới, VEN

Thử bằng Administrator trên một vật tư thử (TEST-UX-IVD, đã xóa sau khi thử). Tài liệu đối chiếu: đặc tả F01–F38 bản 14/12/2026, phần mục tiêu, luồng, quy tắc và nghiệm thu của F06 đến F10.

### Vấn đề

**V12-01. Vật tư mẫu có BHYT thiếu trường bắt buộc nên không lưu được bất kỳ sửa đổi nào (F07). Mức: trung bình.**

Cách tái hiện: mở vật tư VTTH-GAUZE-5, sửa một ô bất kỳ (đã thử ô hệ số quy đổi), bấm Lưu.

Thực tế: bị chặn với “Còn 2 ô bắt buộc chưa điền: Mã dùng chung, Tên theo danh mục BHYT”. Vật tư này đang tick “Có BHYT” nhưng hai ô đó trống từ dữ liệu mẫu. Người dùng muốn sửa một thông tin không liên quan vẫn phải điền mã BHYT trước. Cần điền dữ liệu mẫu cho đủ; khi nâng cấp ở bệnh viện thật thì cần bước rà soát các vật tư có BHYT thiếu mã, thay vì chặn mọi lần lưu. Chưa kiểm các vật tư mẫu khác.

**V12-02. Lịch sử một đợt rà soát VEN ghi Administrator bỏ qua quy trình duyệt (F02-BR01, F10). Mức: trung bình, cần dev xác nhận.** SC-VEN-2026-01215 (đã áp dụng ngày 15/12) có quy tắc duyệt hai bậc Hội đồng rồi Quản lý, nhưng Lịch sử duyệt ghi “Duyệt — Administrator 15/12/2026 14:42 / Administrator submit — bỏ qua quy trình duyệt”. Cần xác nhận đường bỏ qua này đã được gỡ hay còn; BA không cho ngoại lệ mặc định nào. Trên cùng chứng từ, cột “Dự trữ (ngày)” của các dòng đã xem ghi 0 trong khi vật tư VTTH-GAUZE-5 đã nhận 30 ngày.

**V12-03. Kiểm tra định dạng mã dùng chung chưa nói rõ đang tắt, và báo lỗi bằng biểu thức kỹ thuật. Mức: thấp.**

- Quy tắc mẫu “Mã dùng chung VTYT (mẫu)” đang tắt, nên mã “abc” lưu được. Mô tả của quy tắc có nói rõ điều này, nhưng form vật tư lại ghi “Kiểm tra theo Quy tắc định dạng mã đang bật”. Nên ghi “Chưa bật quy tắc nào, mã chưa được kiểm tra định dạng”.
- Khi bật, lỗi hiện “Mã abc không khớp quy tắc định dạng: Mã dùng chung VTYT (mẫu) (N\\d{2}.\\d{2}.\\d{3}.\\d{4}.\\d{3}.\\d{4})”. Nên hiện dạng dễ đọc “Nxx.xx.xxx.xxxx.xxx.xxxx” lấy từ mô tả.
- Danh sách quy tắc hiện giá trị kỹ thuật “common\_code” ở cột Áp dụng cho.
- Một lần mở quy tắc vừa bật từ danh sách, form hiện ở dạng chỉ đọc với nhãn “Nháp”, không có nút sửa hay tắt. Ngay sau đó ứng dụng báo “Đã có bản cập nhật mới — đang tải lại” và form sửa được bình thường. Cần dev xem đây là trạng thái lúc đang cập nhật hay lỗi hiển thị.

**V12-04. Đề nghị mã vật tư: kết quả kiểm tra trùng khó thấy và khó dùng. Mức: thấp.**

- Bảng “Mã gần giống” nằm cuối một form dài; lưu xong không có thông báo nào dù tìm thấy mã trùng với độ giống cao nhất.
- Độ giống hiện “1” thay cho phần trăm; cột “Khớp theo” ghi “Tên, hãng, model” dù phiếu để trống hãng và model. Ô “Độ giống cao nhất” ghi “Có”.
- Hộp “Dùng mã hiện có” bắt gõ tay mã vật tư, không điền sẵn hay cho chọn từ các mã đã khớp.
- Sau khi đóng phiếu, ô “Mã hiện có” ghi “—” còn mã được chọn nằm ở ô “Mã đã tạo”.
- Phiếu Nháp và phiếu Chờ chuẩn hóa đều có nút “Ghi sổ” cạnh các nút chuyển bước. Chưa bấm thử nên chưa biết nút này có bỏ qua bước hội đồng hay không.

**V12-05. Các điểm nhỏ khác. Mức: thấp.**

- Vật tư có số lưu hành Bị thu hồi vẫn hiện trong ô chọn vật tư của đơn mua như vật tư thường; chỉ tới lúc Lưu mới bị chặn. Nên gắn nhãn “Bị thu hồi” ngay trong danh sách chọn.
- Các ô chọn Loại số lưu hành và Phân loại rủi ro có một dòng trống thừa sau “— Chọn —”.
- Giữa lúc thử, nút xóa trên vật tư đổi từ “Xóa nháp” sang “Xóa” kèm chú thích “Xóa bản ghi (chỉ được khi chưa có chứng từ liên quan)”. Cách gọi mới rõ hơn, nên dùng thống nhất cho các danh mục khác; chưa xem lại form NCC sau thay đổi này.

### Đạt

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| F06-AC03 | Tạo vật tư Loại hàng = Hóa chất IVD, để trống số lưu hành, Lưu | Bị chặn: “Vật tư TEST-UX-IVD (Hóa chất IVD) thiếu thông tin pháp lý: Số lưu hành, Loại số lưu hành, Phân loại rủi ro”; trang cuộn tới ô thiếu và tô đỏ |
| F06 luồng chính bước 3 | Đổi Tình trạng số lưu hành sang Bị thu hồi, Lưu | Bị chặn cho tới khi nhập “Văn bản căn cứ đổi tình trạng” |
| F06-AC01 | Thêm vật tư bị thu hồi vào một đơn mua mới, Lưu | Bị chặn: “Dòng 1 TEST-UX-IVD: số lưu hành TEST-SLH-001 bị thu hồi theo CV-TEST-UX-01/2026” |
| F07-AC01 | Bật quy tắc định dạng, lưu vật tư có Mã dùng chung “abc”; rồi đổi thành N01.02.003.0004.005.0006 | Mã sai bị chặn, thông báo nêu tên quy tắc; mã đúng dạng lưu được |
| F08-BR01 | Lưu vật tư Hóa chất IVD chưa tick quản lý lô | Hệ thống tự bật và báo “bắt buộc quản lý lô và hạn dùng — đã bật Có quản lý lô” |
| F09-AC01 | Lập Đề nghị mã vật tư với tên “Bom tiem 5 ml kim”, Lưu | Bảng Mã gần giống liệt kê VTTH-SYR-5ML “Bơm tiêm 5ml + kim”, độ giống 1 |
| F09 trạng thái, F09-E1 | Bấm “Gửi chuẩn hóa”, rồi “Dùng mã hiện có” với VTTH-SYR-5ML | Phiếu chuyển Chờ chuẩn hóa, rồi đóng ở trạng thái “Dùng mã hiện có” |
| F10-AC01 (dữ liệu có sẵn) | Mở VTTH-GAUZE-5, vật tư được đợt SC-VEN-2026-01215 đổi sang V | Phân loại VEN = V, Dự trữ an toàn = 30 ngày, có liên kết tới đợt rà soát |
| F10-BR01 | Xem ô Phân loại VEN trên form vật tư | Chỉ đọc, ghi “Chỉ đổi qua đợt rà soát VEN” |

Form vật tư chỉ hiện nhóm BHYT, pháp lý, hóa chất khi tick “Có BHYT” hoặc chọn loại hàng tương ứng, nên form gọn với vật tư thường; lỗi thiếu trường cuộn tới đúng ô. Nên giữ.

### Dữ liệu thử của vòng này

- TEST-UX-IVD: vật tư thử, đã xóa.
- Quy tắc “Mã dùng chung VTYT (mẫu)”: bật lúc 15:56, tắt lại khoảng 15:59; danh sách xác nhận đang tắt.
- SC-DNM-2026-01429: đề nghị mã thử, đã đóng ở trạng thái “Dùng mã hiện có” trỏ tới VTTH-SYR-5ML; còn trên hệ thống.
- VTTH-GAUZE-5: có thử sửa hệ số quy đổi nhưng không lưu được (V12-01), không có gì thay đổi.
- Không lưu đơn mua nào. Đợt rà soát SC-VEN-2026-01216 đang chờ duyệt để nguyên.

### Chưa kiểm trong F06 đến F10

- F06-AC02 (cảnh báo giấy phép nhập khẩu sắp hết hạn), F06-E1 và E2 (cảnh báo khi vật tư bị thu hồi còn tồn hoặc đang có đơn).
- F07-AC02, F07-AC03 (xuất danh mục BHYT mẫu 04/DM, API cho HIS).
- F08-AC01, AC02, AC03 (quy đổi nhiều cấp khi nhập, chặn xếp sai điều kiện bảo quản, chặn sửa hệ số khi đã có giao dịch); AC03 đang vướng V12-01.
- F09-AC02 (hội đồng duyệt sinh mã), F09-AC03 (tài khoản Mua hàng tạo vật tư trực tiếp bị từ chối; Administrator tạo trực tiếp được), F09-E2 đến E4.
- F10-AC02, F10-E1, F10-E2 (cảnh báo cho vật tư V).

## Kết quả vòng 13 (16/12/2026, 16:10–16:26): kế toán, chi phí theo khoa, phân tích ABC-VEN

Xem bằng Administrator; không tạo, sửa hay xóa chứng từ nào. Tài liệu đối chiếu: đặc tả F01–F38 bản 14/12/2026, phần luồng, quy tắc và nghiệm thu của F32, F33, F34, F35, F36, F38.

### Vấn đề

**V13-01. Tồn kho hiện tại lệch với tồn tính từ sổ kho (F27-AC03, F27-BR01). Mức: cao.**

Cách tái hiện:

1. Mở Báo cáo tài chính, tab “Tồn kho — giá trị”, bấm Chạy báo cáo.
2. Mở Kho, “Thẻ kho, nhập xuất tồn, sử dụng theo khoa”, tab R-02, kỳ 01/12–16/12/2026, bấm Xem.
3. So tồn cuối của từng vật tư-kho ở R-02 (gộp kho tạm vào kho chính) với số lượng ở bước 1.

Thực tế lúc 16:24: báo cáo Tồn kho — giá trị có 53 dòng, tổng 5.411 đơn vị, 111.665.700 ₫ (khớp số dòng của màn hình Tồn kho). R-02 cho tồn cuối 4.889 đơn vị, 108.208.200 ₫. Hai nguồn lệch nhau ở 18 cặp vật tư-kho, tổng 522 đơn vị và 3.457.500 ₫. Tổng quan lúc 15:00 ghi giá trị tồn 108,2 tr, gần số của R-02, nên trong ứng dụng đang có hai con số giá trị tồn kho.

| Vật tư, kho | Tồn kho hiện tại | Tồn cuối theo R-02 |
| --- | --- | --- |
| VTTH-GAUZE-5, Kho Trung chuyển | 100 | 50 |
| VTTH-SYR-5ML, Kho Trung chuyển | 200 | 100 |
| VTTH-IV-SET, Kho Trung chuyển | 200 | 100 |
| VTTH-GLOVE-S, Kho Trung chuyển | 185 | 85 |
| VTTH-MASK-3PLY, Kho Trung chuyển | 200 | 100 |
| DTRC-RL, Kho Cách ly QC | 251 | 243 |
| VTTH-COTTON, Kho Khoa Dược | 42 | 41 |
| DTRC-GLU5, Kho Khoa Dược | 144 | 143 |

Ở Kho Trung chuyển, R-02 ghi các vật tư này đã xuất chuyển 50 hoặc 100 đơn vị, còn tồn kho hiện tại chưa giảm tương ứng. Có cặp cùng số lượng nhưng khác giá trị (VTTH-IV-SET tại Kho Khoa Dược: 88 đơn vị, 1.056.000 ₫ so với 1.072.000 ₫). Cần dev xác định nguồn nào đúng: phiếu chuyển kho mẫu chưa trừ tồn, hay sổ kho ghi thừa. Ở vòng 10, lô DTRC-RL-202806-002 khớp giữa thẻ kho và tồn kho, nên lệch nằm ở một số lô, không phải toàn bộ.

**V13-02. Không thấy cảnh báo vượt 90% ngân sách khoa (F32-BR03). Mức: trung bình, cần dev xác nhận.** R-05 tháng 12/2026: Khoa Hồi sức tích cực dùng 2.500.000 trên ngân sách 2.700.000, tức 92,6%. Danh sách cảnh báo đang mở lúc 15:36 và bảng cảnh báo gần đây lúc 16:12 không có cảnh báo ngân sách nào. Chưa biết bộ quét 06:00 đã chạy sau khi số này vượt ngưỡng hay chưa.

**V13-03. Đối chiếu công nợ do “Kế toán” duyệt, không phải Kế toán trưởng (F35, F03-BR03). Mức: trung bình.** SC-DCCN-2026-01205 có quy tắc duyệt một bậc “Kế toán · SLA 72 giờ”. BA yêu cầu Kế toán trưởng chấp nhận chênh lệch, và chính màn hình Đối chiếu công nợ ghi “trước khi Kế toán trưởng ký”. Cùng dạng với P-02 đã sửa ở Đề nghị thanh toán.

**V13-04. Chân bảng R-02 có ba con số tổng không khớp nhau. Mức: thấp.** Kỳ 01/12–16/12/2026: dòng tổng ghi “đầu 50.000.000 · nhập 96.030.000 · xuất 37.869.800” (ra 108.160.200) nhưng giá trị cuối ghi 108.184.200, còn cộng các dòng thì được 108.208.200. Mỗi cặp lệch đúng 24.000 ₫, bằng khoản “chênh lệch định giá 24.000 ₫” nay ghi ở dòng VTTH-GAUZE-5 tại Kho Khoa Dược.

**V13-05. Lối vào và chữ hiển thị ở nhóm báo cáo. Mức: thấp.**

- Phân tích ABC-VEN chỉ mở được từ liên kết “Xem ma trận R-14” ở Tổng quan; phân hệ Báo cáo & cảnh báo và Danh mục không có thẻ dẫn tới. Khi đang ở trang này, menu trái lại sáng mục “Dự trù & gọi hàng”.
- Trang báo cáo tài chính có tiêu đề “Báo cáo tài chính M8” và dòng “4 báo cáo nghiệp vụ + drill-down chứng từ”; phải bấm “Chạy báo cáo” mới có số.
- Số phần trăm viết kiểu tiếng Anh và không thống nhất: “26.546” (bảng ABC, không có dấu %), “74.4%”, “92.6%” (R-05). Ô chọn tháng ở R-05 hiện “January 2026”, cột Tháng hiện “2026-12”.
- Màn hình Rà soát danh mục có sáu nhóm lỗi dữ liệu nhưng chưa có nhóm “vật tư có BHYT thiếu mã dùng chung”, là lỗi đang chặn lưu ở V12-01.

### Đạt

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| F33-AC01, F33-AC03 (dữ liệu có sẵn) | Mở Nhận hóa đơn điện tử XML | SC-HDDT-2026-01199 ở “Đã tạo hóa đơn”, gắn hóa đơn mua nháp SC-PI-2026-01200; SC-HDDT-2026-01201 ở “Chênh lệch”, không có hóa đơn mua |
| F35-AC02 | Mở SC-DCCN-2026-01205 (BV 4.125.000, NCC 6.125.000), bấm Trình duyệt khi chưa liệt kê chứng từ gây chênh | Chênh lệch ghi −2.000.000; bị chặn: “Chênh lệch -2.000.000: liệt kê chứng từ gây chênh và giải thích trước khi chốt” |
| F35, số liệu | Tính lại số dư trên cùng biên bản; so với R-08 và Tổng quan | 0 + 16.134.000 − 12.009.000 = 4.125.000; R-08 tổng 12.375.000 = 8.250.000 + 4.125.000, khớp “Công nợ NCC 12,4 tr” ở Tổng quan |
| F36-BR01, BR02, E1 (mức kiểm tra) | Mở phiếu nháp SC-XBT-2026-01350 | Tổng Nợ = Tổng Có = 115.052.200; ô Kiểm tra nêu “Kỳ chưa khóa” và 5 tài khoản chưa được KTT xác nhận ánh xạ. Chưa bấm “Xuất file” nên chưa biết nút có chặn thật hay không |
| F32, R-05 | Chạy R-05 tháng 12/2026 | Tổng 24.950.000 bằng tổng ba khoa; Khoa Nhi 140.000 bằng 4 chai × 35.000 đã chuyển ở vòng 2 |
| F38-AC01 | Tính lại % và % lũy kế cho 12 dòng của SC-ABC-2026-01357, ngưỡng A 80%, B 95% | Cả 12 dòng khớp; A 4 mã, B 3 mã, C 5 mã; tổng 24.335.000 |
| F38-AC02 | Tab R-14, bấm ô A × N | Hiện đúng 2 mã có ABC = A và VEN = N: Dịch truyền Glucose 5% và Povidine iod 10% |

Màn hình Phân tích ABC-VEN (đường Pareto, ma trận bấm được) và Đối chiếu công nợ (số dư hai bên cạnh nhau, tuổi nợ ngay bên dưới) dễ đọc; nên giữ.

### Đã thấy sửa so với vòng trước

- V8-03: cột Loại của bảng cảnh báo ghi tiếng Việt (“Gửi đơn cho NCC thất bại”, “Kiểm nhập không đạt”).
- V10-05 (cách hiển thị): dòng VTTH-GAUZE-5 tại Kho Khoa Dược ở R-02 nay ghi “0 ₫” kèm chú thích “chênh lệch định giá 24.000 ₫” thay cho −24.000 ₫. Khoản chênh vẫn còn, xem V13-04.
- Tổng quan ghi rõ “Chi phí mua kỳ này” cho ô 63,7 tr, tách khỏi chi phí vật tư theo khoa.

### Dữ liệu thử của vòng này

- Không tạo, sửa hay xóa chứng từ nào. Có bấm Trình duyệt trên SC-DCCN-2026-01205 và bị chặn nên chứng từ giữ nguyên trạng thái.

### Chưa kiểm trong nhóm này

- F33-AC02 (tải cùng một XML lần hai): cần tệp XML hóa đơn mẫu.
- F34-AC02 (lập phiếu chi từ đề nghị đã duyệt), F35-AC01 (đối chiếu với sổ cái chi tiết tại 31/12).
- F36-AC01, F36-AC02 (xuất file bút toán và xuất lại).
- F32-AC01, F32-AC02 (so R-05 với R-02; phạm vi của Trưởng khoa).
- F38-AC03 (tốc độ với 3.000 mã), R-15 so sánh hai kỳ.
- Ba báo cáo tài chính còn lại (công nợ theo tuổi, chi phí vật tư kỳ, quyết toán BHYT), R-03, R-04, R-06, R-07.
- Ngoài nhóm này còn F15, F30 và các mẫu in.

## Kết quả vòng 14 (16/12/2026, 16:22–16:57): kết quả trúng thầu, định mức tiêu hao, mẫu in

Vòng này thử F15, F30 và 11 mẫu in của F04 bằng tài khoản Administrator; Test Quản lý 2 (UX) chỉ dùng để duyệt một hợp đồng thử. Có 2 vấn đề mức cao, 5 mức trung bình, 2 mức thấp. Mọi chứng từ tạo ra đều gắn chữ TEST UX; ba chứng từ không gỡ được vì lỗi V14-01 (xem mục Dữ liệu thử).

### Vấn đề F15 – kết quả trúng thầu

**V14-01 (Cao) – Kết quả trúng thầu và hợp đồng khóa chéo nhau, không hủy được bên nào**

- Các bước: ghi nhận kết quả SC-KQLCNT-2026-1430, bấm “Tạo hợp đồng” (sinh SC-FC-2026-01431 và SC-FC-2026-01432), trình và duyệt SC-FC-2026-01431. Sau đó thử hủy lần lượt từng chứng từ, có nhập lý do.
- Thực tế: hủy kết quả báo “Hủy hợp đồng đã ký trước: SC-FC-2026-01431”. Hủy hợp đồng báo “Không xóa / hủy được Hợp đồng khung SC-FC-2026-01431 vì Kết quả lựa chọn nhà thầu SC-KQLCNT-2026-1430 đang liên kết — xử lý chứng từ đó trước.” Xóa hợp đồng còn nháp SC-FC-2026-01432 cũng bị chặn bằng đúng câu này.
- Hậu quả: nhập sai kết quả trúng thầu thì hợp đồng sai vẫn “Đang hiệu lực” và vẫn chọn được trên đơn mua hàng; người dùng không có lối sửa trên giao diện.
- Mong đợi: có một chiều gỡ được. Ví dụ cho hủy hợp đồng trước (khi chưa có đơn hàng), rồi mới hủy kết quả; hoặc hủy kết quả thì hủy luôn các hợp đồng chưa có đơn hàng sau khi hỏi lại.
- Ghi chú: hộp thoại hủy kết quả không nêu trước các hợp đồng và đơn hàng bị ảnh hưởng.

**V14-02 (Cao) – Ghi nhận được kết quả trúng thầu cho gói chưa qua bước nào của quy trình**

- Các bước: tạo Kết quả lựa chọn nhà thầu mới, ô Gói thầu chọn SC-GT-2026-1409 (trạng thái “Dự kiến”, thuộc kế hoạch SC-KHLCNT-2026-1408 còn “Nháp”), nhập 3 dòng, bấm “Ghi sổ”.
- Thực tế: ghi nhận thành công lúc 16:34. Gói nhảy thẳng từ “Dự kiến” sang “Có kết quả”, kế hoạch vẫn “Nháp”. Sau đó tạo được 2 hợp đồng và duyệt một hợp đồng thành “Đang hiệu lực”.
- Mong đợi (F15, luồng chính bước 1): chỉ nhập kết quả cho gói đang “Đang đánh giá”. Ô chọn gói hiện liệt kê cả gói “Dự kiến” và gói “Đã phê duyệt KHLCNT”, không lọc theo trạng thái.
- Ghi chú: Người ký và bản scan quyết định để trống vẫn ghi nhận được.

**V14-03 (Trung bình) – Hợp đồng sinh từ kết quả thiếu dữ liệu, duyệt một bậc Quản lý**

- Tùy chọn mua thêm: gói đặt 10% nhưng form hợp đồng không có ô nào thể hiện tỷ lệ này, nên F15-AC01 mới đạt phần số hợp đồng, dòng và đơn giá.
- Dòng hợp đồng chỉ có Mã VT, ĐVT, SL HĐ, Đơn giá, Thành tiền. Tên thương mại, hãng, nước sản xuất đã nhập ở kết quả không sang hợp đồng.
- Quy tắc duyệt hợp đồng là 1 bậc “Quản lý (QL) · SLA 24 giờ”. BA ghi Giám đốc ký duyệt hợp đồng. Hợp đồng thử 490.000 ₫ nên cần dev xác nhận quy tắc có đổi theo giá trị không.
- “Ngày ký” tự điền ngày hôm nay khi hợp đồng còn nháp; duyệt xong hợp đồng thành “Đang hiệu lực” dù chưa có bản scan và bảo đảm thực hiện hợp đồng bằng 0.

**V14-04 (Trung bình) – Form kết quả thiếu trường so với BA và không điền sẵn danh sách phần**

- Lưới “Kết quả theo phần” có 12 cột: Phần, Nhà thầu, Nhà thầu mới, Vật tư, Tên thương mại, Hãng, Nước, SL, Đơn giá, Dự toán, Thành tiền, Không KQ. BA còn yêu cầu model, số lưu hành/GPNK, đơn vị tính, thuế suất, mã dùng chung.
- Chọn gói trên form tạo mới thì lưới vẫn trống, phải tự thêm từng dòng; đơn giá dự toán và giá gói chỉ hiện sau khi lưu. BA ghi hệ thống điền sẵn danh sách phần. Chưa thử nút “Nhập kết quả trúng thầu” trên gói “Đang đánh giá”.
- Ô chọn vật tư có “+ Tạo vật tư mới”. BA (F15-E2) yêu cầu tạo đề nghị bổ sung danh mục (F09). Chưa bấm thử.

### Vấn đề F04 – mẫu in

**V14-05 (Trung bình) – Chứng từ đã hủy không in được, trang báo lỗi bằng tiếng Anh**

- Các bước: mở bản in PF-05 của đơn mua hàng đã hủy SC-PO-2026-01425.
- Thực tế: trang hiện “Not Permitted — Not allowed to print cancelled documents” kèm nút “Login”.
- Mong đợi (F04-BR02): chứng từ đã hủy vẫn in được, có chữ chìm “ĐÃ HỦY”. Chữ chìm “NHÁP” thì có trên PF-21, PF-10, PF-11.

**V14-06 (Trung bình) – Khổ giấy, dòng “Bằng chữ” và nội dung mẫu in lệch BA**

- Khổ giấy: cả 10 mẫu mở được đều khổ dọc (A4 portrait). BA ghi PF-19 và PF-21 khổ ngang. Hai mẫu này có 10–12 cột nên chữ trong ô xuống 4–5 dòng.
- Dòng “Bằng chữ” (F04-BR01): thiếu trên PF-10 (8.250.000 đồng), PF-19 (192.500.000 đồng), PF-21 (1.570.000 đồng). PF-01, PF-02, PF-16 có dòng này.
- Nội dung thiếu so với bảng mẫu trong BA:

| Mẫu | Chứng từ thử | Thiếu so với BA |
| --- | --- | --- |
| PF-02 Phiếu xuất kho | SC-SE-2026-01194 | Khoa nhận; dòng “Loại xuất” in chữ “Material Issue” |
| PF-03 Phiếu chuyển kho | SC-SE-2026-01191 | Số yêu cầu chuyển; kho xuất in là “Kho Trung chuyển - Đang chuyển” |
| PF-04 Phiếu lĩnh vật tư | SC-DR-2026-01358 | Kỳ; cột dự trù còn lại; “Ngày cần” để trống |
| PF-11 Biên bản đối chiếu công nợ | SC-DCCN-2026-01205 | Danh sách hóa đơn còn nợ |
| PF-21 Phiếu dự trù | SC-DTK-2026-01435 | Cột định mức (form có cột “Theo định mức”) |

- PF-01 (SC-PR-2026-01398) không có dòng số hóa đơn. Phiếu thử đang thiếu chứng từ nên cần dev xác nhận mẫu có dòng này khi phiếu đủ hóa đơn.

**V14-07 (Thấp, cần dev xác nhận) – PF-16 và PF-09 của BBH-2026-0001 có tổng bằng 0**

- PF-16 in một dòng Povidine iod 5 chai × 45.000 = 225.000, nhưng “Tổng giá trị hủy” là 0 và “Bằng chữ: Không đồng”.
- PF-09 của cùng chứng từ có bảng trống, dòng “hội đồng hủy gồm:” trống và không có khối chữ ký.
- Dòng này có tình trạng “Trả NCC đổi hàng”, nên có thể hệ thống cố ý không tính vào giá trị hủy. Nếu vậy mẫu nên ghi rõ, hoặc không cho in biên bản hủy khi không có dòng hủy.

### Vấn đề F30 – định mức tiêu hao

**V14-08 (Trung bình, cần dev xác nhận) – R-10 có dòng vượt dung sai nhưng không thấy cảnh báo định mức**

- R-10 tháng 12/2026 có 7 trên 10 dòng tô đỏ vì vượt dung sai 10%, ví dụ VTTH-SYR-5ML dùng 28 so với định mức 24 (+16,7%).
- Trung tâm cảnh báo có 15 cảnh báo đang mở, không cảnh báo nào về định mức.
- BA (F30-E1) yêu cầu cảnh báo gộp theo tháng cho Trưởng khoa. Có thể cảnh báo chỉ sinh khi hết tháng; cần dev xác nhận.

### Vấn đề nhỏ (V14-09, Thấp)

- Lưu kết quả trúng thầu chưa có dòng báo “Error: Data missing in table: Kết quả”.
- Khi lưu bị chặn, form tô đỏ một ô chỉ đọc kèm “Trường bắt buộc — vui lòng điền giá trị.”: ô Giá gói trên kết quả trúng thầu, ô Phiên bản trên định mức. Lý do thật nằm ở thông báo góc màn hình.
- Thành tiền và Tổng giá trúng chỉ tính lại sau khi lưu.
- Nút “Ghi sổ” và nhãn “Đã ghi sổ” dùng cho kết quả trúng thầu, hợp đồng, định mức; cùng trang lại ghi “Đã ghi nhận”, “Đang hiệu lực”, “Hiệu lực”.
- Trang xem kết quả đã ghi nhận hiện mã SC-SUP-00681, DTRC-GLU5 thay cho tên nhà thầu và tên vật tư.
- Ô chọn dịch vụ kỹ thuật chỉ hiện mã (DV-TRUYEN-01), không hiện tên dịch vụ.
- Trên form tạo định mức, hai ô “Phiên bản trước” và “Sao chép từ” trông như ô chọn nhưng bấm không có gì xảy ra. Nút “Sao chép từ định mức khác” chỉ hiện sau lần lưu đầu.
- Mã mục BA lọt ra giao diện và bản in: “(định mức = số ca × định mức vật tư, F30)”, “Theo định mức dịch vụ (F30)” in trên PF-21, nút “Đề nghị vật tư ngoài danh mục (F09)”.
- Định dạng không thống nhất: thông báo định mức ghi ngày “01-01-2026”; R-10 ghi “4,67” nhưng “+16.7%”.
- Trang hợp đồng còn “490k ₫”, “ĐANG GỌI (RO)”, “chưa convert PO”.
- Đơn mua hàng theo hợp đồng: ô Đơn giá bắt buộc nhập, rồi hệ thống thay bằng giá hợp đồng; ô chọn vật tư liệt kê mọi vật tư, không chỉ vật tư của hợp đồng.
- Bản in: thanh công cụ ghi “Print”, “Get PDF”; “Mẫu số” in mã nội bộ (PF-10, PF-19…); ngày ở chân trang mỗi mẫu lấy một kiểu (ngày chứng từ, ngày in, ngày cuối kỳ); phiếu xuất kho và phiếu chuyển kho đều được mời in cả PF-02 lẫn PF-03.
- Khi cửa sổ bật lên bị chặn (em giả lập), nút “In PF-17” báo “Cannot read properties of null (reading ‘document’)”.

### Đạt

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| F15-AC01 (số hợp đồng, dòng, đơn giá) | Kết quả 3 phần cho 2 nhà thầu, bấm “Tạo hợp đồng” | Sinh 2 hợp đồng: SC-FC-2026-01431 (Vật tư Y tế Sài Gòn, 100 × 4.000 + 20 × 4.500 = 490.000 ₫) và SC-FC-2026-01432 (Dược Hà Tây, 50 × 2.000 = 100.000 ₫); hiệu lực 16/12/2026–15/12/2027, đúng 12 tháng của gói |
| F15-AC02 | Giá trúng 6.000 trên dự toán 5.000, không giải trình, bấm “Ghi sổ” | Chặn: “Phần 1: giá trúng cao hơn đơn giá dự toán — nhập giải trình” |
| F15-AC03 | Hợp đồng có đơn nháp SC-PO-2026-01433, hủy kết quả | Chặn: “Hợp đồng từ kết quả này đã có đơn hàng: SC-PO-2026-01433 — không hủy kết quả” |
| F15-BR01 | Hai nhà thầu cùng phần 1, gói không cho phép | Chặn: “Phần 1 có nhiều nhà thầu trúng (gói không cho phép)” |
| F15-BR02 | Tổng giá trúng 600.000 trên giá gói 500.000 | Chặn khi lưu: “Tổng giá trúng (600.000) vượt giá gói (500.000)” |
| F15, SL trúng ≤ SL phần | SL trúng 120 trên SL phần 100 | Chặn: “Dòng 1: SL trúng vượt SL phần lô (100)” |
| F15-BR03 (đơn giá) | Đơn mua theo hợp đồng, nhập giá 4.500 | Hệ thống lấy 4.000: “đơn giá lấy theo hợp đồng: 4.000 — không dùng 4.500 đã nhập”; hợp đồng ghi số kết quả và số quyết định nguồn |
| F15, luồng bước 3 | Ghi nhận kết quả | Gói chuyển “Có kết quả” |
| F15, báo cáo so sánh giá trúng thầu | Mở báo cáo sau khi ghi nhận | Hiện đủ 3 dòng của kết quả đã ghi nhận; kết quả nháp SC-KQLCNT-2026-1074 không lên báo cáo |
| F30-BR01 | Tạo định mức thứ hai cho Truyền dịch tĩnh mạch, hiệu lực 01/01/2026 | Chặn: “Phiên bản mới phải có hiệu lực sau 01-01-2026 (phiên bản SC-DMTH-2026-01228)” |
| F30-E2 (tạo phiên bản) | Đổi hiệu lực sang 01/01/2027, lưu | Bản nháp nhận Phiên bản 2, Phiên bản trước SC-DMTH-2026-01228 |
| F30, luồng bước 2 | Bấm “Gợi ý từ tiêu hao thực 6 tháng” | Thêm Kim tiêm 23G và Bông y tế, mỗi dòng 1/ca, ghi chú “Gợi ý từ 6 ca thực tế” |
| F30-AC02 | Dự trù Khoa Dược năm 2028, 100 ca Truyền dịch tĩnh mạch | Theo định mức: Dây truyền 100, Kim tiêm 100, Bông 5; tổng 1.200.000 + 120.000 + 250.000 = 1.570.000 ₫ |
| F30, R-10 | Tính lại 10 dòng tháng 12/2026 | Theo định mức = số ca × định mức/ca và % chênh đều khớp; dòng đúng bằng 10% không tô đỏ |
| F30, quy trình duyệt | Xem quy tắc trên định mức | 3 bậc: Quản lý, Kế toán, Hội đồng |
| F04-BR01 | PF-01 tổng 475.000; PF-02 tổng 871.000 | “Bốn trăm bảy mươi lăm nghìn đồng”; “Tám trăm bảy mươi mốt nghìn đồng” |
| F04, bố cục chung | Mở PF-01, 02, 03, 04, 09, 10, 11, 16, 19, 21 | Tiếng Việt đủ dấu; góc trái tên bệnh viện, góc phải số và ngày; khối chữ ký đúng chức danh BA trên PF-01, 02, 04, 10; PF-19 cộng 6 gói = 192.500.000 |

### Đã thấy sửa

- V10-01 (một phần): đơn mua hàng nháp nay có dải cảnh báo hồ sơ nhà cung cấp ngay khi lưu, kèm chú thích “vẫn phát hành được (cấu hình chỉ cảnh báo)”. Chưa thử lại khi bật chế độ bắt buộc.
- V13-05 (một phần): Phân tích ABC-VEN có lối vào “R-13/14/15 Phân tích ABC-VEN” trong phân hệ Dự trù & gọi hàng.

### Dữ liệu thử

| Chứng từ | Trạng thái lúc 16:57 | Ghi chú |
| --- | --- | --- |
| SC-KQLCNT-2026-1430 (QĐ TEST-UX-14/QĐ) | Đã ghi nhận | Không hủy được vì V14-01 |
| SC-FC-2026-01431 (TEST-UX-HD-14) | Đang hiệu lực, Test Quản lý 2 duyệt 16:37 | Không hủy được vì V14-01 |
| SC-FC-2026-01432 | Nháp | Không xóa được vì V14-01 |
| SC-GT-2026-1409 (gói TEST UX có từ trước) | Có kết quả | Đã thêm 2 phần (tổng 700.000 ₫) và đặt tùy chọn mua thêm 10% |
| SC-PO-2026-01433 | Đã xóa | Đơn nháp dùng thử F15-AC03 |
| SC-DMTH-2026-01434 | Đã xóa | Định mức nháp phiên bản 2 |
| SC-DTK-2026-01435 | Đã xóa | Dự trù nháp năm 2028 |

Không đổi cấu hình nào. Không đụng kết quả nháp SC-KQLCNT-2026-1074 và ba định mức có sẵn. Không bấm “Xuất file công khai kết quả”, “Tải PDF”, “+ Tạo vật tư mới”, “+ Tạo nhà cung cấp mới”. Ba chứng từ còn kẹt cần dev gỡ ở phía máy chủ.

### Chưa kiểm

- F15: phần không có kết quả (E1), dữ liệu chuyển đổi không liên kết gói (E3), mua sắm tập trung (E4), nhập từ Excel, xuất file công khai kết quả, nút “Nhập kết quả trúng thầu” trên gói “Đang đánh giá”.
- F30: ca nghiệm thu 100 ca dùng 230 (AC01), cảnh báo vượt định mức, duyệt đủ 3 bậc cho phiên bản mới và báo cáo giữ theo phiên bản cũ, định mức theo nhóm hàng (BR02).
- F04: PF-05 trên đơn còn hiệu lực ở bản mới, PF-06, 07, 08, 12–15, 17, 18, 20, 22–24; tải PDF và ghi vết “Đã in bởi” (BR05); 50 dòng không tràn trang (AC01); đổi logo và người ký (AC02); quy đổi đơn vị tính (BR03). Phiếu đề nghị bổ sung danh mục không có nút In.
- Chưa thử: F16-AC01/AC03, F19-AC02/AC03, F31, F37 và các mục “Chưa kiểm” của vòng 10–13.

## Kết quả vòng 15 (16/12/2026, 17:05–17:21): phụ lục hợp đồng, tiêu hao từ HIS

Vòng này thử F16 trên hợp đồng thử SC-FC-2026-01431 và xem F31 trên dữ liệu có sẵn. Có 3 vấn đề mức cao, 2 mức trung bình, 1 nhóm mức thấp. Administrator lập, Test Quản lý 2 (UX) duyệt bậc 1; chưa có tài khoản Giám đốc để duyệt bậc 2.

### Vấn đề F16 – phụ lục hợp đồng

**V15-01 (Cao) – Không lập được phụ lục có dòng thay đổi (đổi giá, mua thêm)**

- Lối 1, từ hợp đồng: bấm “Lập phụ lục”, hộp thoại chỉ có Loại phụ lục, Số phụ lục, Lý do. Chọn “Đổi giá” rồi “Xác nhận” báo “Dòng 1: đơn giá mới phải > 0”. Chọn “Tùy chọn mua thêm” báo “Dòng 1: mua thêm 0 vượt phần tùy chọn còn lại 10 (10% × 100)”. Hộp thoại không có chỗ nhập giá mới hay số lượng mua thêm.
- Lối 2, form “Tạo Phụ lục hợp đồng”: thêm dòng thì ô Vật tư và Dòng HĐ chỉ đọc, chỉ nhập được ô Mới; lưu báo “Dòng 1: không thuộc hợp đồng SC-FC-2026-01431”.
- Lối 3, lưu nháp loại “Gia hạn” rồi đổi sang “Đổi giá”: lưu báo “Nhập các dòng thay đổi (bấm “Lấy dòng hợp đồng”)”. Bấm nút đó thì form tải lại, loại quay về “Gia hạn” và không có dòng nào.
- Hậu quả: không tạo được phụ lục đổi giá và mua thêm trên giao diện. F16-AC01, E1, E2, BR04 chưa thử được. Chưa thử “Đổi số lượng” và “Thay hàng”; hai loại này dùng cùng lưới dòng.
- Mong đợi: chọn hợp đồng và loại xong thì lưới điền sẵn các dòng hợp đồng với giá trị cũ, người dùng nhập giá trị mới rồi lưu.

**V15-02 (Cao) – Sửa và xóa được phụ lục sau khi bậc 1 đã duyệt**

- Các bước: phụ lục gia hạn SC-PLHD-2026-1436 trình duyệt 17:10, Test Quản lý 2 duyệt bậc 1 lúc 17:11. Người lập mở lại, đổi “Ngày hết hạn mới” từ 31/12/2027 thành 31/12/2028, bấm Lưu.
- Thực tế: lưu thành công lúc 17:12. Phụ lục vẫn “Chờ duyệt” ở bậc 2, lượt duyệt bậc 1 giữ nguyên. Lịch sử sửa có ghi lần đổi. Sau đó nút “Xóa nháp” xóa được cả phụ lục cùng lịch sử duyệt.
- Hậu quả: Giám đốc có thể duyệt một nội dung khác với nội dung Quản lý đã duyệt.
- Mong đợi: khi đã trình duyệt thì khóa nội dung; muốn sửa phải rút lại và duyệt lại từ bậc 1.
- Ghi chú: thử bằng Administrator, cần thử lại bằng tài khoản thường. Các chứng từ khác dùng chung cơ chế duyệt có thể bị như vậy; chưa kiểm.

**V15-05 (Trung bình, cần dev xác nhận) – Hợp đồng không có tab Phụ lục và Lịch sử giá**

- Trang hợp đồng SC-FC-2026-01431 không có tab hay mục nào về phụ lục và lịch sử giá, kể cả khi đang có một phụ lục chờ duyệt. BA yêu cầu hai tab này.
- Chưa có phụ lục nào có hiệu lực nên chưa biết mục có hiện ra sau khi duyệt xong không.

### Vấn đề F31 – tiêu hao từ HIS

**V15-03 (Cao) – Vẫn lưu họ tên và số thẻ BHYT người bệnh**

- Danh mục “Bệnh nhân” (10 bản ghi) có cột Mã BN, Họ tên, Giới, Thẻ BHYT, Loại BHYT, Khoa, đều có giá trị, và có nút “Tạo mới”.
- Chứng từ “Cấp phát BN” (14 bản ghi) hiện Họ tên và Thẻ BHYT của người bệnh.
- BA (F31-BR01): không trường nào lưu họ tên, ngày sinh, số thẻ BHYT, CCCD. Đây là dữ liệu mẫu, nhưng cấu trúc cũ và nút tạo mới vẫn còn; bước chuyển đổi dữ liệu trong BA chưa chạy.

**V15-04 (Trung bình) – Bản ghi “Đã trừ kho” không ghi lô, lô không giảm tồn**

- Ba bản ghi “Đã trừ kho” đã mở đều có “Mã lô: —”: SC-THBN-2026-001230 (găng tay), 001251 (băng gạc), 001259 (kim tiêm).
- Lô băng gạc duy nhất VTTH-GAUZE-5-202806-001: truy xuất lô chỉ có 1 bút toán nhập +100 tại Kho Trung chuyển, tồn hiện tại 100, không có lượt khám nào. Trong khi đó danh sách có ba bản ghi băng gạc “Đã trừ kho”, tổng 14 cuộn (6 + 4 + 4).
- BA: HIS không gửi lô thì trừ theo FEFO. Khi không ghi lô, lượt khám không truy được từ lô (F31-AC03).
- Liên quan V13-01: báo cáo nhập xuất tồn ghi Kho Trung chuyển đã chuyển đi 50 cuộn băng gạc, còn truy xuất lô vẫn ghi tồn 100. Chứng từ không ghi lô có thể là nguyên nhân tồn kho lệch sổ kho.

### Vấn đề nhỏ (V15-06, Thấp)

- Thông báo ghi ngày kiểu “(2026-12-16)”.
- Ô chọn hợp đồng trên phụ lục liệt kê cả hợp đồng còn nháp SC-FC-2026-01432.
- Trang hợp đồng: mục “Quy trình phê duyệt” có bước “Lãnh đạo duyệt” không ai thực hiện; cột “UOM”.
- Truy xuất lô: tiêu đề “Truy xuất lô — UC-29”, nhãn “Mã lô (Batch No)”; giờ ghi tới phần triệu giây (“9:32:42.185515”); loại chứng từ ghi “Stock Entry”, “Patient Dispensing”; cột “Mã lượt KCB” của bảng Cấp phát bệnh nhân hiện mã BN.
- Nhập phiếu HIS: tiêu đề “M6 · UC-18B”, chữ “submit tay”.
- Danh sách Tiêu hao từ HIS có nút “Tạo mới” và “Nhập”; BA ghi bản ghi do API tạo. Chưa bấm thử.

### Đạt

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| F16-AC02 | Mở hợp đồng đã duyệt SC-FC-2026-01431 | Không ô nào sửa được; đơn giá, số lượng, ngày hết hạn chỉ đọc |
| F16-BR02 | Phụ lục hiệu lực 15/12/2026, hợp đồng ký 16/12/2026 | Chặn: “Ngày hiệu lực phụ lục phải từ ngày ký hợp đồng (2026-12-16)” |
| F16, loại phụ lục | Xem danh sách loại | Đủ 7 loại: Gia hạn, Đổi giá, Đổi số lượng, Tùy chọn mua thêm, Thay hàng, Thanh lý, Khác |
| F16, quy trình duyệt | Trình phụ lục gia hạn | 2 bậc: Quản lý (48 giờ), Giám đốc (72 giờ). Người lập không có nút Duyệt. Người vừa duyệt bậc 1 không duyệt được bậc 2: “Anh/chị vừa duyệt bậc trước — bậc này cần người khác” |
| F16-BR01 (giới hạn) | Đọc thông báo khi lập phụ lục mua thêm | Hệ thống tính phần còn lại 10 = 10% × 100; chưa thử được ca vượt vì V15-01 |
| F04, PF-20 | In phụ lục gia hạn đang chờ duyệt | Ghi đúng hai bên, số hợp đồng, gia hạn đến hết 31/12/2027; khối ký hai bên; chữ chìm “NHÁP” |
| F31-E1 | Xem hàng chờ HIS | SC-THBN-2026-001308 “Lỗi ánh xạ”: “Không ánh xạ được: kho HIS ‘KHO\_HIS\_KHONG\_RO’; vật tư HIS ‘VT-HIS-9999’”; Trung tâm cảnh báo có cảnh báo về ánh xạ |
| F31-E2 | Bấm “Xử lý lại tất cả” | “Đã xử lý lại: Thiếu tồn 4, Lỗi ánh xạ 1”; số đếm giữ 57 đã trừ kho, 1 lỗi ánh xạ, 4 thiếu tồn, không trừ kho âm. Ví dụ SC-THBN-2026-001310: “Tồn khả dụng tại Tủ trực Khoa ICU 01: 6, cần 99999” |
| F31, dữ liệu bản ghi | Mở 3 bản ghi Tiêu hao từ HIS | Có mã bản ghi HIS, mã lượt KCB, dịch vụ, khoa, kho, vật tư, số lượng, BHYT thanh toán; không có trường họ tên, ngày sinh, số thẻ |
| F31-AC03 | Truy xuất lô VTPT-IODINE-202806-001 | Mục “Lượt khám đã dùng lô (12)” liệt kê mã lượt KCB, khoa, kho, dịch vụ, số lượng; không có tên người bệnh |

### Dữ liệu thử

- SC-PLHD-2026-1436 (phụ lục gia hạn TEST-UX-PL-01): tạo 17:09, trình 17:10, Test Quản lý 2 duyệt bậc 1 lúc 17:11, sửa thử 17:12 và trả lại 17:13, rồi đã xóa. Danh sách Phụ lục hợp đồng còn 0 bản ghi.
- Hàng chờ HIS: bấm “Xử lý lại tất cả” một lần; 5 bản ghi có sẵn được chạy lại, trạng thái không đổi.
- Không đổi cấu hình. Không bấm “Tạo mới” trên danh mục Bệnh nhân và Tiêu hao từ HIS, không nhập file.
- Ba chứng từ kẹt từ vòng 14 (SC-KQLCNT-2026-1430, SC-FC-2026-01431, SC-FC-2026-01432) vẫn nguyên.

### Chưa kiểm

- F16: đổi giá theo ngày hiệu lực (AC01), thanh lý (AC03), E1–E4, BR04, gia hạn có hiệu lực trên hợp đồng. Cần sửa V15-01 và một tài khoản có vai trò Giám đốc.
- F31: gửi trùng bản ghi (AC01) và từ chối payload có patient\_name (AC02) phải gọi API nên chưa thử; nhập file CSV/Excel; HIS hủy chỉ định (E4); log tích hợp 90 ngày (BR03).
- Còn lại: F19-AC02/AC03, F37, 11 mẫu in chưa mở (PF-07, 08, 12–15, 17, 18, 22–24), và các mục “Chưa kiểm” của vòng 10–14.

## Kết quả vòng 16 (16/12/2026, 17:28–17:41): hóa chất, gộp yêu cầu vật tư, mẫu in

Vòng này thử F37 bằng một vật tư hóa chất thử, xem F19 trên dữ liệu có sẵn và mở thêm ba mẫu in. Không có vấn đề mức cao; có 3 mức trung bình và 1 nhóm mức thấp. Chỉ dùng tài khoản Administrator.

### Vấn đề

**V16-01 (Trung bình) – Hợp đồng thử bị kẹt đang được gợi ý để đặt hàng thật**

- Màn hình Gộp yêu cầu vật tư, dòng SC-MR-2026-00729 (Glucose 5%, 100 chai): NCC gợi ý là Công ty TNHH Vật tư Y tế Sài Gòn, hợp đồng gợi ý SC-FC-2026-01431, còn 100.
- Đây là hợp đồng thử của vòng 14, đơn giá 4.000 ₫, không gỡ được vì V14-01. Người mua hàng có thể tạo đơn theo hợp đồng này.
- Cần dev xóa ba chứng từ kẹt của vòng 14 sớm.

**V16-02 (Trung bình, cần BA quyết định) – R-11 theo số CAS cộng cả chuyển kho nội bộ**

- Kỳ 01/01–16/12/2026, chế độ “Theo số CAS”: Povidine iod (25655-41-8) nhập 427, xuất 147, cuối 280; Cồn (64-17-5) nhập 270, xuất 68, cuối 202.
- Cùng kỳ, cột “Nhập mua” của báo cáo nhập xuất tồn chỉ có 305 chai Povidine (100 + 5 + 200) và 210 chai Cồn (100 + 10 + 100). Phần còn lại là chuyển giữa các kho của bệnh viện.
- Tồn cuối đúng, nhưng số nhập và xuất toàn viện bị đội lên. Sổ theo dõi hóa chất nộp cơ quan quản lý nên tách chuyển nội bộ.

**V16-03 (Trung bình) – Ba mẫu in lệch BA**

| Mẫu | Chứng từ thử | Lệch so với BA |
| --- | --- | --- |
| PF-15 Phiếu đề nghị biệt trữ/giải phóng | SC-DTL-2026-01419 | Phiếu đổi trạng thái lô không có nút In |
| PF-22 Bảng tổng hợp dự trù | SC-THDT-2026-1075 | Khổ dọc với 11 cột (BA: khổ ngang); không có chiều theo khoa (BA: vật tư × khoa) |
| PF-13 Phiếu thu hồi | SC-RCL-2026-00796 | In “Class II (High) / Voluntary” và “Notified” bằng tiếng Anh; nhà cung cấp in mã SC-SUP-00671; “Văn bản căn cứ” để trống |

### Vấn đề nhỏ (V16-04, Thấp)

- Hóa chất thuộc danh mục cấm vẫn hiện trong ô chọn vật tư của đơn mua, không có dấu hiệu; chỉ bị chặn khi lưu.
- Tạo thẳng vật tư loại “Hóa chất khử khuẩn” lưu được khi chưa có số CAS, phân loại GHS, SDS. BA ghi thông tin này khai khi duyệt mã (F09).
- Phiếu nhập hiện hai thông báo trái chiều: “Thiếu chứng từ bắt buộc… — cấu hình đang không chặn” và thông báo chặn vì thiếu SDS. Khung chứng từ ghi “Thiếu 2 chứng từ bắt buộc” nhưng liệt kê 3 mục.
- Phiếu nhập không có đơn mua vẫn nhắc nhập “Lý do không có PO” dù đã nhập; câu nhắc có “PR”, “PO ↔ GR ↔ Invoice”, “submit”.
- Nhãn trên form vật tư có mã BA: “Bắt buộc để nhập kho (F37-BR01)”.
- R-12 ghi “62,216” kg nhưng “62.2%”.
- Xóa vật tư báo “Đã xóa bản nháp”. Lần xóa đầu, ngay sau khi trang tự tải lại, báo tiếng Anh “This document can not be deleted right now as it’s being modified by another user”.

### Đạt

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| F37-AC01, BR01 | Phiếu nhập SC-PR-2026-01437 có hóa chất thử chưa có SDS, bấm “Ghi nhập kho” | Chặn: “Dòng 1: hóa chất TEST-UX-HC chưa có phiếu an toàn (SDS) — cập nhật SDS trên danh mục trước khi nhập kho” |
| F37-E3 | Đặt hóa chất thử thuộc danh mục “Cấm” lên đơn mua | Chặn khi lưu: “Dòng 1: TEST-UX-HC thuộc danh mục hóa chất cấm — không đặt mua” |
| F37-AC03 | So R-11 với báo cáo nhập xuất tồn, kỳ 01/01–16/12/2026 | Cả 12 dòng hóa chất-kho khớp đầu kỳ, nhập, xuất, cuối kỳ; tổng theo CAS bằng tổng các kho |
| F37, dữ liệu | Xem form vật tư Cồn 70 độ và Povidine | Có số CAS nhiều dòng, phân loại GHS, từ cảnh báo, SDS và ngày phiên bản, danh mục kiểm soát, nhóm không cất chung, quy đổi kg |
| F37-BR02 | Mở “Danh mục theo văn bản” | Ngưỡng lưu dạng dữ liệu: 1 bản ghi Ethanol 64-17-5, ngưỡng 100 kg |
| F37, R-12 | Mở tab R-12 | Ethanol tồn 62,216 kg trên ngưỡng 100 kg; Kho Khoa Dược 57 trên tối đa 60 (95%) |
| F37, quản lý lô | Lưu vật tư loại hóa chất | Tự bật quản lý lô: “Vật tư loại Hóa chất khử khuẩn bắt buộc quản lý lô và hạn dùng” |
| F19, trang xác nhận | Mở trang xác nhận đơn hàng với mã không tồn tại | “Không mở được đơn hàng — Link xác nhận đã hết hiệu lực hoặc không đúng. Vui lòng liên hệ bệnh viện để được gửi lại.”; không lộ dữ liệu khác |
| F19, màn hình | Xem Gộp yêu cầu vật tư và danh sách đơn mua | 6 dòng chờ đặt có NCC và hợp đồng gợi ý; danh sách đơn có cột Phản hồi NCC và NCC hẹn giao; báo cáo Đơn hàng chưa giao đúng hẹn mở được |
| F04, PF-08 | In biên bản kiểm kê SC-ICS-2026-00794 | Khổ ngang đúng BA, mẫu số C24-HD, có cột sổ sách, thực tế, chênh lệch, nguyên nhân |

### Đã thấy sửa

- V13-04: chân báo cáo nhập xuất tồn nay có dòng đối chiếu “Theo sổ kho: đầu 0 ₫ + nhập 146.030.000 ₫ − xuất 37.869.800 ₫ = cuối 108.160.200 ₫”.

### Dữ liệu thử

- Vật tư TEST-UX-HC: tạo 17:32, đổi danh mục kiểm soát từ “Cấm” sang “Không” lúc 17:34, đã xóa.
- Phiếu nhập nháp SC-PR-2026-01437: tạo 17:35, đã xóa. Đơn mua thử bị chặn nên không lưu.
- Không đổi cấu hình, không đụng chứng từ có sẵn. Không gửi email nào.

### Chưa kiểm

- F19-AC02 và AC03 với mã đã thay: cần gửi đơn cho nhà cung cấp qua email để có đường dẫn xác nhận. Em chưa gửi vì email đi ra ngoài hệ thống; cần anh cho một địa chỉ nhận thử.
- F37-AC02 (gợi ý vị trí cất theo tương kỵ), E1 (vượt ngưỡng tồn trữ), E2 (SDS quá 5 năm), BR03 (nhãn GHS).
- Mẫu in PF-07, 12, 14, 17, 18, 23, 24.

## Kết quả vòng 17 (16/12/2026, 17:50–18:15): hóa chất (phần còn lại), xếp hàng lên kệ, mẫu in

Vòng này thử F37-AC02, E1, E2, BR03 và mở bảy mẫu in còn lại (PF-07, 12, 14, 17, 18, 23, 24). Có 1 vấn đề mức cao, 2 mức trung bình, 1 việc cần dev xác nhận và 1 nhóm mức thấp. Chỉ dùng tài khoản Administrator. Khoảng 17:50 ứng dụng tự tải lại do có bản triển khai mới.

### Vấn đề

**V17-01 (Cao) – Xếp hàng lên kệ không loại vị trí đang chứa nhóm hóa chất tương kỵ (F37-AC02 không đạt)**

- Cấu hình có sẵn: nhóm GHS “Dễ cháy” khai “Không cất chung với: Ôxy hóa”. Cồn 70 độ thuộc nhóm Dễ cháy.
- Bước 1: màn hình Xếp hàng lên kệ, xếp 50 chai Povidine của phiếu SC-PR-2026-00735 vào vị trí QC-HOLD-01 (Kho Cách ly QC). Sau đó thêm tạm nhóm “Ôxy hóa” cho Povidine.
- Bước 2: mở lại màn hình. Dòng Cồn 70 độ của SC-PR-2026-00735 vẫn có QC-HOLD-01 trong danh sách chọn. Chọn QC-HOLD-01 và lưu thì báo “Đã xếp 1 dòng lên kệ”, không cảnh báo.
- Chiều ngược lại: dòng Povidine (đang là Ôxy hóa) của SC-PR-2026-00745 vẫn được chọn QC-HOLD-01, lúc này đã chứa Cồn.
- Mong đợi theo BA: vị trí đang chứa nhóm tương kỵ không được đề xuất.
- Nguyên nhân có thể nằm ở V17-02: hệ thống không ghi vị trí đang chứa gì.

**V17-02 (Trung bình) – Xếp lên kệ xong không tra lại được vị trí**

- Sau hai lần lưu (100 chai vào QC-HOLD-01, sức chứa 200), bản ghi vị trí SC-BIN-00718 vẫn ghi “Hiện đang chứa 0”, “Tỷ lệ đầy 0”, trạng thái “Trống”.
- Mã vị trí không hiện trên phiếu nhập SC-PR-2026-00735, màn hình Tồn kho, Truy xuất lô. Không thấy chỗ xem hoặc đổi lại vị trí đã gán.
- 16 trên 27 dòng chờ xếp thuộc kho không có vị trí (“Kho chưa khai vị trí”), gồm cả kho Đang chuyển, Chờ hủy, Biệt trữ, Chờ kiểm nhập. Các dòng này không xử lý được và làm dài danh sách.

**V17-03 (Trung bình) – Mẫu in: thiếu nút in PF-18, PF-24; nhãn PF-14 bị cắt; người ký lệch BA**

| Mẫu | Nơi thử | Lệch so với BA |
| --- | --- | --- |
| PF-18 Danh sách đề nghị bổ sung danh mục | SC-DNM-2026-01429 và danh sách Đề nghị mã vật tư | Không có nút In |
| PF-24 Báo cáo xử lý chênh lệch kiểm kê | Đợt kiểm kê SC-DKK-2026-1162, Đối soát kho SC-SR-2026-01048 | Đợt kiểm kê chỉ có “PF-08 Biên bản kiểm kê đợt”. Đối soát kho không có nút In; nút “Xem biên bản đối soát” bấm 2 lần không thấy gì mở ra |
| PF-14 Nhãn lô nội bộ | Lô VTPT-COND-70-202812-002 | Hàng hình cảnh báo GHS02, GHS07 và chữ “NGUY HIỂM” bị cắt mất nửa dưới ở mép nhãn 50 × 30 mm |
| PF-17 Báo cáo nhập xuất tồn | Kỳ 01/12–16/12/2026 | Người ký: Người lập, Thủ kho, Kế toán trưởng (BA: Người lập, Kế toán trưởng, Thủ trưởng đơn vị). Dòng tổng: tồn cuối 108.184.200 trong khi đầu 50.000.000 + nhập 96.030.000 − xuất 37.869.800 = 108.160.200; bản in không có dòng giải thích như trên màn hình |
| PF-07 Thẻ kho | Cồn 70 độ, Kho Khoa Dược | Người ký: Thủ kho, Kế toán trưởng (BA: Thủ kho, Kế toán, Trưởng khoa Dược) |

**V17-04 (cần dev xác nhận) – Chưa thấy nhắc khi SDS quá 5 năm (F37-E2)**

- Cấu hình “SDS quá số năm thì nhắc cập nhật” đang là 5.
- Đổi tạm ngày phiên bản SDS của Povidine thành 01/03/2020 (17:58) rồi lưu: không có thông báo.
- Lưu phiếu nhập nháp có Povidine: không nhắc. Trung tâm cảnh báo, xem ngay sau khi lưu, không có cảnh báo nào về SDS.
- Có thể việc nhắc chạy theo lịch hằng ngày. Dev cho biết nhắc hiện ở đâu và khi nào.

### Vấn đề nhỏ (V17-05, Thấp)

- Màn hình Xếp hàng lên kệ còn chữ tiếng Anh và viết tắt: “Stock Entry”, “Purchase Receipt”, KCS “Pending”, “TÊN SP”, “HD”, “Tìm trong DS”.
- Vị trí lưu trữ: trạng thái hiện “Empty” ở danh sách và đầu form; nhãn “Quarantine”, “Zone”, “Aisle”, “Rack”, “Shelf”, “Level”, “Stock Ledger”, “Barcode”.
- Form vật tư, bảng “Sổ kho gần đây”: cột Tồn hiện số lượng kèm ký hiệu tiền (“10 ₫”, “-1 ₫”). Bảng “Tồn kho hiện tại” có tiêu đề cột “VALUE”.
- Thẻ kho và PF-07: diễn giải “Stocktake adjustment: Counting Error”.
- Đối soát kho: “Giờ 9:32:42.682996”.
- PF-23: dòng ngưỡng in “RH –75 %” (màn hình ghi “RH ≤ 75%”); số thập phân dùng dấu chấm (“24.7”).

### Đạt

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| F37-E1, chặn nhập | Bật tạm “Chặn nhập hóa chất khi vượt tồn trữ tối đa”; phiếu nháp SC-PR-2026-01438 nhập 10 chai Cồn vào Kho Khoa Dược (tồn 57, tối đa 60); bấm Ghi nhập kho | Chặn: “VTPT-COND-70 tại Kho Khoa Dược: 57 + 10 vượt tồn trữ tối đa 60”; phiếu vẫn Nháp |
| F37-E1, cảnh báo | Xem Trung tâm cảnh báo | Có cảnh báo “Vượt ngưỡng tồn trữ hóa chất VTPT-COND-70” lúc 16/12/2026 08:29, gửi 3 người. BA ghi gửi cho cán bộ an toàn hóa chất; em không xác định được vai trò của 3 người nhận |
| F37-E2, cấu hình | Xem Cấu hình hệ thống, tab Kho | Số năm nhắc SDS là tham số cấu hình (đang 5) |
| F37, khai tương kỵ | Xem Nhóm nguy hại GHS và form vật tư | 9 nhóm GHS, mỗi nhóm khai được “Không cất chung với”; vật tư có thêm ô khai riêng |
| F37-BR03 | In PF-14 cho lô Cồn | Nhãn có hình GHS02, GHS07 và từ cảnh báo (bị cắt, xem V17-03) |
| F04, PF-14 | In nhãn lô | Khổ 50 × 30 mm, có mã vạch mã lô, tên vật tư, lô NCC, hạn dùng |
| F04, PF-12 | In SC-NCK-2026-01385 | A4 dọc; có SL gửi, thực nhận, hỏng, thiếu, ghi chú; ký Bên giao, Bên nhận, Quản lý kho |
| F04, PF-07 | In thẻ kho Cồn 70 độ, Kho Khoa Dược, 01/12–16/12/2026 | A4 dọc, mẫu S12-DN, một vật tư một kho; nhập 60, xuất 3, tồn 57 khớp màn hình |
| F04, PF-17 | In báo cáo nhập xuất tồn | A4 ngang; 51 dòng, mỗi dòng có tồn đầu, nhập, xuất, tồn cuối theo số lượng và giá trị |
| F04, PF-23 | In sổ nhiệt độ tháng 12/2026 cho hai điểm đo | A4 ngang, một điểm đo một tháng; có mục “Các lần đo ngoài ngưỡng (1/20)” kèm hành động đã làm |

### Đã thấy sửa

- V16-04: nhãn SDS trên form vật tư nay ghi “Bắt buộc trước khi nhập kho”, không còn mã BA.
- V16-04: R-12 ghi “62,2%” thống nhất dấu phẩy.
- V16-04: khung chứng từ trên phiếu nhập ghi “Thiếu 3 chứng từ, trong đó 2 bắt buộc (chưa chặn)”, khớp số mục liệt kê.

### Dữ liệu thử

- Còn lại, không thấy cách hoàn tác: hai dòng của phiếu có sẵn SC-PR-2026-00735 (Povidine 50, Cồn 50) đã gán vào vị trí QC-HOLD-01. Số dòng chờ xếp giảm từ 27 còn 25.
- Vật tư Povidine (VTPT-IODINE): thêm tạm nhóm “Ôxy hóa” lúc 17:55, bỏ lúc 17:58; ngày SDS đổi tạm lúc 17:58, trả về 01/03/2024 lúc 18:04. Đã tải lại trang để kiểm: nhóm GHS và ngày SDS như ban đầu.
- Cấu hình “Chặn nhập hóa chất khi vượt tồn trữ tối đa”: bật tạm, đã tắt lại và kiểm sau khi tải lại trang.
- Phiếu nhập nháp SC-PR-2026-01438: tạo 18:01, đã xóa.
- Các nút In PF-07, PF-17, PF-23 được bấm với cửa sổ in giữ lại trong trang để đọc nội dung, không mở hộp thoại in. Không gửi email, không tải file.

### Chưa kiểm

- F37 luồng xuất hóa chất kiểm soát đặc biệt (ghi mục đích, người nhận) và E4 (hủy hóa chất).
- F04: tải PDF, ghi vết lần in (BR05), in 50 dòng không tràn trang (AC01), đổi logo và người ký (AC02), in hàng loạt thẻ kho và nhãn lô.
- PF-15, PF-18, PF-24: chờ có nút in.

## Kết quả vòng 18 (17/12/2026, 08:41–08:51): kiểm lại lỗi mức cao, gỡ dữ liệu thử

Vòng này không thử mục BA mới. Em thử lại các lỗi mức cao còn mở trên bản đang chạy sáng 17/12 và gỡ ba chứng từ thử bị kẹt từ vòng 14. Không có vấn đề mức cao hoặc trung bình mới; có 1 nhóm mức thấp. Chỉ dùng tài khoản Administrator.

### Đã thấy sửa

| Mã | Cách kiểm lại | Kết quả |
| --- | --- | --- |
| V14-01 (Cao) | Xóa nháp SC-FC-2026-01432; hủy SC-FC-2026-01431; hủy SC-KQLCNT-2026-1430 | Cả ba làm được. Hộp thoại hủy hợp đồng ghi rõ “Gỡ hợp đồng khỏi kết quả SC-KQLCNT-2026-1430 (có thể tạo lại hợp đồng từ kết quả)” và bắt nhập lý do. Gói thầu SC-GT-2026-1409 về “Đang đánh giá” |
| V16-01 (Trung bình) | Mở Gộp yêu cầu vật tư | Dòng Glucose của SC-MR-2026-00729 nay gợi ý SC-FC-2026-00803, còn 400. Hợp đồng thử không còn xuất hiện |
| V15-01 (Cao) | Trên SC-FC-2026-01431: Lập phụ lục loại “Đổi giá”, bấm “Lấy dòng hợp đồng”, nhập giá mới, lưu | Tạo được nháp SC-PLHD-2026-1439; nạp đủ 2 dòng, giữ nguyên loại phụ lục; lưu được giá giảm 4.000 → 3.800 |
| V15-05 (Trung bình) | Xem trang hợp đồng | Có mục “Phụ lục hợp đồng (0)” và “Lịch sử giá” |
| V14-03 (Trung bình, một phần) | Xem hợp đồng và hợp đồng nháp | Hiện “Mua thêm tối đa 10%”; dòng hợp đồng có Tên thương mại, Hãng, Nước SX; quy tắc duyệt hiện 2 bậc (Quản lý, Giám đốc từ 100.000.000 ₫) |
| V13-01 (Cao) | Cộng 58 dòng trên màn hình Tồn kho, so với dòng “Theo sổ kho” của R-02 | Tồn kho: 4.889 đơn vị, 108.160.200 ₫, bằng số sổ kho (trước đây 5.411 đơn vị, 111.665.700 ₫) |
| V15-03 (Cao, phần danh sách) | Mở danh sách Bệnh nhân | Chỉ còn cột Mã BN, Loại BHYT, Tỷ lệ BHYT, Khoa; không còn họ tên và số thẻ. Chưa mở lại phiếu Cấp phát BN |
| V17-01 (Cao) | Thêm tạm nhóm “Ôxy hóa” cho Povidine, mở Xếp hàng lên kệ | Dòng Cồn và dòng Povidine của SC-PR-2026-00745 đều bị khóa vị trí QC-HOLD-01, ghi “không cất được (tương kỵ với VTPT-COND-70 (Dễ cháy, Ôxy hóa))”. F37-AC02 đạt |
| V17-02 (Trung bình) | Mở vị trí SC-BIN-00718 và màn hình Xếp hàng lên kệ | Vị trí ghi “Hiện đang chứa 100”, 50%, “Đang dùng”. Danh sách chờ xếp còn 9 dòng, chỉ gồm kho có khai vị trí. Có ô “Xem dòng đã xếp (đổi vị trí)”, thấy lại hai dòng của SC-PR-2026-00735 ở QC-HOLD-01 |
| V16-03, PF-15 | Mở SC-DTL-2026-01419 | Có nút “In PF-15”; bản in A4 dọc, có lô, kho, trạng thái từ và đến, lý do |
| V17-03, PF-24 | Mở đợt kiểm kê SC-DKK-2026-1162 | Nút In có 2 mẫu: PF-08 và “PF-24 Xử lý chênh lệch kiểm kê”; PF-24 mở được, có cột nguyên nhân, bên chịu trách nhiệm, đề xuất xử lý |
| V17-05 (Thấp) | Xem màn hình Xếp hàng lên kệ và form vị trí | Đã đổi sang tiếng Việt: “Phiếu kho”, “Phiếu nhập”, “Chờ kiểm”, “Tên vật tư”, “Hạn dùng”; nhãn vị trí “Khu, Lối (hàng), Giá, Kệ, Tầng”, “Mã vạch” |

### Đạt (mục BA mới thử được nhờ bản sửa)

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| F16-E2 | Phụ lục “Đổi giá” trên hợp đồng đơn giá cố định, nhập giá tăng 4.000 → 4.200, lưu | Chặn: “Dòng 1: hợp đồng Theo đơn giá cố định không tăng giá” |

### Vấn đề nhỏ (V18-01, Thấp)

- PF-18 vẫn chưa có nút In trên đề nghị mã vật tư SC-DNM-2026-01429.
- PF-24 in khổ ngang (BA: A4 dọc); dòng “Hội đồng ký:” để trống.
- PF-15 in “Toàn bộ lô” ở cột số lượng thay cho con số; người ký là Trưởng khoa Dược, Kiểm soát chất lượng, Người đề nghị (BA: Thủ kho, QC, Trưởng phòng VT).
- Trạng thái trên form viết “Đã huỷ”, thông báo viết “Đã hủy”.
- Màn hình Xếp hàng lên kệ báo “44 dòng đã xếp” trong khi em chỉ gán vị trí cho 2 dòng. Dev cho biết con số này đếm những dòng nào.

### Chưa kiểm lại

- V11-01, V11-02 (nhà cung cấp mới tự được duyệt; người tải hồ sơ tự xác minh).
- V14-02 (nhập kết quả cho gói “Dự kiến” thuộc kế hoạch “Nháp”).
- V15-02 (sửa, xóa phụ lục sau khi duyệt bậc 1): cần tài khoản Giám đốc để phụ lục thử không kẹt ở bậc 2.
- V15-04, V16-02, V17-04, nhãn PF-14 bị cắt, người ký trên PF-07 và PF-17.

### Dữ liệu thử

- Đã gỡ ba chứng từ kẹt của vòng 14: SC-FC-2026-01432 (xóa nháp), SC-FC-2026-01431 (hủy 08:44), SC-KQLCNT-2026-1430 (hủy 08:45).
- Còn lại từ các vòng trước: gói thầu SC-GT-2026-1409 (“Đang đánh giá”) và kế hoạch SC-KHLCNT-2026-1408 (“Nháp”).
- Phụ lục nháp SC-PLHD-2026-1439: tạo 08:42, đã xóa.
- Povidine (VTPT-IODINE): thêm tạm nhóm “Ôxy hóa” lúc 08:49 rồi bỏ ngay; đã tải lại trang để kiểm, nhóm GHS và ngày SDS như ban đầu.
- Hai dòng của SC-PR-2026-00735 vẫn ở vị trí QC-HOLD-01; nay đổi vị trí được ở “Xem dòng đã xếp”.
- Không gửi email, không tải file.

## Kết quả vòng 19 (17/12/2026, 08:58–09:06): kiểm lại V11-01, V11-02, V14-02

Vòng này thử lại ba lỗi mức cao còn mở bằng tài khoản Administrator. Hai lỗi đã sửa, một lỗi còn. Có thêm 1 vấn đề mức trung bình, 1 việc cần dev xác nhận và 1 nhóm mức thấp. Khoảng 09:00 ứng dụng tự tải lại do có bản triển khai mới.

### Đã thấy sửa

| Mã | Cách kiểm lại | Kết quả |
| --- | --- | --- |
| V11-01 (Cao) | Tạo nhà cung cấp thử SC-SUP-01440; mở Tạo Đơn mua hàng, gõ tên NCC đó | Trạng thái NCC là “Đề nghị”, Ngày duyệt trống, có nút “Lập hồ sơ thẩm định”. Ô NCC của đơn mua báo “Không có kết quả” |
| V11-02 (Cao) | Thêm giấy tờ TEST-UX-GT-19 cho NCC thử, mở Hồ sơ NCC bằng chính tài khoản đó | Giấy tờ ở “Chờ xác minh”; dòng này không có nút Xác minh. Xem lưu ý bên dưới |
| V14-04 (Trung bình) | Bấm “Nhập kết quả trúng thầu” trên gói SC-GT-2026-1409 | Form nạp sẵn 3 dòng theo phần lô; có cột Tên thương mại, Hãng, Model, Nước, Số lưu hành / GPNK, Thuế suất; Người ký và bản scan quyết định ghi rõ “Bắt buộc khi ghi nhận” |
| V14-02 (một phần) | Ghi nhận kết quả thử | Không còn tự sinh hợp đồng; phải bấm “Tạo hợp đồng” |
| V18-01 (Thấp) | Hủy kết quả thử | Trạng thái trên form nay viết “Đã hủy”, giống thông báo |

Lưu ý cho V11-02: với tài khoản Administrator, cả 25 giấy tờ có sẵn cũng không có nút Xác minh. Em chưa xác định được vì Administrator là người tải các giấy tờ đó hay vì thiếu vai trò. Cần một tài khoản thứ hai để xác nhận người khác xác minh được (F11-AC03 đầy đủ).

### Vấn đề

**V14-02 (Cao, còn) – Ghi nhận được kết quả trúng thầu cho gói thuộc kế hoạch chưa được duyệt**

- Kế hoạch SC-KHLCNT-2026-1408 đang ở trạng thái “Bị từ chối”. Gói SC-GT-2026-1409 thuộc kế hoạch này vẫn có nút “Nhập kết quả trúng thầu”.
- Nhập số quyết định, người ký, bản scan, một dòng trúng (Traphaco, 100 chai × 4.000) và đánh dấu “Không KQ” cho hai dòng còn lại, bấm Ghi nhận kết quả.
- Thực tế: “Đã ghi nhận kết quả SC-KQLCNT-2026-1441”.
- Mong đợi: chặn khi kế hoạch chưa được phê duyệt.

**V19-01 (Trung bình) – Lưu giấy tờ với tệp đã từng tải lên thì báo lỗi trùng, không nói trùng gì**

- Thêm dòng giấy tờ cho NCC, đính tệp GT-TEST-UX-01.pdf (tệp này em đã tải lên ở vòng 11 cho một NCC khác, NCC đó đã xóa), bấm Lưu.
- Thực tế: “Bản ghi đã tồn tại (mã hoặc khoá duy nhất bị trùng).” Thử 2 lần đều vậy. Đổi sang tệp khác tên và khác nội dung thì lưu được.
- Thông báo không cho biết trường nào trùng, người dùng không đoán được nguyên nhân là tệp. Em chưa tách được hệ thống so theo tên tệp hay theo nội dung.

**V19-02 (cần dev xác nhận) – Tệp giấy tờ NCC và bản scan quyết định nằm ở đường dẫn /files/**

- Sau khi lưu, liên kết tệp là /files/GT-TEST-UX-19.pdf và /files/QD-TEST-UX-19.pdf. Tệp SDS của vật tư thì ở /private/files/.
- Nếu /files/ là thư mục công khai thì ai có đường dẫn cũng mở được mà không cần đăng nhập. Em không thử mở khi chưa đăng nhập.

### Vấn đề nhỏ (V19-03, Thấp)

- Ô “Số quyết định” trên kết quả trúng thầu có sẵn giá trị thật “(nhập số QĐ)”, không phải chữ gợi ý. Gõ tiếp sẽ thành “(nhập số QĐ)TEST-UX-19/QĐ”; phải xóa tay trước.
- Ô NCC trên đơn mua: NCC đang “Đề nghị” không hiện, nhưng vẫn mời “+ Tạo nhà cung cấp mới” với đúng tên đó, dễ tạo trùng.
- Trang Hồ sơ NCC còn mã BA trong câu mô tả: “(F11-BR02)”.

### Đạt

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| F11, ngày hết hạn | Thêm giấy tờ loại Chứng nhận ISO 13485, bỏ trống Hết hạn, lưu | Chặn: “Dòng 2: Chứng nhận ISO 13485 phải có ngày hết hạn” |
| F15, phần không có kết quả | Ghi nhận kết quả có 2 dòng “Không KQ” | Báo “Có phần không có kết quả — bấm “Lập lại phần không có kết quả” để tổ chức lại” và có nút tương ứng. Chưa bấm nút này |

### Chưa kiểm lại

- V15-02 và các mục F16 cần duyệt 2 bậc (AC01, AC03): vai trò Giám đốc (Executive) đã có sẵn trên test.quanly2, test.nguoilap, test.executive; vướng mắc là quy tắc duyệt cần ba người khác nhau (người lập, người duyệt bậc 1, người duyệt bậc 2) trong khi mới có hai phiên đăng nhập (Administrator, test.quanly2). Cần thêm một phiên đăng nhập thứ ba, ví dụ test.executive.
- V15-04, V16-02, V17-04, nhãn PF-14 bị cắt, người ký trên PF-07 và PF-17, nút in PF-18.

### Dữ liệu thử

- Nhà cung cấp SC-SUP-01440: tạo 08:58, đã xóa cùng giấy tờ TEST-UX-GT-19.
- Kết quả SC-KQLCNT-2026-1441: tạo 09:03, ghi nhận 09:05, đã hủy 09:06. Gói SC-GT-2026-1409 về “Đang đánh giá”.
- Hai tệp PDF giả (1 KB) đã tải lên máy chủ: GT-TEST-UX-19.pdf và QD-TEST-UX-19.pdf. Có thể còn trong kho tệp sau khi bản ghi bị xóa hoặc hủy.
- Không gửi email, không tải file về.

## Kết quả vòng 20 (17/12/2026, 11:13–11:36): luồng của khoa, luồng yêu cầu vật tư, quét toàn bộ màn hình

Vòng này có 2 vấn đề mức cao, 4 mức trung bình và 1 nhóm mức thấp. Chỉ dùng tài khoản Administrator trên Chrome của người yêu cầu thử. Đã quét 53 màn hình ở bề rộng 1.280 px và 63 màn hình ở 390 px (cỡ điện thoại), sau đó lập thử một Yêu cầu cấp phát, một Phiếu bù tủ trực và một Yêu cầu vật tư.

### Vấn đề mức cao

**V20-01 (Cao) – Yêu cầu vật tư không có nút “Trình duyệt” (F03-BR03)**

1. Dự trù & gọi hàng → Yêu cầu vật tư → Tạo mới. Nhập Ngày cần, Kho nhận, một dòng vật tư SL 10, bấm Lưu.
2. Xem khối “Phê duyệt” và thanh nút. Tải lại trang rồi xem lại.

- Thực tế: khối Phê duyệt ghi “Nháp”, bậc 1 “Quản lý (QL) · SLA 24 giờ”, nhưng cả trang chỉ có Danh sách, Hoàn tác, Lưu, Xóa nháp. Đã thử với SC-MR-2026-01450, trước và sau khi tải lại, kết quả như nhau.
- So sánh: Phiếu đánh giá NCC SC-DGNCC-2026-01218 có “Trình duyệt”, Kế hoạch SC-KHLCNT-2026-1408 có “Trình lại”. Lỗi nằm riêng ở Yêu cầu vật tư.
- Hậu quả: yêu cầu vật tư mới không đi tiếp được. 13 yêu cầu “Đã duyệt” đang có đều là dữ liệu cũ, nên lỗi dễ bị bỏ qua.

**V20-02 (Cao) – Yêu cầu cấp phát không qua duyệt, SL duyệt lớn hơn SL yêu cầu vẫn được (F02-BR01, F03-BR03)**

1. Cấp phát & tiêu hao → Tạo yêu cầu cấp phát. Khoa Nhi, Kho Khoa Dược, Bông y tế SL yêu cầu 9.999, Lưu.
2. Sửa SL yêu cầu thành 2, Lưu.
3. Sửa SL duyệt thành 10, Lưu, bấm Ghi sổ.

- Thực tế bước 1: lưu được, không cảnh báo tồn. SL duyệt tự điền 9.999. Tới lúc Ghi sổ mới bị chặn vì kho chỉ còn 41.
- Thực tế bước 2: SL yêu cầu là 2 nhưng SL duyệt vẫn là 9.999, lưu không báo gì.
- Thực tế bước 3: phiếu SC-DR-2026-01449 chuyển “Đã duyệt” ngay với yêu cầu 2, duyệt 10, do chính người lập bấm.
- Nguyên nhân thấy được: trong 24 quy tắc duyệt không có quy tắc nào cho Yêu cầu cấp phát.
- Mong đợi: Trưởng khoa duyệt, vượt dự trù hoặc định mức thì thêm Quản lý; ô SL duyệt chỉ người duyệt nhập và không lớn hơn SL yêu cầu.

### Vấn đề mức trung bình

**V20-03 – Duyệt xong phiếu cấp phát thì không có bước tiếp theo.** SC-DR-2026-01358 và SC-DR-2026-01449 ở “Đã duyệt”, Đã cấp 0, nhưng trang chỉ có In và Hủy. Thủ kho không có nút xuất kho từ phiếu. Cần nút “Tạo phiếu xuất kho” điền sẵn lô theo hạn dùng.

**V20-04 – Không có cảnh báo tự động nào sau 15:15 ngày 16/12.** Lúc 11:28 ngày 17/12, Trung tâm cảnh báo có 14 cảnh báo, không cái nào của ngày 17/12. Trong khi đó:

- Điểm đo Kho chính – khu A không có lần đo nào từ 15:00 ngày 14/12, cả hai điểm đo đều ghi “hôm nay 0 lần” (liên quan Q-04).
- Khoa Hồi sức tích cực đã dùng 122,2% ngân sách tháng (liên quan V13-02).
- Cảnh báo của ba chứng từ đã hủy (SC-PO-2026-01361, SC-PO-2026-01425, SC-PR-2026-01363) vẫn đang mở (liên quan V10-07).

Khả năng cao là tác vụ định kỳ 06:00 không chạy trên máy chủ thử. Dev kiểm tra bộ lập lịch trước, vì Q-04, V11-04, V13-02, V14-08 và V17-04 có thể cùng một nguyên nhân này.

**V20-05 – Nút “Xóa nháp” màu đỏ nằm đúng chỗ nút “Lưu”.** Trên form tạo mới, Lưu ở góc phải. Lưu xong, vị trí đó thành “Xóa nháp”. Người bấm đúp sẽ mở hộp xóa phiếu vừa lập. Có hộp hỏi lại nên chưa mất dữ liệu. Nên giữ Lưu ở vị trí cố định và đưa Xóa nháp vào menu phụ.

**V20-06 – Di động, mục Tiếp nhận liệt kê phiếu trả NCC như hàng sắp về.** Tab “Hàng NCC” hiện SC-PR-2026-01423 (kho Chờ hủy) và SC-PR-2026-01417 (kho Biệt trữ) là “Phiếu nhập chờ xử lý”. Đây là hai phiếu trả hàng cho Traphaco.

### Vấn đề nhỏ (V20-07, Thấp)

- Lỗi thiếu tồn ghi “Giảm SL DUYỆT hoặc tạo Stock Reconciliation”: khuyên người dùng điều chỉnh tồn kho để xin được hàng. Nên ghi “Giảm số lượng hoặc chọn kho khác”. Số hiện “9999.0”, “41.0”.
- Yêu cầu vật tư chặn Ngày cần trong quá khứ ở đầu phiếu, nhưng ngày quá khứ ở từng dòng vẫn lưu được. Sửa ngày đầu phiếu thì các dòng không đổi theo.
- Phiếu bù tủ trực báo vật tư ngoài cơ số nhưng con trỏ nhảy về ô Tủ trực, không về dòng vật tư sai. Chọn tủ xong Kho cấp không tự điền.
- Thẻ lỗi còn hiện sau khi ô lỗi đã được điền. Trên màn hình rộng, thẻ nằm góc dưới bên phải, xa vùng đang nhập.
- Màn hình rộng: nội dung dừng ở khoảng 63% bề ngang, phần bên phải bỏ trống trong khi tên thẻ bị cắt (“Phiếu chuyển k…”, “Danh mục hóa c…”).
- Điện thoại 390 px: Tổng quan tràn ngang 137 px do bảng vật tư chi phí cao. Các màn hình khác không tràn.
- Chữ tiếng Anh còn lại: “Routine”, “Not Applicable”, “Manager”, “Import”, “Export”, “Snapshot PDF”; ở cảnh báo còn “SC Purchase Order”, “SC Item”, “Framework Contract … sắp hết hạn”. Mã nội bộ “F20-E2” ở Chứng từ nhận hàng, “F36” ở Ánh xạ tài khoản.
- Trang Cảnh báo tô sáng hai mục menu cùng lúc. Lời chào ghi “Chào buổi chiều” lúc 11:13.
- Hóa đơn mua SC-PI-2026-01200 ghi “Chờ duyệt” ở đầu trang và “Bản nháp” ở thẻ bên dưới.
- Hàng tổng của bảng vật tư trên phiếu cấp phát lệch cột với số ở trên.

### Đã thấy sửa

| Mã | Cách kiểm lại | Kết quả |
| --- | --- | --- |
| B-02 (Cao, phần form) | Mở form Yêu cầu cấp phát | Không còn ô Bệnh nhân. Trang xem phiếu vẫn có dòng “Bệnh nhân”, chỉ hiện mã BN |
| V15-03 (Cao, phần còn lại) | Mở danh sách Cấp phát BN | Không còn họ tên, số thẻ BHYT. Chưa mở từng phiếu |
| V8-01 | Gõ không dấu “khoa nhi”, phím xuống, Enter | Chọn được bằng bàn phím |
| V8-02 | Phiếu bù tủ trực, gõ “bong” ở ô Vật tư | Hiện gợi ý Bông y tế tiệt trùng |
| V8-04 (một phần) | Mở form Phiếu bù tủ trực | Ngày mặc định hôm nay; ô đổi lô không tích sẵn |
| V7-03 | Bấm lần đầu thẻ “Nhiệt độ, độ ẩm kho” | Mở trang ngay |

### Đạt

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| F29-AC02 | Phiếu bù Tủ trực Khoa ICU 01, thêm Bông y tế, Lưu | Chặn: “VTTH-COTTON không có trong cơ số đang hiệu lực của tủ Tủ trực Khoa ICU 01” |
| Kiểm soát tồn khi cấp phát | Ghi sổ yêu cầu 9.999 | Chặn, nêu số còn lại 41 |
| Nhập liệu Yêu cầu vật tư | Bỏ trống SL; SL −5; Ngày cần 01/12/2026 | Đều bị chặn. Ô thiếu SL được tô đỏ; ô ngày quá khứ có chữ cảnh báo ngay bên dưới |
| F03, khóa khi chờ duyệt | Mở SC-PI-2026-01200 đang Chờ duyệt | Không còn nút Lưu, Xóa nháp; có “Rút lại để sửa” |

### Dữ liệu thử

- SC-DR-2026-01449: tạo 11:26, ghi sổ rồi hủy, có ghi lý do. Không phát sinh phiếu kho.
- SC-MR-2026-01450: tạo 11:31, đã xóa.
- Phiếu bù tủ trực: bị chặn nên không lưu.
- Không đổi cấu hình, không gửi email, không tải file.

### Chưa kiểm

- V20-02 bằng tài khoản khoa thường. Do không có quy tắc duyệt, dự kiến kết quả giống nhau.
- V15-02 và F16-AC01, AC03: cần phiên đăng nhập test.executive.
- V14-02, V19-01, V19-02, V15-04, V16-02, V17-04, PF-14, PF-18.
- Việc quét chữ tiếng Anh dùng danh sách từ có sẵn và chưa phủ các form chi tiết, nên có thể còn sót.

## Kết quả vòng 21 (17/12/2026, 14:05–14:28): duyệt hai bậc Kế hoạch lựa chọn nhà thầu

Vòng này có 2 vấn đề mức cao, 2 mức trung bình và 1 nhóm mức thấp. Administrator lập và trình, test.manager duyệt bậc 1, test.executive duyệt bậc 2, trên hai trình duyệt riêng.

### Vấn đề mức cao

**V21-01 (Cao) – Gói thầu sửa được số tiền khi kế hoạch đang chờ duyệt (F03-E4, F03-AC02; liên quan V15-02)**

1. Trình duyệt kế hoạch SC-KHLCNT-2026-1451, tổng giá các gói 500.000 ₫.
2. Administrator mở gói SC-GT-2026-1452, sửa SL 10 thành 12, bấm Lưu.
3. test.manager duyệt bậc 1.
4. test.manager mở lại gói, sửa SL 12 thành 15, bấm Lưu.

- Thực tế bước 2: “Đã lưu”. Tổng giá các gói của kế hoạch tự tăng lên 600.000 ₫. Người duyệt không thấy cảnh báo nào.
- Thực tế bước 4: “Đã lưu”. Tổng tăng lên 750.000 ₫, kế hoạch vẫn ở bậc 2, Lịch sử duyệt không ghi gì. Giám đốc sau đó duyệt được số 750.000 ₫, trong khi bậc 1 đã duyệt số 600.000 ₫.
- Phạm vi: bản thân kế hoạch có khóa, không còn nút Lưu. Chỗ hở nằm ở gói thầu bên trong.
- Mong đợi: khóa gói khi kế hoạch đang chờ duyệt, hoặc đưa kế hoạch về bậc 1 và ghi lý do vào lịch sử.

**V21-02 (Cao) – Kế hoạch bị từ chối và gói thầu khóa lẫn nhau (F14)**

1. Mở SC-KHLCNT-2026-1408 (Bị từ chối), bấm Trình lại.
2. Mở gói SC-GT-2026-1409, thêm căn cứ giá, bấm Lưu.

- Thực tế bước 1: bị chặn vì 3 phần lô thiếu căn cứ giá. Chặn như vậy là đúng.
- Thực tế bước 2: bị chặn “Gói đã được phê duyệt KHLCNT — sửa qua điều chỉnh kế hoạch (hủy, sửa, duyệt lại)”, dù kế hoạch đang bị từ chối. Gói đang ở “Đang đánh giá”.
- Hậu quả: không còn cách trình lại kế hoạch này từ màn hình.
- Mong đợi: điều kiện khóa gói dựa vào trạng thái hiện tại của kế hoạch. Cần kiểm tra thêm vì sao gói đi tới “Đang đánh giá” khi kế hoạch chưa được duyệt; có thể là dữ liệu cũ.

### Vấn đề mức trung bình

**V21-03 – Thông báo “thiếu căn cứ giá / giá dự toán” không nói đúng thứ còn thiếu.** Phần lô có đơn giá 50.000 và căn cứ “Khác” vẫn bị chặn khi trình. Điền thêm “Số tham chiếu” thì trình được. Ô này không có dấu bắt buộc. Nên ghi “Phần 1: chọn căn cứ Khác thì cần nhập Số tham chiếu”, và báo ngay khi lưu gói.

**V21-04 – Quản lý thấy nút Tạo user, Sửa quyền và Tắt tài khoản.** Đặc tả F02 chỉ giao Quản lý việc gán phạm vi kho, khoa. Nếu các nút chạy thật, Quản lý có thể tự cấp cho mình vai trò Giám đốc và làm mất ý nghĩa của duyệt hai bậc. Chưa bấm thử để không đổi quyền trên hệ thống. Cần BA xác nhận và Dev kiểm tra quyền ở máy chủ.

### Vấn đề nhỏ (V21-05, Thấp)

- Số đếm “Chờ tôi duyệt” trên menu không giảm ngay sau khi duyệt, phải chuyển trang mới đúng.
- Trang xem kế hoạch ghi năm “2.027”. Khi đang chờ duyệt, “Trạng thái” vẫn ghi “Nháp” trong khi “Trạng thái duyệt” ghi “Chờ duyệt”.
- Kế hoạch đang chờ duyệt vẫn hiện nút “Thêm gói thầu”. Chưa bấm thử.
- Với Giám đốc, ô Vật tư ở phần lô hiện mã VTTH-COTTON, trong khi Quản lý thấy tên Bông y tế tiệt trùng.
- Gọi tên vai trò chưa thống nhất: “Quản lý (QL)” trên chứng từ, “Trưởng phòng vật tư / Trưởng khoa Dược” ở danh sách chờ duyệt.
- Giám đốc không có mục Cảnh báo; mở thẳng /alerts thì báo 403. Cần BA xác nhận đây có phải chủ ý không.
- Màn hình Người dùng & Quyền không liệt kê test.chemical@sc.local, dù tài khoản đang bật và có vai trò Chemical Safety.
- test.executive đặt múi giờ Asia/Kolkata. Giờ trên SPA vẫn đúng, nhưng nên rà lại vì có thể liên quan B-07.

### Đã thấy sửa

| Mã | Cách kiểm lại | Kết quả |
| --- | --- | --- |
| Q-01 (Cao) | Bấm “Thêm gói thầu” trên kế hoạch nháp | Tạo được gói, mở thẳng form, điền sẵn kế hoạch và mã G01 |
| Q-02 (Cao) | Trình lại SC-KHLCNT-2026-1408 | Chặn và nêu đúng 3 phần lô thiếu căn cứ giá |

### Đạt

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| F02-BR01 | Administrator mở kế hoạch do mình trình | Không có nút Duyệt; ghi “Người lập không được tự duyệt chứng từ của mình” |
| F03-BR02 | test.manager duyệt bậc 1 rồi xem bậc 2 | Không có nút Duyệt; ghi “Bậc 2 cần vai trò Giám đốc (GĐ)” |
| F03, danh sách chờ duyệt | Mở “Chờ tôi duyệt” bằng hai tài khoản | Mỗi người thấy kế hoạch ở đúng bậc của mình, có số tiền và hạn |
| F03, duyệt bậc cuối | test.executive duyệt bậc 2 | Kế hoạch thành “Đã phê duyệt”, gói thành “Đã phê duyệt KHLCNT”, lịch sử đủ người, giờ, ý kiến |
| Phân quyền Giám đốc | Mở thẳng /users | Báo 403, nêu vai trò hiện tại |
| Nhập phần lô | Chọn Bông y tế, SL 10, đơn giá 50.000 | Đơn vị tính và thành tiền tự điền |

### Dữ liệu thử

- SC-KHLCNT-2026-1451 và SC-GT-2026-1452: tên bắt đầu bằng “TEST UX”, đã duyệt, còn trên hệ thống.
- Tài khoản mới: test.tender@sc.local, test.chemical@sc.local.
- SC-KHLCNT-2026-1408 và SC-GT-2026-1409: chỉ bấm thử, hệ thống chặn nên không thay đổi.
- Không đổi cấu hình, không gửi email.

### Chưa kiểm

- Từ chối ở bậc 2: mới thấy ô Lý do từ chối có dấu bắt buộc, chưa bấm từ chối.
- V21-01 bằng tài khoản mua hàng thường.
- F16-AC01, AC03, V14-02, V15-04, V16-02, V17-04, V19-01, V19-02, PF-14, PF-18.

## Kết quả vòng 22 (17/12/2026, 14:31–14:38): đơn mua hàng bằng tài khoản mua hàng

Vòng này có 1 vấn đề mức cao, 2 mức trung bình và 1 nhóm mức thấp. Dùng test.purchaser (chỉ có vai trò Purchaser), đối chiếu với Administrator.

### Vấn đề mức cao

**V22-01 (Cao) – Người mua hàng không đọc được danh mục Kho (F17)**

1. Đăng nhập test.purchaser, mở Đơn mua hàng → Tạo mới.
2. Bấm “Lấy từ Hợp đồng khung / Yêu cầu vật tư”, chọn SC-FC-2026-00804.
3. Nhập SL và Ngày giao, mở ô Kho nhận.
4. Mở màn hình Gộp yêu cầu vật tư.

- Thực tế bước 3: ô Kho nhận báo “Không có kết quả”. Kho nhận của dòng là bắt buộc, nên không lưu được đơn. Gõ “kho” thì hiện “+ Tạo kho mới”, dễ khiến người dùng tạo nhầm kho.
- Thực tế bước 4: bộ lọc Kho, Nhóm vật tư, NCC và ô NCC của cả 6 dòng đều trống. Cùng màn hình đó, Administrator thấy đủ danh sách và NCC được gợi ý sẵn.
- Nguyên nhân thấy được: máy chủ trả 403 khi đọc SC Warehouse và SC Department bằng tài khoản này. Ở màn Gộp yêu cầu vật tư, có vẻ một danh mục bị từ chối làm các danh mục còn lại cũng không hiện.
- Đường vòng hiện có: lập đơn từ Yêu cầu vật tư, vì kho đi theo phiếu.
- Mong đợi: vai trò mua hàng được đọc Kho và Khoa. Danh mục nào bị từ chối thì báo rõ, không để trống, và không ảnh hưởng ô khác. Dev nên rà quyền đọc danh mục cho mọi vai trò.

### Vấn đề mức trung bình

**V22-02 – Ô HĐ khung liệt kê cả hợp đồng đã chấm dứt và không gợi ý theo vật tư.** TEST-UX-HD-14 (SC-FC-2026-01431, Kết thúc) đứng đầu danh sách ở form Đơn mua hàng. Khi đơn đã có sẵn vật tư, danh sách vẫn hiện mọi hợp đồng, người mua phải tự nhớ hợp đồng nào có vật tư đó. Hộp “Lấy từ chứng từ nguồn” thì lọc đúng.

**V22-03 – Vượt số lượng hợp đồng chỉ biết khi bấm Lưu.** Cột “Còn lại HĐ” ghi 90, nhập 95 không có cảnh báo tại ô. Với đơn lấy từ Yêu cầu vật tư, sau khi chọn hợp đồng thì các dòng chưa nhận Nguồn, Còn lại và giá hợp đồng cho tới khi lưu; Thành tiền tạm hiện theo giá cũ.

### Vấn đề nhỏ (V22-04, Thấp)

- Mỗi lần mở hoặc lưu đơn, hiện thông báo tiếng Anh “User … does not have doctype access via role permission for document Phiếu nhập”.
- Lưu xong có thể hiện bốn thông báo chồng nhau, che cột Thành tiền.
- “Kho nhận của dòng” bắt buộc nhưng không có dấu \*.
- Thẻ lỗi vẫn liệt kê dòng 2 sau khi dòng 2 đã bị xóa.
- Nút “Import”, “Export” và chữ “lead time”, “Submit” còn tiếng Anh.
- Luồng nghiệp vụ ở phân hệ Báo cáo & cảnh báo nhắc tới cảnh báo, nhưng người mua hàng không có mục nào để xem cảnh báo.

### Đạt

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| F17-AC01 | Đặt 600 Glucose 5% theo SC-FC-2026-00803 | Chặn: “hợp đồng HD-2026-DHG-001 còn 400, đặt 600” |
| F17-AC03 | Lấy dòng từ hợp đồng khung | Đơn giá tự điền và bị khóa |
| F17-BR02 | Lấy từ Yêu cầu vật tư với giá 20.000 | Hệ thống thay bằng giá hợp đồng 38.000 và báo rõ |
| Liên kết nguồn | Lưu đơn từ SC-MR-2026-00729 | Đơn gắn đúng hợp đồng và yêu cầu vật tư |
| F03, trình và rút lại | Trình duyệt, rồi Rút lại để sửa | Chờ duyệt thì khóa sửa; rút lại về Nháp, có ghi lịch sử |
| Báo thiếu ô bắt buộc | Lưu khi thiếu ngày, kho, SL | Liệt kê đủ 4 ô và tô đỏ từng ô |

### Dữ liệu thử

- SC-PO-2026-01453: đơn nháp 4.880.000 ₫, Điều khoản giao ghi “TEST UX vong 22 - xoa duoc”, đã rút lại, còn trên hệ thống.
- Màn Gộp yêu cầu vật tư: chỉ tích chọn, không tạo đơn.

### Chưa kiểm

- F17-AC02, AC04, AC05.
- Duyệt đơn do test.purchaser lập bằng test.manager.
- Lập dự trù của khoa bằng tài khoản mua hàng. Nút đang hiện, nhưng tài khoản không đọc được danh mục Khoa nên có thể bị kẹt.

## Kết quả vòng 23 (17/12/2026, 14:42–15:01): kiểm lại lỗi đã sửa, rà quyền đọc danh mục

Vòng này có 1 vấn đề mức cao, 3 mức trung bình và 1 nhóm mức thấp. Dùng Administrator và test.purchaser. Phần rà quyền đọc cấu hình của 148 DocType, rồi đối chiếu với vai trò của 13 tài khoản thử.

### Vấn đề mức cao

**V23-01 (Cao) – 11/13 vai trò thiếu quyền đọc danh mục mà form của họ bắt buộc (mở rộng V22-01)**

Đã gặp trên màn hình với test.purchaser:

- Dự trù của khoa: ô Khoa báo “Không có kết quả”, không lập được phiếu.
- Báo giá NCC: ô Đơn vị tính báo “Không có kết quả”, không lưu được. Chọn vật tư xong, Đơn vị tính cũng không tự điền.
- Đơn mua hàng từ hợp đồng khung: ô Kho nhận vẫn trống, như V22-01.

Bảng dưới suy ra từ cấu hình quyền, chưa thử trên màn hình với từng tài khoản. Form nào tự điền ô đó thì có thể không bị chặn.

| Vai trò | Danh mục không đọc được | Form bị ảnh hưởng |
| --- | --- | --- |
| Mua hàng | Kho, Khoa, Đơn vị tính, Nhóm vật tư, Nhóm nguy cơ GHS | Dự trù của khoa, Báo giá NCC, Đơn mua hàng, Đề nghị mã vật tư, Nhà cung cấp |
| Khoa (Ward Staff) | Đơn vị tính, Nhóm vật tư, GHS, Nguồn tích hợp | Yêu cầu cấp phát, Cấp phát BN, Yêu cầu vật tư, Phiếu xin chuyển, Tiêu hao |
| Thủ kho | Khoa, Mẫu chấm điểm NCC, Nguồn tích hợp | Đề nghị mã vật tư, Phiếu đánh giá NCC, Tiêu hao |
| Nhân viên kho | Nhà cung cấp | Phiếu nhập, Biên bản kiểm nhập |
| Dược | Đơn vị tính, Nhóm vật tư, GHS | Yêu cầu cấp phát, Cấp phát BN, Phiếu kho, Phiếu xin chuyển |
| QC | Kho, Nhà cung cấp, Điểm đo, Mẫu chấm điểm NCC | Đổi trạng thái lô, Biên bản kiểm nhập, Sự cố môi trường |
| Kế toán | Đơn vị tính, Kho | Hóa đơn mua, Đơn mua hàng, Khóa kỳ |
| BHYT | Khoa, Đơn vị tính, Nhóm vật tư, GHS | Đề nghị mã vật tư |
| Đấu thầu | Hợp đồng khung | Phụ lục hợp đồng |
| An toàn hóa chất | Kho, Vật tư | Đề nghị hủy |
| Giám đốc | Vật tư, Kho, Nhà cung cấp, Nhóm vật tư | Đề nghị hủy, Đợt kiểm kê; khi xem chứng từ thấy mã thay cho tên (V21-05) |

- Mong đợi: mọi vai trò SupplyCore được đọc (không được sửa) các danh mục nền: Kho, Khoa, Đơn vị tính, Nhóm vật tư, Vật tư, Nhà cung cấp, GHS. Phạm vi kho và khoa của từng người vẫn lọc theo F02.
- Nên có kiểm thử tự động: với mỗi vai trò được tạo chứng từ, mọi ô liên kết bắt buộc phải đọc được.

### Vấn đề mức trung bình

**V23-02 – Xuất kho xong, “Đã cấp” vẫn bằng 0.** Từ SC-DR-2026-01358 bấm “Tạo phiếu xuất kho”, ghi sổ SC-SE-2026-01460. Phiếu lĩnh chuyển “Đã xuất kho” nhưng cột Đã cấp là 0 và Lô trống ở cả hai dòng. Dữ liệu gốc cũng ghi issued\_qty = 0. Khoa và báo cáo sẽ không biết đã cấp bao nhiêu.

**V23-03 – Xuất nhầm thì phải hủy luôn yêu cầu đã duyệt.** Hủy phiếu xuất bị chặn vì phiếu lĩnh đang liên kết. Hủy phiếu lĩnh trước thì được, dù hàng đã ra khỏi kho và hộp xác nhận không nhắc điều đó; sau đó mới hủy được phiếu xuất. Mong đợi: hủy phiếu xuất thì phiếu lĩnh tự về “Đã duyệt” để xuất lại.

**V23-04 – Yêu cầu vật tư khi trình duyệt.** Thiếu đơn giá thì lưu vẫn được, tới lúc trình mới bị chặn bằng “SC-E023 ZERO\_MR\_COST: … MR loại Purchase phải có đơn giá > 0”. Ô Đơn giá ƯT không có dấu bắt buộc. Nên ghi “Dòng 1: nhập Đơn giá ước tính hoặc chọn hợp đồng khung” và báo khi lưu. Trình xong, phiếu ghi “Đã ghi sổ” trong khi đang “Chờ duyệt”, và không có nút “Rút lại để sửa” như các chứng từ khác.

### Vấn đề nhỏ (V23-05, Thấp)

- Hộp hủy hướng dẫn “muốn làm lại phải tạo bản sửa đổi”, nhưng chứng từ đã hủy không có nút nào để tạo.
- Người bấm Trình duyệt vẫn duyệt được nếu không phải người lập ban đầu. Đã thử: test.purchaser lập đơn, Administrator trình rồi tự duyệt. Cần BA xác nhận.
- Kế hoạch đang chờ duyệt thì gói thầu vẫn cho gõ và hiện nút Lưu, Xóa; tới lúc lưu mới bị chặn. Nên khóa form và hiện sẵn lý do.
- Đơn vừa duyệt ghi “chưa gửi NCC” nhưng nút lại là “Gửi lại đơn cho NCC”.
- Phiếu xuất kho có tiêu đề “Phiếu chuyển kho” và còn chữ “Material Issue”, “Posting”, “Dispensing Request”. Yêu cầu cấp phát còn “Routine”, Yêu cầu vật tư còn “Purchase”.
- Cảnh báo tồn ghi “Kho Kho Khoa Dược”.
- Có lúc trang trắng khoảng 9 giây khi tải, không có dấu hiệu đang tải.
- Form Dự trù và Kế hoạch không điền sẵn Năm.
- Trên form báo giá, chữ báo lỗi biến mất làm các ô dịch lên, dễ bấm trượt.

### Đã thấy sửa

| Mã | Cách kiểm lại | Kết quả |
| --- | --- | --- |
| V20-01 (Cao) | Lập SC-MR-2026-01466 | Có nút Trình duyệt, trình được (xem V23-04) |
| V20-02 (Cao) | Lập SC-DR-2026-01463, xin 9.999 rồi sửa còn 2 | Có bậc duyệt; SL duyệt khóa với người lập và theo SL yêu cầu; lưu thì cảnh báo “kho còn 41” |
| V20-03 | Mở SC-DR-2026-01358 | Có “Tạo phiếu xuất kho”, điền sẵn kho, số lượng, lô |
| V20-05 | Các form đã lưu | Lưu cố định ở góc phải, Xóa nháp chuyển sang trái |
| V21-01 (Cao) | Sửa gói khi kế hoạch chờ duyệt | Chặn, hướng dẫn bấm “Rút lại để sửa” |
| V21-02 (Cao) | Bổ sung căn cứ giá SC-GT-2026-1409, trình lại SC-KHLCNT-2026-1408 | Lưu và trình lại được |
| V21-03 | Ô Số tham chiếu | Có dòng “Bắt buộc nếu gói chưa đính kèm tài liệu căn cứ giá” |
| V21-05 (một phần) | Xem kế hoạch, danh sách người dùng | Năm, Trạng thái, tên vai trò và test.chemical đã đúng; ẩn “Thêm gói thầu” khi chờ duyệt |
| V20-07, V22-04 (một phần) | Form Yêu cầu vật tư, Đơn mua hàng | Có “Áp dụng Ngày cần cho tất cả dòng”; “Import”, “Export” đã đổi sang tiếng Việt |

### Đạt

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| F17-AC04 | Duyệt rồi hủy SC-PO-2026-01453 (10 Glucose 5%) | Hợp đồng còn 400, duyệt xuống 390, hủy về 400 |
| Yêu cầu vật tư chưa duyệt | Tìm SC-MR-2026-01466 ở Gộp yêu cầu vật tư và form Đơn mua hàng | Không xuất hiện |
| Hủy kế hoạch đã duyệt | Hủy SC-KHLCNT-2026-1451 | Gói tự về “Dự kiến”, bắt nhập lý do |

### Dữ liệu thử

- Đã xóa: SC-GT-2026-1452, SC-KHLCNT-2026-1458, SC-GT-2026-1459.
- Đã hủy: SC-KHLCNT-2026-1451, SC-PO-2026-01453, SC-SE-2026-01460, SC-DR-2026-01358 (phiếu có sẵn, dùng để thử V23-03).
- Đang chờ duyệt, giữ lại cho vòng sau: SC-KHLCNT-2026-1408, SC-DR-2026-01463, SC-MR-2026-01466.
- SC-GT-2026-1409: đã thêm căn cứ giá “Khác” và số tham chiếu TEST-1 đến TEST-3.

### Chưa kiểm

- V23-01 trên màn hình với từng vai trò, trừ Mua hàng.
- V20-04, V20-06, V21-04, V22-02, V22-03.
- Quản lý sửa SL duyệt khi duyệt yêu cầu cấp phát; từ chối ở bậc 2.

## Kết quả vòng 24 (17/12/2026, 15:10–15:22): mở quyền đọc danh mục, vai trò Quản lý và Khoa

Vòng này có 2 vấn đề mức trung bình và 1 nhóm mức thấp. Không đăng nhập thêm tài khoản nào: Administrator đổi vai trò của test.purchaser lần lượt thành Quản lý, rồi Khoa (Ward Staff), rồi trả về Mua hàng. Vai trò mới có hiệu lực ngay, không cần đăng nhập lại.

### Thay đổi cấu hình do người kiểm thử thực hiện

- Thêm 91 quy tắc quyền ở mức chỉ đọc qua Role Permissions Manager của Frappe. Không quy tắc nào có quyền ghi, tạo, xóa.
- Kho, Khoa, Đơn vị tính, Nhóm vật tư, Vật tư, Nhóm nguy cơ GHS: mọi vai trò SupplyCore đọc được (19 vai trò).
- Nhà cung cấp: chỉ thêm 5 vai trò có form cần tới là Nhân viên kho, QC, Giám đốc, Đấu thầu, An toàn hóa chất. Khoa, Dược, BHYT không được thêm.
- Hệ quả cần Dev biết: 7 DocType này giờ dùng Custom DocPerm, nên quyền khai báo trong mã nguồn của chúng không còn tác dụng trên site này. Hoàn tác bằng “Restore Original Permissions” trong Role Permissions Manager cho từng DocType.
- Tác dụng phụ: tài khoản mua hàng thấy thêm phân hệ Kho trên menu. Cần BA xác nhận menu nên dựa vào vai trò hay vào quyền đọc.

### Vấn đề mức trung bình

**V24-01 – Yêu cầu vật tư bị từ chối thì người lập chỉ còn nút Hủy.** SC-MR-2026-01466 bị Quản lý từ chối, có lý do. Người lập mở lại chỉ thấy “Hủy”, không có “Sửa” hay “Trình lại” như Kế hoạch lựa chọn nhà thầu. Nguyên nhân thấy được: phiếu đã ghi sổ ngay lúc trình (V23-04). Người lập phải hủy và nhập lại từ đầu.

**V24-02 – Người duyệt không điều chỉnh được số lượng duyệt.** Khi duyệt SC-DR-2026-01463, Quản lý chỉ có Duyệt hoặc Từ chối cả phiếu; cột Duyệt không sửa được. Trang duyệt cũng không cho biết kho cấp còn bao nhiêu. Nên cho sửa SL duyệt (không vượt SL yêu cầu) và hiện tồn kho ngay cạnh.

### Vấn đề nhỏ (V24-03, Thấp)

- Ô tìm ở màn Người dùng & Quyền: gõ “test.purchaser” thì báo “Tải danh sách lỗi: format requires a mapping” và danh sách không lọc.
- Hộp Sửa quyền liệt kê 19 vai trò nhưng thiếu Purchase Officer và Item Master, và có thêm “SupplyCore Integration”.
- Lưu phân quyền xong, danh sách không tự cập nhật vai trò mới.
- Chọn vật tư trên Báo giá NCC không tự điền Đơn vị tính và Tên vật tư; Yêu cầu cấp phát thì tự điền.
- Yêu cầu cấp phát đang “Chờ duyệt” vẫn có nhãn “Bản nháp” ở thẻ bên dưới.
- Nhân viên khoa mở được danh sách 14 hợp đồng khung và toàn bộ phiếu kho, thấy cả phân hệ Nhà cung cấp, Đấu thầu, Đối soát trên menu. Cần BA xác nhận phạm vi xem của khoa.

### Đã thấy sửa

| Mã | Cách kiểm lại | Kết quả |
| --- | --- | --- |
| V22-01 (Cao) | test.purchaser mở Gộp yêu cầu vật tư sau khi mở quyền | Bộ lọc đủ; NCC được gợi ý sẵn ở cả 6 dòng. Sửa bằng cấu hình tạm, chưa phải bằng mã nguồn |
| V23-01 (một phần) | test.purchaser lập Báo giá NCC SC-BG-2026-01467 | Chọn được Đơn vị tính, lưu và trình duyệt được |

### Đạt

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| F03, từ chối | Quản lý từ chối SC-MR-2026-01466, lần đầu bỏ trống lý do | Bỏ trống thì báo “Nhập lý do từ chối”; có lý do thì phiếu thành “Bị từ chối”, lịch sử ghi đủ |
| F02-BR01 | Tài khoản vừa lập SC-BG-2026-01467 được thêm vai trò Quản lý | Báo giá của chính mình không hiện trong “Chờ tôi duyệt” |
| F03, duyệt một bậc | Quản lý duyệt SC-DR-2026-01463 | “Đã duyệt”, hiện nút “Tạo phiếu xuất kho” |
| F03, duyệt bậc 1 | Quản lý duyệt SC-KHLCNT-2026-1408 | Chuyển sang bậc 2, chờ Giám đốc |
| Luồng khoa | Vai trò Khoa lập SC-DR-2026-01468 cho Khoa Nhi | Đơn vị tính tự điền, lưu và trình duyệt được |
| Phân quyền Khoa | Vai trò Khoa đọc Đơn mua hàng, Hóa đơn, Đề nghị thanh toán, Kế hoạch LCNT, Nhà cung cấp | Đều bị từ chối (403) |

### Dữ liệu thử

- test.purchaser: đã trả về đúng một vai trò SupplyCore Purchaser.
- Còn trên hệ thống: SC-KHLCNT-2026-1408 (chờ Giám đốc), SC-DR-2026-01463 (đã duyệt, chưa xuất), SC-DR-2026-01468 và SC-BG-2026-01467 (chờ Quản lý), SC-MR-2026-01466 (bị từ chối).
- Tệp đính kèm thử: TEST-UX-bao-gia.pdf trên báo giá 01467.

### Chưa kiểm

- Các vai trò Thủ kho, Nhân viên kho, Dược, QC, Kế toán, BHYT, Đấu thầu, An toàn hóa chất, Kiểm toán trên màn hình.
- Giám đốc duyệt bậc 2 của SC-KHLCNT-2026-1408 và từ chối ở bậc 2.
- V20-04, V20-06, V21-04, V22-02, V22-03, V23-02, V23-03 sau các bản sửa mới.

## Kết quả vòng 25 (17/12/2026, 15:43–16:07): chín vai trò còn lại

Vòng này có 1 vấn đề mức trung bình và 1 nhóm mức thấp. Tài khoản test.purchaser lần lượt được đổi sang 9 vai trò: Thủ kho, Nhân viên kho, Dược, QC, Kế toán, BHYT, Đấu thầu, An toàn hóa chất, Kiểm toán; cuối vòng đã trả về Mua hàng. Trong lúc thử, máy chủ nhận một bản cập nhật mới.

### Cách thử

- Với mỗi vai trò: tải lại trang Tổng quan, ghi menu, rồi mở từng form tạo mới mà vai trò đó được phép lập, bấm “Thêm dòng” và mở từng ô chọn để xem có báo “Không có kết quả” không.
- Phần mở ô chọn chạy bằng script trong trang nên nhanh nhưng không thay được mắt người: ô chọn nằm trong dòng chi tiết có lúc chưa kịp hiện (đã thấy ở form Gói thầu), và form Kiểm tra QC không có ô nào để thử vì dữ liệu lấy từ phiếu nhập.
- Thủ kho được thử thêm trọn luồng xuất kho bằng tay.

### Kết quả theo vai trò

| Vai trò | Form đã mở | Ô chọn trống |
| --- | --- | --- |
| Thủ kho | 12: Phiếu nhập, Phiếu kho, Phiếu xin chuyển, Yêu cầu vật tư, Đề nghị mã vật tư, Đề nghị hủy, Phiếu kiểm kê, Đổi trạng thái lô, Biên bản kiểm nhập, Phiếu đánh giá NCC, Tiêu hao, Sự cố môi trường | Không |
| Nhân viên kho | 6: Phiếu nhập, Biên bản kiểm nhập, Phiếu kho, Phiếu xin chuyển, Đề nghị hủy, Đổi trạng thái lô | Không |
| Dược | 6: Yêu cầu cấp phát, Cấp phát BN, Phiếu kho, Phiếu xin chuyển, Đề nghị mã vật tư, Bệnh nhân | Không |
| QC | 5: Đổi trạng thái lô, Kiểm tra QC, Biên bản kiểm nhập, Phiếu đánh giá NCC, Sự cố môi trường | Không |
| Kế toán | 6: Hóa đơn mua, Đề nghị thanh toán, Khóa kỳ, Đơn mua hàng, Đối chiếu công nợ, Phiếu thanh toán | Không |
| BHYT | 3: Đề nghị mã vật tư, Cấu hình mã BHYT, Quy tắc định dạng mã | Không |
| Đấu thầu | 4: Kế hoạch LCNT, Gói thầu, Quyết định trúng thầu, Phụ lục hợp đồng | Không |
| An toàn hóa chất | 1: Đề nghị hủy. Phiếu kho bị chặn 403, đúng quyền | Không |
| Kiểm toán | Không được lập chứng từ nào; đọc được đơn mua, hóa đơn, thanh toán, phiếu kho, kế hoạch thầu | — |

### Đính chính V23-01

Bảng ở vòng 23 dựa trên quyền khai báo trong DocType. Đối chiếu lại bằng quyền đang có hiệu lực trên máy chủ thì chỉ 7 danh mục đã mở ở vòng 24 là thiếu thật. Các dòng nêu Nguồn tích hợp, Mẫu chấm điểm NCC, Điểm đo, Hợp đồng khung và Lô nhiều khả năng là báo nhầm; vòng này các form liên quan đều chọn được.

### Vấn đề mức trung bình

**V25-01 – Nút và form hiện theo quyền xem, không theo quyền làm.**

- Thủ kho ghi sổ được phiếu xuất SC-SE-2026-01469 và thấy nút “Hủy”. Hộp hủy mở ra, cho nhập lý do, bấm xác nhận mới báo “Không có quyền hủy Phiếu kho”.
- Kiểm toán (chỉ xem) mở được trọn form “Tạo Đơn mua hàng” có nút Lưu, và thấy nút “Tạo bản sửa đổi” trên đơn đã hủy. Bấm thì báo “Không có quyền tạo Đơn mua hàng”.
- Máy chủ chặn đúng nên không sai dữ liệu, nhưng người dùng mất công nhập rồi mới biết.
- Mong đợi: ẩn nút khi không có quyền; form tạo mới báo ngay “không có quyền lập” như đã làm với An toàn hóa chất ở Phiếu kho. Cần BA xác nhận ai được hủy phiếu xuất: nếu Thủ kho không được hủy thì thông báo nên nêu vai trò có quyền.

### Vấn đề nhỏ (V25-02, Thấp)

- Nhãn vai trò trên Tổng quan sai: Dược (Pharmacy Officer) ghi “Kiểm soát Chất lượng”; QC, BHYT, Đấu thầu, An toàn hóa chất, Kiểm toán đều ghi “Điều hành chung”; Nhân viên kho ghi “Thủ kho”.
- Menu rộng hơn việc của vai trò: BHYT và An toàn hóa chất thấy Nhà cung cấp, Dự trù & gọi hàng; Thủ kho đọc được Hóa đơn mua. Một phần do quyền đọc danh mục mới mở ở vòng 24. Cần BA chốt menu theo vai trò.
- Kế toán được lập Đơn mua hàng, Nhà cung cấp và Hợp đồng khung. Cần BA xác nhận có đúng phân nhiệm không.
- Kế toán, BHYT, Đấu thầu, An toàn hóa chất không có mục Cảnh báo trên menu.
- Form Quy tắc định dạng mã hiện giá trị thô “common\_code” và nhãn “Biểu thức kiểm tra (regex)”; form Đề nghị hủy còn “— Chọn Recall Notice —”.

### Đã thấy sửa

| Mã | Cách kiểm lại | Kết quả |
| --- | --- | --- |
| V23-02 | Thủ kho xuất kho cho SC-DR-2026-01463 | Đã cấp ghi 2, có số lô VTTH-COTTON-202806-001 |
| V23-03 | Hủy phiếu xuất SC-SE-2026-01469 bằng Administrator | Yêu cầu cấp phát tự về “Đã duyệt”, Đã cấp về 0, hiện lại nút lập phiếu xuất. Hộp hủy báo trước điều này |
| V23-05 (một phần) | Mở chứng từ đã hủy; form Kế hoạch LCNT; phiếu xuất kho | Có nút “Tạo bản sửa đổi”; Năm điền sẵn 2027; tiêu đề “Phiếu kho”, “Thường quy” thay “Routine” |

### Dữ liệu thử

- SC-SE-2026-01469: đã ghi sổ rồi hủy, tồn Kho Khoa Dược đã trả lại 2 gói.
- SC-DR-2026-01463: về “Đã duyệt”, chưa xuất.
- Không lưu chứng từ nào khi mở 43 form.
- test.purchaser: đã trả về một vai trò SupplyCore Purchaser.

### Chưa kiểm

- Giám đốc duyệt bậc 2 của SC-KHLCNT-2026-1408 và từ chối ở bậc 2.
- Trọn luồng bằng tay cho Nhân viên kho (nhận hàng), QC (kiểm nhập), Kế toán (hóa đơn, thanh toán), Đấu thầu (kết quả trúng thầu).
- V20-04, V20-06, V21-04, V22-02, V22-03, V24-01, V24-02 sau bản cập nhật mới.

## Kết quả vòng 26 (17/12/2026, 16:13–16:25): lập đơn → duyệt → nhận hàng → kiểm nhập

Vòng này có 1 vấn đề mức cao, 3 mức trung bình và 1 nhóm mức thấp. Tài khoản test.purchaser lần lượt đóng vai Giám đốc, Mua hàng, Nhân viên kho, Thủ kho, QC; Administrator duyệt đơn. Cuối vòng đã trả về vai trò Mua hàng.

### Vấn đề mức cao

**V26-01 (Cao) – Phiếu nhập cho sửa đơn giá khác đơn mua và ghi sổ được (F17-BR02)**

1. Mua hàng lập SC-PO-2026-01472 theo hợp đồng SC-FC-2026-00803: Glucose 5% 5 chai × 38.000 ₫, NaCl 0,9% 5 chai × 30.000 ₫, tổng 340.000 ₫. Administrator duyệt.
2. Thủ kho bấm “Tạo phiếu nhập” trên đơn, sửa Đơn giá dòng 1 thành 99.000, nhập số lô và hạn dùng, Lưu, bấm “Ghi nhập kho”.

- Thực tế: phiếu SC-PR-2026-01474 ghi sổ, tổng giá trị 645.000 ₫. Không có cảnh báo nào về giá, lúc lưu cũng như lúc ghi sổ.
- Hậu quả: giá trị tồn kho sai, và hóa đơn sau này đối chiếu với một phiếu nhập sai giá.
- Mong đợi: đơn giá trên phiếu nhập lấy từ đơn mua và khóa lại; thủ kho không cần và không nên sửa giá.

### Vấn đề mức trung bình

**V26-02 – Nhân viên kho không nhận hàng theo đơn được.** Vai trò Warehouse Officer được lập Phiếu nhập nhưng không có quyền đọc Đơn mua hàng: mở đơn thì báo 403, form Phiếu nhập không có nút “Lấy từ Đơn mua hàng”, ô “PO tham chiếu” báo “Tài khoản chưa được đọc danh mục đơn mua hàng — báo quản trị hệ thống cấp quyền”. Thủ kho thì làm được. Cần BA quyết: cho Nhân viên kho đọc đơn (thấy giá), hay cấp một chế độ xem đơn không có giá. Người kiểm thử chưa tự mở quyền này vì liên quan tới việc ai được xem giá mua.

Rà lại bằng quyền đang có hiệu lực trên máy chủ, còn các chỗ tương tự (chưa thử trên màn hình):

- QC: không đọc được Đơn mua hàng trên Phiếu đánh giá NCC.
- An toàn hóa chất: không đọc được Hội đồng và Lệnh thu hồi trên Đề nghị hủy.
- Nhân viên kho: không đọc được Lệnh thu hồi trên Đề nghị hủy.

**V26-03 – Nút Lưu và Ghi sổ trôi khỏi màn hình trên form dài.** Thanh tiêu đề không cố định. Trên Phiếu nhập và Biên bản kiểm nhập, nhập xong dòng chi tiết ở cuối trang thì phải cuộn ngược lên đầu mới bấm Lưu được. Nên ghim thanh nút khi cuộn.

**V26-04 – Nhận vượt số lượng đơn: hướng dẫn không làm theo được.** Nhập 6 khi đơn là 5 thì bị chặn, điều này đúng. Nhưng thông báo ghi “Tick ‘Xác nhận over-receipt’ (cần Manager) để tiếp tục” trong khi trên form không có ô nào tên như vậy, và câu lẫn tiếng Anh (“item”, “over-receipt”, “submit”, “Manager”).

### Vấn đề nhỏ (V26-05, Thấp)

- Biên bản kiểm nhập: báo “Dòng 1: chọn lý do không đạt” nhưng ô lý do nằm trong phần mở rộng của dòng, đang đóng, và trang lại nhảy tới ô “Ý kiến hội đồng”.
- Biên bản kiểm nhập: SL đạt mặc định 0 và “Không đạt” không tự tính từ SL nhận trừ SL đạt, phải gõ tay từng dòng. Cột Vật tư và ô Hội đồng chỉ hiện mã.
- Phiếu nhập: Hạn dùng bắt buộc khi ghi sổ nhưng không có dấu \*.
- Thủ kho thấy nút “Gửi đơn cho NCC” trên đơn mua hàng (cùng loại với V25-01). Chưa bấm thử vì có thể gửi email thật.
- Trang chứng từ có lúc trắng hơn 10 giây khi tải.

### Đã thấy sửa

| Mã | Cách kiểm lại | Kết quả |
| --- | --- | --- |
| V22-01 (Cao) | Mua hàng lập đơn từ hợp đồng khung, chọn Kho nhận | Chọn được kho, lưu và trình duyệt được |
| V22-04, V23-05 (một phần) | Mở đơn mua hàng | Không còn thông báo tiếng Anh về quyền; nút ghi “Gửi đơn cho NCC” khi chưa gửi |
| Ô chọn trống | Ô không đọc được danh mục | Báo rõ lý do và việc cần làm, thay cho “Không có kết quả” |

### Đạt

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| F03-BR02 | Tài khoản đã duyệt bậc 1 của SC-KHLCNT-2026-1408 được đổi sang Giám đốc | Không có nút Duyệt; ghi “Anh/chị vừa duyệt bậc trước — bậc này cần người khác”; phiếu không hiện trong “Chờ tôi duyệt” |
| Tạo phiếu nhập từ đơn | Thủ kho bấm “Tạo phiếu nhập” | Điền sẵn NCC, đơn, kho, vật tư, số lượng |
| F20 | Lưu phiếu nhập | Sinh danh mục chứng từ: thiếu Hóa đơn GTGT, cho bổ sung tới 16/01/2027 |
| Hạn dùng và lô | Ghi nhập kho khi thiếu hạn dùng; rồi nhập đủ | Thiếu thì chặn, nêu đúng dòng; đủ thì tự sinh lô DTRC-GLU5-202712-001 |
| F23 | Xem nơi hàng vào sau khi ghi sổ | Hàng vào “Kho Dịch truyền - Chờ kiểm nhập”, lô ở trạng thái chờ QC |
| F21, tổng số lượng | Biên bản kiểm nhập: đạt 4, không đạt 0, nhận 5 | Chặn: “SL đạt + không đạt phải bằng SL nhận (5)”, con trỏ về đúng dòng |
| Màn Chờ kiểm nhập | Bấm “Lập biên bản kiểm nhập” từ phiếu nhập | Tích sẵn phiếu vừa nhập, khóa phiếu của NCC khác, hiện số ngày chờ |
| F17-AC04 | Hủy phiếu nhập rồi hủy đơn | Tồn kho đảo đủ 10 đơn vị; hợp đồng về 400 và 700 |

### Dữ liệu thử

- Đã hủy: SC-PO-2026-01472, SC-PR-2026-01474. Đã xóa: BBKN-2026-0002.
- Tồn kho và số còn lại của hợp đồng đã về như trước khi thử.
- test.purchaser: đã trả về một vai trò SupplyCore Purchaser.

### Chưa kiểm

- Hội đồng xác nhận biên bản kiểm nhập, chuyển hàng sang kho chính, hóa đơn, đối chiếu ba chiều, đề nghị thanh toán. Biên bản cần ba thành viên hội đồng (Administrator, test.nguoilap, test.quanly2) xác nhận, nên cần thêm phiên đăng nhập.
- Từ chối ở bậc 2: cần ba người khác nhau, nên cần phiên đăng nhập test.executive.
- Kết quả trúng thầu bằng vai trò Đấu thầu.

## Kết quả vòng 27 (17/12/2026, 16:27–16:45): hóa đơn mua → đề nghị thanh toán → phiếu thanh toán

Vòng này có 3 vấn đề mức cao, 3 mức trung bình và 1 nhóm mức thấp. Tài khoản test.purchaser lần lượt đóng vai Kế toán và Giám đốc; Administrator duyệt các bậc còn lại. Cuối vòng đã trả về vai trò Mua hàng. Trong lúc thử, hệ thống tự tải lại hai lần do có bản cập nhật mới.

### Vấn đề mức cao

**V27-01 (Cao) – Phiếu thanh toán cho sửa số tài khoản thụ hưởng sau khi đề nghị đã được duyệt**

1. Đề nghị thanh toán SC-DNTT-2026-01202 (8.250.000 ₫, tài khoản 0021000234567 của Traphaco, đã được kế toán xác nhận) qua đủ hai bậc duyệt.
2. Kế toán bấm “Lập phiếu chi”, sửa ô “Tài khoản ngân hàng” thành 9999000111222, Lưu, Trình duyệt.
3. Người duyệt bậc 1 bấm Duyệt.

- Thực tế: phiếu SC-PE-2026-01488 ghi sổ với số tài khoản 9999000111222. Không có cảnh báo nào ở bước lưu, trình hay duyệt. Ô này là ô gõ tự do.
- Hậu quả: tiền có thể chuyển sang tài khoản khác với tài khoản mà Kế toán trưởng và Giám đốc đã duyệt.
- Mong đợi: số tài khoản trên phiếu thanh toán lấy từ đề nghị đã duyệt và khóa lại (F11-BR03, F34).

**V27-02 (Cao) – Phiếu thanh toán đã ghi sổ không hủy được**

- Hủy phiếu thanh toán SC-PE-2026-01488: “Không xóa / hủy được Phiếu thanh toán … vì Đề nghị thanh toán SC-DNTT-2026-01202 đang liên kết — xử lý chứng từ đó trước.”
- Hủy đề nghị SC-DNTT-2026-01202: “Đề nghị đã có phiếu chi — hủy phiếu chi trước.”
- Hai chứng từ chặn lẫn nhau, nên một phiếu chi ghi sai (sai ngày, sai số tài khoản, chi nhầm) không có cách đảo trên giao diện.
- Mong đợi: hủy phiếu thanh toán thì đảo bút toán, trả hóa đơn về còn nợ và trả đề nghị về “Đã duyệt”.

**V27-03 (Cao) – Form hóa đơn mua không có thuế suất VAT và không hiện tổng tiền**

- Form nhập hóa đơn chỉ có đơn giá và số lượng. Không có ô thuế suất, không hiện tiền hàng, tiền thuế, tổng thanh toán.
- Khi lưu, hệ thống tự tính VAT 10%: tiền hàng 475.000 ₫ thành công nợ 522.500 ₫. Các hóa đơn có sẵn trong hệ thống dùng cả hai mức 8% (10 hóa đơn) và 10% (5 hóa đơn), nên hóa đơn nhập tay cho hàng thuế 8% sẽ sai công nợ và sai bút toán 1331.
- Tổng tiền chỉ hiện sau khi bấm Trình duyệt, và hiện dạng làm tròn “523k ₫”. Tiền thuế không hiện ở đâu, nên bảng dòng cộng ra 475.000 ₫ còn thẻ tổng ghi 523k ₫.
- Mong đợi: có thuế suất theo dòng hoặc theo hóa đơn (F33 yêu cầu “thuế suất khớp”), hiện đủ ba số tiền chính xác tới đồng ngay trên form nháp.

### Vấn đề mức trung bình

**V27-04 – Hóa đơn lệch trong ngưỡng 5% đi vào ngõ cụt.**

1. Hóa đơn SC-PI-2026-01482 có đơn giá 26.000 so với đơn mua 25.000: lưu được, báo “3-Way mismatch: PI=485.000, PO=475.000 (2,11%)”, chuyển Giám đốc duyệt.
2. Giám đốc duyệt xong mới báo: “Đã duyệt nhưng chưa ghi sổ được: SC-E-PI-MISMATCH-EXPLANATION: Phải nhập ‘Giải trình chênh lệch’ khi 3-way match không khớp. Sửa lỗi rồi bấm Ghi sổ.”

- Form hóa đơn không có ô “Giải trình chênh lệch”, và không có nút “Ghi sổ”. Hóa đơn nằm ở “Đã duyệt — chờ ghi sổ”; cách duy nhất là rút lại và sửa giá cho khớp.
- Người lập mở lại hóa đơn không thấy lý do vì thông báo chỉ hiện một lần cho người duyệt.
- Cùng kiểu với phiếu thanh toán: số tiền khác tổng phân bổ chỉ bị bắt sau khi duyệt (“Tổng phân bổ (8250000.0) ≠ Số tiền thanh toán (9000000.0)”).
- Mong đợi: kiểm điều kiện ghi sổ ngay khi Trình duyệt; có ô giải trình trên form; lý do chưa ghi sổ được hiện cố định trên chứng từ.

**V27-05 – Ngưỡng đối chiếu ba chiều khác đặc tả (cần BA xác nhận).** F33 ghi đơn giá hóa đơn phải bằng đơn giá đơn mua, sai số làm tròn mặc định 1 đồng mỗi dòng. Hệ thống so trên tổng tiền với ngưỡng 5%: vượt 5% thì chặn, trong 5% thì cho lưu ở trạng thái lệch. Thông báo lệch cũng không chỉ ra dòng nào lệch.

**V27-06 – Phiếu thanh toán phải duyệt thêm một bậc, bởi vai trò không liên quan (cần BA xác nhận).** Sau khi đề nghị thanh toán đã qua Kế toán trưởng và Giám đốc, phiếu thanh toán lập từ đề nghị đó lại phải trình “Trưởng phòng VT / Trưởng khoa Dược (QL), dưới 50.000.000 ₫”. F34 mô tả kế toán ghi chi sau khi đề nghị được duyệt, không có bậc này.

### Vấn đề nhỏ (V27-07, Thấp)

- “Lấy từ Phiếu nhập” trên hóa đơn liệt kê cả phiếu đã có hóa đơn (12 trong 14 phiếu), không có giá trị hay số đơn mua để nhận biết.
- Đề nghị thanh toán: ô chọn hóa đơn liệt kê cả hóa đơn của NCC khác và hóa đơn nháp (chọn nhầm thì bị chặn khi lưu); thêm dòng rồi chọn hóa đơn thì Số HĐ, Hạn, Còn nợ không tự điền.
- Sau khi lưu bị lỗi, con trỏ nhảy về ô chọn đầu tiên và bung danh sách, che mất dòng đang sai.
- Còn tiếng Anh và ký hiệu nội bộ: “PI subtotal (525.000) vượt PO (475.000) quá 5%”, “Mismatch”, “Match”, “Executive”, “Manager”, “Auto”, “Auto-load PI chưa thanh toán”, “Invoices”, “Lý do thanh toán partial”, “Tiếp tục submit”.
- Hóa đơn đang Chờ duyệt vẫn mang nhãn “Bản nháp”. Nhãn “Quy tắc: Hóa đơn mua vượt ngưỡng” hiện cả khi không có quy tắc nào áp dụng.
- Giám đốc thấy nút “Lập phiếu chi” và “Gom lại hồ sơ thanh toán” (cùng loại V25-01). Bấm thì bị chặn, đúng, nhưng câu báo chỉ ghi “Kế toán lập phiếu chi”.
- Hộp hủy đề nghị thanh toán đã chi không nhắc rằng đề nghị đã chi 8.250.000 ₫.
- Lịch thanh toán ghi “phiếu nhận thiếu chứng từ” nhưng không nói thiếu chứng từ nào.
- Bổ sung V26-04: trường xác nhận nhận vượt có trong dữ liệu phiếu nhập nhưng không hiện trên form.

### Đã thấy sửa

| Mã | Cách kiểm lại | Kết quả |
| --- | --- | --- |
| V26-03 | Cuộn xuống cuối form Hóa đơn mua, Đề nghị thanh toán, Phiếu thanh toán | Tiêu đề và nút Lưu ghim ở đầu màn hình |

### Đạt

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| Hóa đơn từ phiếu nhập | Kế toán bấm “Lấy từ Phiếu nhập”, chọn SC-PR-2026-01398 | Điền NCC, đơn mua, dòng hàng; hạn thanh toán tự tính 17/03/2027 |
| Chặn hóa đơn vượt đơn | Đơn giá 30.000 so với 25.000 | Chặn lưu, nêu rõ hai số tiền |
| Lệch trong ngưỡng | Đơn giá 26.000 | Gắn trạng thái lệch 10.000 ₫, tự giữ thanh toán, chuyển Giám đốc |
| Ghi sổ hóa đơn khớp | Trình hóa đơn khớp | Nợ 152: 475.000; Nợ 1331: 47.500; Có 331: 522.500 |
| Hủy hóa đơn | Administrator hủy SC-PI-2026-01482 | Đảo đủ ba bút toán |
| F34 luồng chính 1 | Mở Lịch thanh toán | Nhóm theo NCC và theo hạn; hiện Còn nợ, Đã đề nghị, Còn đề nghị được |
| F34-E1 và F20 | Hóa đơn của phiếu nhận còn thiếu chứng từ | Không tích chọn được, có ghi lý do và link phiếu nhận |
| F34-BR01 | Đề nghị 5.000.000 cho hóa đơn còn nợ 4.125.000 | Chặn: “đề nghị 5.000.000 ₫ vượt số còn nợ 4.125.000 ₫” |
| F34-AC01, F34-BR02 | Đã đề nghị 2.000.000, lập đề nghị thứ hai 3.000.000 | Chặn, nêu số đề nghị đang mở và số còn nợ; mặc định điền đúng phần còn lại 2.125.000 |
| Hồ sơ thanh toán | Lập đề nghị từ Lịch thanh toán | Tự gom hóa đơn, phiếu nhập, biên bản giao nhận; hiện tài khoản thụ hưởng đã xác nhận |
| Duyệt hai bậc | Giám đốc duyệt bậc 2 của SC-DNTT-2026-01202 | Thấy đúng một phiếu trong “Chờ tôi duyệt”; duyệt xong hiện nút “Lập phiếu chi” và “Xuất ủy nhiệm chi (CSV)” |
| Chỉ kế toán ghi chi | Giám đốc bấm “Lập phiếu chi” | Bị chặn |
| F34-AC02 | Kế toán lập phiếu chi từ đề nghị đã duyệt | Phân bổ đúng hóa đơn; đề nghị sang “Đã chi”; hóa đơn sang đã thanh toán; Nợ 331, Có 1121: 8.250.000 |
| Cảnh báo dòng tiền | Ghi sổ phiếu chi khi TK 1121 đang âm | Có cảnh báo số dư, vẫn cho ghi |
| Rút lại, xóa nháp | Rút lại hóa đơn, phiếu chi, đề nghị; xóa nháp đề nghị | Hoạt động, lịch sử duyệt ghi lại đủ |
| Hóa đơn điện tử | Mở màn Hóa đơn điện tử đầu vào | Có vùng thả XML, trạng thái Chênh lệch và Đã tạo hóa đơn, nút Đối chiếu lại. Chưa thử tải tệp |

### Dữ liệu thử

- Đã hủy: SC-PI-2026-01482. Đã xóa: SC-DNTT-2026-01486, SC-DNTT-2026-01487.
- **Còn lại, không dọn được do V27-02:** phiếu thanh toán SC-PE-2026-01488 đã ghi sổ 8.250.000 ₫ với số tài khoản thử 9999000111222. Kéo theo đề nghị SC-DNTT-2026-01202 (có sẵn từ 15/12, đang chờ Giám đốc trước khi thử) thành “Đã chi”, và hóa đơn SC-PI-2026-00787 thành đã thanh toán.
- test.purchaser: đã trả về một vai trò SupplyCore Purchaser.

### Chưa kiểm

- Tải tệp XML hóa đơn điện tử (cần tệp mẫu đúng định dạng), đối chiếu công nợ NCC (F35), xuất bút toán (F36), tệp ủy nhiệm chi CSV và mẫu in.
- V26-01 (đơn giá trên phiếu nhập) sau bản cập nhật mới.
- Hội đồng xác nhận biên bản kiểm nhập, từ chối ở bậc 2, kết quả trúng thầu: như vòng 26.

## Kết quả vòng 28 (17/12/2026, 16:47–17:00): từ chối ở bậc 2, hội đồng kiểm nhập, kiểm lại sau bản cập nhật

Vòng này có 1 vấn đề mức cao, 4 mức trung bình và 1 nhóm mức thấp. Trình duyệt thứ hai đăng nhập test.quanly2 (Quản lý, Giám đốc, Thành viên hội đồng); Administrator lập chứng từ.

### Vấn đề mức cao

**V28-01 (Cao) – Người duyệt từ chối rồi tự sửa, tự trình lại và tự duyệt chứng từ của người khác**

1. Yêu cầu cấp phát SC-DR-2026-01468 do test.purchaser lập, xin 3 gói bông, chờ Quản lý duyệt.
2. test.quanly2 bấm Từ chối, nhập lý do.
3. Ngay sau đó test.quanly2 thấy form ở chế độ sửa, có nút Lưu và “Trình lại”. Sửa số lượng 3 thành 30, Lưu, Trình lại, rồi Duyệt.

- Thực tế: yêu cầu thành “Đã duyệt” với số lượng 30. Một mình test.quanly2 làm cả ba việc; người lập không tham gia.
- Với chứng từ hai bậc (SC-KHLCNT-2026-1408) cũng trình lại và duyệt được bậc 1; bậc 2 thì bị chặn đúng.
- Hậu quả: với mọi quy tắc một bậc, người duyệt đổi được nội dung (số lượng, giá, NCC) rồi tự phê duyệt. Quy tắc F02-BR01 mất tác dụng.
- Mong đợi: chứng từ bị từ chối chỉ người lập sửa và trình lại được; người trình lại không được duyệt.

*Cập nhật 17:25:* kiểm lại với báo giá SC-BG-2026-01467. Sau khi test.nguoilap từ chối, màn hình chỉ còn chế độ xem, không còn nút Lưu và “Trình lại”. Đã sửa trên giao diện; chưa kiểm được phía máy chủ.

### Vấn đề mức trung bình

**V28-02 – Thành viên hội đồng không có nơi thấy biên bản đang chờ mình xác nhận.** Biên bản BBKN-2026-0002 ở trạng thái “Chờ xác nhận hội đồng” không xuất hiện trong “Chờ tôi duyệt” của test.quanly2. Phải biết số biên bản và tự mở mới thấy nút “Xác nhận biên bản”.

**V28-03 – Chủ tịch hội đồng không có nút xác nhận, và câu báo đếm không khớp.** Administrator là Chủ tịch (đồng thời là người lập biên bản) không có nút “Xác nhận biên bản”. Khi ghi sổ, hệ thống báo “Mới 1/3 thành viên xác nhận. Còn chờ: Test Người lập (UX) (Thư ký)”: đếm thiếu hai người nhưng chỉ nêu một tên. Không rõ Chủ tịch xác nhận bằng cách nào.

*Đính chính 17:25 cho V28-03:* đây là thiết kế chứ không phải lỗi. Chủ tịch ký sau cùng: nút “Xác nhận và ký biên bản (Chủ tịch)” chỉ hiện khi các thành viên khác đã xác nhận đủ, và ký xong thì biên bản ghi sổ ngay. Phần còn lại của vấn đề là màn hình của Chủ tịch không có dòng nào cho biết đang chờ ai, nên hạ xuống mức thấp.

**V28-04 – Biên bản đang chờ hội đồng vẫn sửa và xóa được.** Sau khi gửi hội đồng và đã có một thành viên xác nhận, form vẫn cho sửa SL đạt, kết quả, xóa thành viên chưa xác nhận rồi Lưu (đã thử, lưu được), và “Xóa nháp” xóa luôn biên bản cùng xác nhận đã có. Mong đợi: khóa nội dung khi đã gửi hội đồng; muốn sửa phải rút lại và các xác nhận cũ mất hiệu lực.

*Cập nhật 17:25 cho V28-04:* đã thấy sửa. Biên bản đang chờ hội đồng chỉ còn nút “Rút lại để sửa” (có ghi rõ các xác nhận cũ mất hiệu lực) và nút xác nhận; không còn Lưu, Xóa nháp, Ghi sổ. Cột Kết quả cũng đã tự điền “Đạt” khi SL đạt bằng SL nhận.

**V28-05 – Hủy phiếu nhập không trả trạng thái đơn mua.** Sau khi hủy phiếu nhập duy nhất SC-PR-2026-01496, đơn SC-PO-2026-01494 vẫn mang nhãn “Đã nhận đủ” trong khi thẻ Đã nhận ghi 0 (0,0%), và trên màn hình đơn không còn nút “Tạo phiếu nhập”. Nhập sai rồi hủy thì không nhập lại theo đơn đó được.

### Vấn đề nhỏ (V28-06, Thấp)

- Thông báo lỗi không tự tắt: câu “Nhập lý do từ chối” còn nằm trên màn hình nhiều phút, sau khi thao tác đã thành công.
- Khi hệ thống tự tải lại, trang trắng 10–20 giây và thanh menu chỉ còn ba mục (Tổng quan, Chờ tôi duyệt, Báo cáo & cảnh báo). Một lần hộp duyệt đang mở bị mất giữa chừng.
- Biên bản kiểm nhập: phải chọn “Đạt” bằng tay cho từng dòng dù SL đạt bằng SL nhận; cột Vật tư và ô Hội đồng vẫn hiện mã.
- V21-04 còn mở: tài khoản Quản lý vẫn thấy nhóm menu Quản trị (Cấu hình hệ thống, Người dùng & Quyền, Quy tắc duyệt).

### Đã thấy sửa

| Mã | Cách kiểm lại | Kết quả |
| --- | --- | --- |
| V26-01 (Cao) | Tạo phiếu nhập từ đơn SC-PO-2026-01494 | Ô Đơn giá chỉ đọc, phiếu ghi sổ đúng 340.000 ₫. Mới kiểm trên giao diện, chưa kiểm được phía máy chủ |
| V26-05 (một phần) | Form Phiếu nhập và Biên bản kiểm nhập | Hạn dùng có dấu \*; SL đạt mặc định bằng SL nhận; “Không đạt tự tính khi lưu” |
| V24-02 | Người duyệt mở yêu cầu cấp phát chờ duyệt | Có nút “Điều chỉnh SL duyệt”. Chưa thử bấm |
| Tổng tiền làm tròn | Mở đơn mua hàng | Dưới “340k ₫” có thêm số chính xác 340.000 ₫ |

### Đạt

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| Từ chối ở bậc 2 | test.quanly2 (Giám đốc) từ chối SC-KHLCNT-2026-1408 | Bắt buộc lý do; chứng từ về “Bị từ chối”; lịch sử ghi đủ người, giờ, lý do |
| F03-BR02 | test.quanly2 duyệt bậc 1 rồi mở lại | Không có nút duyệt bậc 2 |
| Cảnh báo cho người duyệt | Mở đơn mua của NCC thiếu giấy tờ | Hiện rõ giấy tờ nào thiếu và việc vẫn phát hành được theo cấu hình |
| Ô bắt buộc | Lưu đơn mua thiếu SL dòng 2 | Báo đúng dòng, tô đỏ và đưa con trỏ vào ô thiếu |
| Gửi hội đồng | Gửi biên bản khi chưa chọn kết quả dòng | Chặn: “Nhập kết quả cho dòng 1, 2 trước khi gửi hội đồng” |
| Xác nhận của thành viên | test.quanly2 bấm “Xác nhận biên bản” | Chọn Đồng ý hoặc bảo lưu, bảo lưu thì bắt buộc nội dung; xác nhận được ghi lại |
| Đủ hội đồng mới ghi sổ | Ghi sổ khi mới 1 trong 3 người xác nhận | Chặn; bớt thành viên cũng không qua được vì cần đủ 3 xác nhận |
| F17-AC04 | Hủy phiếu nhập rồi hủy đơn | Hợp đồng về 400 và 700 |

### Dữ liệu thử

- Đã hủy: SC-PO-2026-01494, SC-PR-2026-01496, SC-DR-2026-01468. Đã xóa: BBKN-2026-0002.
- SC-KHLCNT-2026-1408: đã qua một lần từ chối và trình lại, hiện lại chờ Giám đốc bậc 2 như trước khi thử.
- Không đổi vai trò của tài khoản nào trong vòng này.

### Chưa kiểm

- Hội đồng xác nhận đủ, chuyển hàng từ kho chờ kiểm nhập sang kho chính: cần thêm xác nhận của test.nguoilap.
- V26-01 phía máy chủ; nút “Điều chỉnh SL duyệt”.
- Kết quả trúng thầu, tệp XML hóa đơn điện tử, đối chiếu công nợ, xuất bút toán: như vòng 27.

## Yêu cầu cho dev: Administrator làm nhiều vai khi kiểm thử

**Yêu cầu.** Trên môi trường thử, Administrator cần thao tác được ở mọi vai trong một luồng (lập, duyệt từng bậc, xác nhận hội đồng, ghi chi) để kiểm thử đi một mạch từ đầu đến cuối.

*Cập nhật 17:40:* dev đã làm theo cách ưu tiên. Administrator có nút “Thao tác thay” ở góc dưới bên trái, chọn tài khoản và lý do, không cần mật khẩu. Trong lúc thay vai có dải báo cố định “Môi trường thử: Administrator đang thao tác thay cho …” kèm nút “Trở lại Administrator”, và lịch sử duyệt ghi “Administrator thao tác thay cho Kế toán trưởng”. Các quy tắc tách vai vẫn áp dụng. Điều kiện “chỉ có trên môi trường thử” người kiểm thử không tự kiểm được, cần dev xác nhận.

**Lý do.** Hệ thống đang chặn đúng theo đặc tả việc một người làm hai vai, nên nhiều luồng cần 3 người khác nhau. Người kiểm thử chỉ có 2 phiên đăng nhập, nên ba vòng 26, 27, 28 đều phải dừng giữa chừng để chờ đăng nhập tài khoản khác.

| Luồng | Số người cần | Quy tắc đang chặn |
| --- | --- | --- |
| Chứng từ duyệt một bậc | 2 | Người lập không tự duyệt (F02-BR01) |
| Chứng từ duyệt hai bậc, đề nghị thanh toán | 3 | Một người không duyệt hai bậc liên tiếp (F03-BR02) |
| Biên bản kiểm nhập | 3 | Cần đủ 3 thành viên hội đồng xác nhận, Chủ tịch ký sau cùng |
| Từ đơn mua đến phiếu chi | 3 trở lên | Cộng các quy tắc trên, và chỉ kế toán lập phiếu chi |

**Cách làm đề xuất (ưu tiên): Administrator thao tác thay một tài khoản.**

- Administrator chọn một tài khoản thử và làm việc dưới tên tài khoản đó, không cần mật khẩu, rồi bấm một nút để trở lại Administrator.
- Mọi quy tắc tách vai vẫn chạy như thật, nên vẫn kiểm được chính các quy tắc đó.
- Lịch sử duyệt ghi rõ “Administrator thao tác thay cho \<tài khoản>”.
- Frappe bản mới có sẵn chức năng Impersonate dành cho Administrator; dev kiểm tra bản đang dùng có bật được và đưa lên giao diện SupplyCore được không.

**Cách thứ hai (nhanh hơn, kém hơn): chế độ kiểm thử bỏ qua tách vai.**

- Một cấu hình cho phép Administrator tự duyệt chứng từ mình lập, duyệt hai bậc liên tiếp và xác nhận thay các thành viên hội đồng.
- Điểm yếu: khi bật thì không còn kiểm được các quy tắc tách vai, nên vẫn cần một lượt kiểm riêng với tài khoản thật.

**Điều kiện bắt buộc cho cả hai cách.**

- Chỉ có trên môi trường thử; bản chạy thật không có đường nào bật lên.
- Mặc định tắt; khi bật có dải báo hiệu cố định trên màn hình.
- Mọi thao tác thay vai đều ghi nhật ký: ai, thay cho ai, lúc nào, chứng từ nào.

**Việc đang chờ yêu cầu này.** Biên bản kiểm nhập BBKN-2026-0002 đã có 1 trong 3 xác nhận, còn chờ test.quanly2 rồi Chủ tịch ký. Các chứng từ thử SC-PO-2026-01504 và SC-PR-2026-01506 được giữ lại để đi nốt bước chuyển hàng từ kho chờ kiểm nhập sang kho chính.

## Kết quả vòng 29 (17/12/2026, 17:37–17:50): trọn luồng từ đơn mua đến phiếu chi

Vòng này không có vấn đề mức cao mới. Có 2 vấn đề mức trung bình và 1 nhóm mức thấp. Toàn bộ thao tác làm trên trình duyệt Administrator, dùng “Thao tác thay” cho Kế toán trưởng và test.quanly2; trình duyệt thứ hai giữ test.nguoilap.

### Đã thấy sửa

| Mã | Cách kiểm lại | Kết quả |
| --- | --- | --- |
| V27-01 (Cao) | Lập phiếu chi từ đề nghị đã duyệt | Ô “Tài khoản thụ hưởng” chỉ đọc, ghi “Theo đề nghị thanh toán đã duyệt” |
| V27-02 (Cao) | Hủy phiếu chi SC-PE-2026-01523 và phiếu kẹt SC-PE-2026-01488 | Hủy được; đề nghị về “Đã duyệt”, số còn nợ của hóa đơn trả lại đủ |
| V27-03 (Cao) | Lập hóa đơn từ phiếu nhập, chọn thuế 8% | Có ô “Thuế suất GTGT” bắt buộc (0, 5, 8, 10%); hiện Tiền hàng 340.000, Thuế 27.200, Tổng 367.200; bút toán đúng |
| V27-04 (phần phiếu chi) | Số tiền 400.000 khác phân bổ 367.200, bấm Trình duyệt | Chặn ngay khi trình, câu báo rõ hai số tiền |
| V27-06 | Trình phiếu chi lập từ đề nghị đã duyệt | Không còn bậc duyệt thêm, ghi sổ ngay |
| V27-07 (một phần) | Form hóa đơn và phiếu chi | “Lấy từ Phiếu nhập” chỉ còn phiếu chưa có hóa đơn; nút đổi thành “Lấy hóa đơn chưa thanh toán của NCC”; “Khớp” thay “Match” trên form; cảnh báo số dư đã là tiếng Việt |
| V28-02 | Thao tác thay test.quanly2, mở “Chờ tôi duyệt” | Có dòng BBKN-2026-0002, bậc “Thành viên hội đồng” |
| V28-05 | Hủy phiếu nhập SC-PR-2026-01506 rồi mở đơn | Đơn về “Đã duyệt”, có lại nút “Tạo phiếu nhập” |
| V28-06 (một phần) | Hệ thống tự tải lại | Có thông báo “Đã có bản cập nhật mới — đang tải lại…” |

V28-01 và V28-04 đã ghi ở phần cập nhật 17:25 của vòng 28.

### Vấn đề mức trung bình

**V29-01 – Hủy phiếu chi xong, hóa đơn vẫn mang trạng thái “Đã thanh toán”.** Sau khi hủy SC-PE-2026-01488, hóa đơn SC-PI-2026-00787 còn nợ đủ 8.250.000 ₫ nhưng danh sách Hóa đơn mua vẫn ghi “Đã thanh toán”. Màn chi tiết thì hiện đúng “Chờ thanh toán”. Hai màn hình nói hai điều khác nhau về cùng một hóa đơn.

**V29-02 – Biên bản kiểm nhập đã ký nhưng phiếu nhập chưa cập nhật theo.** Sau khi BBKN-2026-0002 được ký và hàng đã sang kho chính, phiếu nhập SC-PR-2026-01506 vẫn hiện nút chính “Lập biên bản kiểm nhập”, và mục “Kiểm tra QC” vẫn ghi “Chờ KCS” cho cả hai dòng trong khi mục “Lô đã nhập” ghi “Đạt”.

### Vấn đề nhỏ (V29-03, Thấp)

- Form hóa đơn: Tiền hàng, Tiền thuế, Tổng thanh toán hiện 0 cho tới khi bấm Lưu, kể cả khi đã có dòng hàng và đã chọn thuế suất.
- Màn xem hóa đơn vẫn làm tròn “367k ₫” và còn chữ “Match”.
- Chứng từ nhận hàng thuộc loại chặn thanh toán (Hóa đơn GTGT) tích “đã có” được chỉ với số chứng từ, không cần tệp đính kèm. Cần BA xác nhận có đúng ý F20 không.
- Lập đơn từ hợp đồng khung SC-FC-2026-00803 báo “Vật tư ngoài nhóm hàng Công ty CP Dược Hậu Giang được phép cung cấp” cho chính hai mặt hàng của hợp đồng đó.
- Trang “Tạo phiếu nhập” mở từ đơn mua trắng gần 30 giây.
- Thao tác thay: muốn đổi sang tài khoản khác phải “Trở lại Administrator” trước, mỗi lần tải lại trang khoảng 10 giây. Cho đổi thẳng giữa các tài khoản sẽ nhanh hơn.

### Đạt

| Bước | Chứng từ | Người thao tác | Kết quả |
| --- | --- | --- | --- |
| Lập và duyệt đơn | SC-PO-2026-01504 | Administrator lập, test.nguoilap duyệt | Đã duyệt, 340.000 ₫ |
| Nhập kho | SC-PR-2026-01506 | Administrator | Đơn giá khóa theo đơn; hàng vào kho chờ kiểm nhập |
| Biên bản kiểm nhập | BBKN-2026-0002 | test.nguoilap lập và xác nhận; test.quanly2 xác nhận; Administrator ký với vai Chủ tịch | Nút của Chủ tịch chỉ hiện khi hai thành viên kia đã xác nhận; ký xong ghi sổ ngay |
| Chuyển kho sau kiểm nhập | SC-SE-2026-01512, SC-SE-2026-01515 | Tự động | 10 đơn vị từ “Kho Dịch truyền - Chờ kiểm nhập” sang “Kho Dịch truyền”; lô thành “Đạt”; phiếu nhập ghi ngày nhập chính thức |
| Hóa đơn | SC-PI-2026-01518 | Administrator | Khớp ba chiều; Nợ 152: 340.000; Nợ 1331: 27.200; Có 331: 367.200 |
| F20 và F34-E1 | Lịch thanh toán | Administrator | Hóa đơn bị khóa cho tới khi bổ sung chứng từ nhận hàng, sau đó chọn được |
| Đề nghị thanh toán | SC-DNTT-2026-01522 | Administrator lập; Kế toán trưởng duyệt bậc 1; test.quanly2 duyệt bậc 2 | Đã duyệt; người lập thấy dòng “Người lập không được tự duyệt chứng từ của mình” |
| Phiếu chi (F34-AC02) | SC-PE-2026-01523 | Administrator | Ghi sổ Nợ 331, Có 1121: 367.200; đề nghị sang “Đã chi” |
| Hủy ngược | Cả chuỗi trên | Administrator | Phiếu chi, đề nghị, hóa đơn, biên bản, phiếu nhập, đơn đều hủy được theo thứ tự. Hủy biên bản thì hàng quay về kho chờ kiểm nhập và phiếu nhập về chờ QC; hợp đồng về 400 và 700 |

### Dữ liệu thử

- Đã hủy toàn bộ chuỗi vòng này: SC-PO-2026-01504, SC-PR-2026-01506, BBKN-2026-0002, SC-PI-2026-01518, SC-DNTT-2026-01522, SC-PE-2026-01523.
- Đã hủy phiếu chi kẹt từ vòng 27: SC-PE-2026-01488. Đề nghị SC-DNTT-2026-01202 về “Đã duyệt”, chưa chi; hóa đơn SC-PI-2026-00787 còn nợ 8.250.000 ₫.
- Báo giá SC-BG-2026-01467 đang ở trạng thái bị từ chối (do kiểm lại V28-01).
- Không đổi vai trò của tài khoản nào.

### Chưa kiểm lại

- V27-04 phần hóa đơn lệch trong ngưỡng (ô giải trình chênh lệch) và V27-05.
- V26-01 và V28-01 phía máy chủ.
- Kết quả trúng thầu, tệp XML hóa đơn điện tử, đối chiếu công nợ NCC, xuất bút toán.

## Kết quả vòng 30 (17/12/2026, 17:52–18:12): rà toàn hệ thống trong vai người dùng bệnh viện

Vòng này có 1 vấn đề mức cao, 5 mức trung bình và 1 nhóm mức thấp. Mọi thao tác làm bằng tài khoản Administrator, dùng “Thao tác thay” cho Điều dưỡng (dieuduong.truong), Trưởng phòng VT (truongphong.vattu) và Thủ kho (thukho.trungtam). Trình duyệt thứ hai (test.nguoilap) dùng để kiểm tìm kiếm, cảnh báo và bố cục.

### Phạm vi đã rà

| Phần | Cách kiểm | Kết quả |
| --- | --- | --- |
| 55 màn hình phân hệ và chức năng | Mở lần lượt, ghi thời gian tải, lỗi script, chữ báo lỗi | Không màn hình nào trắng hay lỗi script; trung bình 2,9 giây; riêng Báo cáo kho mất 15 giây |
| 85 danh sách | Mở lần lượt | 77 danh sách mở trong khoảng 1,2 giây; 8 danh sách báo lỗi (V30-05) |
| Tìm kiếm toàn cục | 10 từ khóa | Tìm được vật tư (gõ không dấu vẫn ra), NCC, đơn mua theo số; chưa tìm được hai loại chứng từ (V30-07) |
| Trung tâm cảnh báo | Mở, đọc 11 cảnh báo | Lọc theo trạng thái và mức; có nút Xử lý, Tạm ẩn, Phân công; mỗi cảnh báo có link tới chứng từ |
| Giao diện tối | Bật trên trang Cảnh báo và trang 403 | Chữ và nút đọc rõ |
| Màn hình hẹp 390 px | Trang Chờ tôi duyệt, form Yêu cầu cấp phát | Menu thu vào nút, form về một cột, không tràn ngang |
| Luồng cấp phát | Ba vai, một chứng từ | Đi hết, xem bảng Đạt bên dưới |

### Vấn đề mức cao

**V30-01 (Cao) – Mở thẳng đường dẫn khi máy chủ chậm thì báo “403 — Không có quyền” và kẹt ở đó**

1. Tài khoản test.nguoilap có quyền xem Cảnh báo (menu có mục “Cảnh báo 11”).
2. Lúc máy chủ đang bận, mở thẳng địa chỉ `/supplycore/alerts`.

- Thực tế: hiện trang “403 — Không có quyền. Tính năng “Cảnh báo” không nằm trong phạm vi quyền của bạn. Role hiện tại: — chưa load —”. Menu bên trái chỉ còn ba mục. Chờ thêm 8 giây trang vẫn ở nguyên đó. Mở lại địa chỉ lần hai thì vào bình thường.
- Nguyên nhân nhìn từ ngoài: trang quyết định quyền trước khi tải xong vai trò của người dùng.
- Hậu quả: người dùng bấm F5, mở link từ thông báo hay từ dấu trang sẽ tưởng mình bị mất quyền. Hiện tượng “trang trắng, menu còn ba mục” đã gặp ở các vòng 28, 29 là cùng một gốc.
- Mong đợi: chờ tải xong vai trò rồi mới kiểm quyền; nếu tải chậm thì hiện “Đang tải” và tự thử lại.

### Vấn đề mức trung bình

**V30-02 – Ai cũng chọn được “Xem đầy đủ (Giám đốc)” trên Tổng quan.** Ô chọn vai trò ở đầu trang Tổng quan của Điều dưỡng có các lựa chọn “Xem đầy đủ (Giám đốc)”, “Vai trò Quản lý”, “Vai trò Kế toán”. Chọn “Xem đầy đủ” thì Điều dưỡng thấy Giá trị tồn kho 108,2 tr, Chi phí mua kỳ này và Công nợ NCC. Chỉ nên cho chọn các vai trò mà tài khoản đang có.

**V30-03 – Lối tắt trên Tổng quan dẫn sai chỗ.**

- Điều dưỡng bấm “Tạo yêu cầu vật tư” thì tới danh sách Yêu cầu vật tư (14 phiếu của mọi kho), không phải form Yêu cầu cấp phát.
- Thủ kho bấm “Cấp phát FEFO” thì tới danh sách Phiếu kho chung (29 phiếu). Thủ kho không có danh sách “yêu cầu đã duyệt, chờ xuất”; phải tự vào Yêu cầu cấp phát và dò từng phiếu.

**V30-04 – Yêu cầu cấp phát không gắn với khoa của người lập (cần BA xác nhận).** Ô “Khoa yêu cầu” để trống và cho chọn bất kỳ khoa nào trong danh mục, kể cả Ban Giám đốc hay Phòng CNTT. Danh sách Yêu cầu cấp phát của Điều dưỡng hiện phiếu của mọi khoa. Mong đợi: điền sẵn khoa của người lập và chỉ hiện phiếu của khoa đó.

**V30-05 – Tám danh sách báo “DocType không tồn tại”.** Dữ liệu có trên máy chủ nhưng giao diện không mở được: Kế hoạch mua sắm (Procurement Plan, đang có 1 bản ghi), Release Order, QC Checklist Template, Batch Expiry Alert, FEFO Picker Rule, Putaway Rule, SC HIS Warehouse Map, SC Integration Log (4 bản ghi). Form Kế hoạch lựa chọn nhà thầu có ô chọn “Kế hoạch mua sắm” trỏ tới loại đầu tiên. Cần dev quyết định thêm màn hình hay bỏ hẳn, và thay câu báo bằng tiếng Việt dễ hiểu.

**V30-06 – Người yêu cầu không biết vì sao số lượng bị giảm.** Trưởng phòng VT giảm SL duyệt từ 2 xuống 1 và nhập lý do. Điều dưỡng mở lại phiếu chỉ thấy “SL YC 2, Duyệt 1”; lý do có lưu nhưng không hiện trên màn hình.

### Vấn đề nhỏ (V30-07, Thấp)

- Tìm kiếm toàn cục không ra Biên bản kiểm nhập (gõ “BBKN”) và Đề nghị thanh toán (gõ “SC-DNTT”). Kết quả đơn mua hiện mã NCC thay vì tên. Trên màn hình hẹp không có ô tìm kiếm.
- Ô chọn: gõ “Nhi” rồi Enter thì chọn “Khoa Truyền nhiễm”, không phải “Khoa Nhi”. Kết quả khớp nguyên từ nên đứng đầu.
- Còn tiếng Anh: “Routine” (cột Mục đích của danh sách Yêu cầu cấp phát), “In Transit” (Luân chuyển nội bộ), “Bank Transfer” (danh sách Phiếu thanh toán), “Dispensing Request SC-DR-…” (ô Mục đích trên phiếu xuất), “Role hiện tại” và “Dashboard” (trang 403).
- Cùng một trạng thái có hai tên: “Đã phát hành” ở danh sách, “Đã xuất kho” ở trang chi tiết.
- Người yêu cầu và người được phân công hiện địa chỉ email thay vì họ tên.
- Form Yêu cầu cấp phát không cho khoa thấy tồn khả dụng của kho cấp khi chọn vật tư; người duyệt thì có cột “Kho cấp còn”.
- Phiếu xuất kho cho bông vẫn hiện hai ô về hóa chất kiểm soát đặc biệt.
- Trang Cảnh báo tô sáng hai mục menu cùng lúc.
- Trên màn hình hẹp, mã chứng từ bị ngắt thành ba dòng.

### Đã thấy sửa

| Mã | Cách kiểm lại | Kết quả |
| --- | --- | --- |
| V24-02 | Trưởng phòng VT bấm “Điều chỉnh SL duyệt” | Có ô số lượng, dòng “Kho cấp còn 41” và lý do bắt buộc; lưu được SL duyệt 1 |
| V29-03 (một phần) | Thao tác thay | Có thêm nút “Đổi tài khoản”, chuyển thẳng giữa các tài khoản |

### Đạt

| Bước | Người thao tác | Kết quả |
| --- | --- | --- |
| Lập yêu cầu cấp phát SC-DR-2026-01539 | Điều dưỡng | Gõ “bong” không dấu ra đúng Bông y tế; đơn vị tính tự điền; lưu và trình được |
| Duyệt | Trưởng phòng VT | Thấy tồn kho cấp, điều chỉnh 2 xuống 1, duyệt |
| Xuất kho SC-SE-2026-01541 | Thủ kho | “Lập / mở phiếu xuất kho” điền sẵn kho, vật tư, số lượng đã duyệt; lô tự chọn theo hạn dùng gần nhất |
| Sau ghi sổ | Hệ thống | Yêu cầu chuyển “Đã xuất kho”, đã cấp 1 trên 1; tồn kho cấp từ 41 còn 40 |
| Hủy phiếu xuất | Administrator | Yêu cầu về “Đã duyệt”, đã cấp về 0 |
| Thiếu ô bắt buộc | Lưu hóa đơn trống | Báo đủ danh sách ô thiếu: NCC, Thuế suất GTGT |

### Dữ liệu thử

- Đã hủy: SC-DR-2026-01539, SC-SE-2026-01541.
- Nháp SC-DR-2026-01543 (Khoa Dược) xuất hiện trong lúc kiểm, không phải do người kiểm thử tạo.
- Trình duyệt thứ hai đã trả về giao diện sáng. Không đổi vai trò của tài khoản nào.

### Chưa rà trong vòng này

- Chuyển kho và xác nhận nhận hàng, kiểm kê, tủ trực, hủy vật tư.
- Kết quả trúng thầu và phụ lục hợp đồng.
- Đối chiếu công nợ NCC, xuất bút toán, tệp XML hóa đơn điện tử, mẫu in.
- Hóa đơn lệch giá trong ngưỡng (V27-04 phần hóa đơn): đã thử lại nhưng phiếu nhập dùng để thử không còn trong danh sách nguồn.
- Các form tạo mới: đã quét ở vòng 25, chưa quét lại sau các bản cập nhật hôm nay.

## Kết quả vòng 31 (17/12/2026, 18:04–18:28): kiểm thử tự động — kiểm lại bản sửa, kế toán, đấu thầu

Vòng này do một tác tử kiểm thử chạy trong phiên dev thực hiện bằng trình duyệt tự động, dùng “Thao tác thay” cho Kế toán, Khoa, Trưởng phòng VT, Thủ kho, Đấu thầu. Có 3 vấn đề mức trung bình và 7 mức thấp.

### Vấn đề mức trung bình

**V31-01 – Hóa đơn chưa trả tiền: chi tiết ghi “Chờ thanh toán”, danh sách ghi “Đã duyệt” (V29-01 mới sửa một nửa).** SC-PI-2026-00787 (phiếu chi SC-PE-2026-01488 đã hủy): trang chi tiết đúng, còn phải trả 8.250.000; cột Trạng thái trong danh sách Hóa đơn mua ghi “Đã duyệt”. Mong đợi: danh sách ghi “Chờ thanh toán” như trang chi tiết.

**V31-02 – Xuất bút toán bị chặn, và chỉ biết sau khi đã xác nhận “không sửa được”.** Kế toán tạo SC-XBT-2026-01545 (01–17/12, TT 99/2025, loại Tạm), bấm Kiểm tra thì thông báo xanh “Đã thực hiện”; cảnh báo “Ánh xạ chưa được KTT xác nhận: 1121, 1331, 152, 331, 642” nằm trong ô Kiểm tra phía dưới. Bấm Xuất file, xác nhận xong mới bị chặn với cùng câu đó; câu không chỉ tới màn Ánh xạ tài khoản và không nói Kế toán trưởng là người xác nhận. Cả 14 ánh xạ đang “Chờ KTT”, nên chưa xuất được bút toán nào. Cần BA xác nhận loại “Tạm” có phải chặn không.

**V31-03 – Gói thầu “Đang đánh giá” vẫn mở sửa và có nút Xóa.** SC-GT-2026-1068 (vai Đấu thầu): mọi ô gồm hình thức, SL, đơn giá dự toán đều sửa được trên form, có nút Lưu và Xóa (không lưu thử). Mong đợi: khóa các căn cứ chấm thầu và không cho xóa khi gói đã phát hành hồ sơ.

### Vấn đề nhỏ (V31-04 đến V31-10, Thấp)

- V31-04: danh sách Hóa đơn mua còn “Partly Paid” (SC-PI-2026-00783).
- V31-05: hộp “Lấy từ chứng từ nguồn” ghi “Tạo hoá đơn từ phiếu nhập (3-way match)”.
- V31-06: hóa đơn lấy từ phiếu nhập không tự điền thuế suất.
- V31-07: ô “Giải trình chênh lệch” chỉ hiện sau lần Lưu đầu; form hóa đơn không hiện số đơn mua.
- V31-08: Kết quả lựa chọn nhà thầu: “Người ký”, “Quyết định (scan)” bắt buộc khi ghi nhận nhưng không có \*; “Hợp đồng đã tạo” sửa được; gợi ý “Chưa có mã…” vẫn hiện khi đã chọn vật tư.
- V31-09: còn mã nội bộ “email PF-11”, “Mẫu F36”; bảng liên quan của phiếu nhập hiện mã NCC thay tên.
- V31-10: nút nổi “Thao tác thay” che nội dung trên màn hẹp; thông báo lỗi che nút “Đổi tài khoản”; 3–4 giây đầu sau khi đổi vai menu còn ba mục và avatar vai cũ.

### Đã thấy sửa

| Mã | Cách kiểm lại | Kết quả |
| --- | --- | --- |
| V29-02 | SC-PR-2026-01398 (BBKN-2026-0001 đã ký) | Không còn nút Lập biên bản; Kiểm tra QC hai lô “Đạt” |
| V29-03 | Hóa đơn mới: 10 × 100.000, đổi thuế 10% → 5%, SL 20 | Tiền hàng, thuế, tổng cập nhật ngay |
| V27-04 | SC-PI-2026-01540, đơn giá 25.500 so với 25.000 | Có ô Giải trình chênh lệch, chặn khi Trình duyệt, nêu dòng lệch |
| V24-02 | SC-DR-2026-01543, Trưởng phòng VT điều chỉnh | Hiện “Kho cấp còn 57”; 8 > 6 bị chặn; 4 được nhận |
| V28-01 | Trưởng phòng VT từ chối SC-DR-2026-01543 | Người duyệt không còn Lưu / Trình lại / Duyệt; người lập có Trình lại |
| V26-01 | Thủ kho tạo phiếu nhập từ SC-PO-2026-00734 | Ô Đơn giá chỉ đọc |

### Đạt

| Luồng | Cách thử | Kết quả |
| --- | --- | --- |
| Nhập kết quả trúng thầu | Đấu thầu bấm trên SC-GT-2026-1068 | Mở lại bản nháp SC-KQLCNT-2026-1074, không tạo trùng |
| Hóa đơn điện tử đầu vào | Kế toán mở /einvoice, SC-HDDT-2026-01201 | Màn tiếng Việt, có Đối chiếu lại, Xử lý chênh lệch |
| Đối chiếu công nợ NCC | /supplier-recon, SC-DCCN-2026-01205 | Số liệu khớp tuổi nợ |
| Xuất bút toán – kiểm tra | SC-XBT-2026-01545 | 60 bút toán, Nợ = Có = 115.052.200 |
| Tách quyền ánh xạ | Kế toán mở Ánh xạ tài khoản | Nút “KTT xác nhận” khóa với Kế toán |

### Dữ liệu thử

- Đã tạo rồi xóa: SC-PI-2026-01540, SC-DR-2026-01543 (TEST AUTO v30), SC-XBT-2026-01545. Chỉ mở xem: SC-GT-2026-1068, SC-KQLCNT-2026-1074, SC-PR-2026-01398, SC-PO-2026-00734.

### Chưa kiểm

- Ghi nhận kết quả trúng thầu rồi tạo hợp đồng (cần gói thầu riêng); tải XML hóa đơn điện tử; gửi NCC, ghi số dư, KTT ký biên bản đối chiếu; xuất file bút toán (ánh xạ chưa được KTT xác nhận); form tạo mới của Thủ kho.

## Kết quả vòng 32 (17/12/2026, 18:34–19:04): kiểm thử tự động — luồng kho

Tác tử kiểm thử trong phiên dev dùng “Thao tác thay” cho Khoa, Thủ kho, Nhân viên kho, QC, Kế toán, Trưởng phòng VT. Có 1 vấn đề mức cao, 6 mức trung bình, 8 mức thấp.

### Vấn đề mức cao

**V32-01 – Hủy được riêng phiếu kho do phiếu nhận chuyển kho sinh ra.** Luồng SC-TR-2026-01547 → phiếu xuất SC-SE-2026-01548 → Khoa nhận SC-NCK-2026-01551 (đã ghi sổ) → phiếu kho SC-SE-2026-01552 tự sinh. Hủy SC-SE-2026-01552 (Administrator, qua API) được chấp nhận: 2 Bơm tiêm 5ml quay về “Kho Dịch truyền - Đang chuyển”, trong khi phiếu nhận vẫn “Đã ghi sổ”, yêu cầu chuyển vẫn “Đã nhận đủ”. Phiếu nhận và phiếu xuất đều bị chặn hủy, nên hàng treo ở kho Đang chuyển. Mong đợi: phiếu kho sinh từ phiếu nhận bị chặn hủy khi phiếu nhận còn hiệu lực.

### Vấn đề mức trung bình

- **V32-02** – Tổng quan vai Khoa còn khung “Chi phí vật tư theo khoa” (thấy cả khoa khác), “Xu hướng chi phí 12 tháng”, “Danh mục theo ABC-VEN — Tổng giá trị”; ô lọc Khoa, Kho liệt kê toàn viện.
- **V32-03** – Phiếu kiểm kê SC-ICS-2026-01558: dòng chưa đếm bị tính là đếm 0 (lệch 100%, cờ Đếm lại); thẻ trên ghi lệch 0, khung Tổng hợp ghi lệch −6 / −180.000. Cần chặn Ghi sổ khi còn dòng chưa đếm.
- **V32-04** – SC-PI-2026-00783: danh sách “Thanh toán một phần”, chi tiết “Chờ thanh toán” dù đã trả 50%.
- **V32-05** – Yêu cầu cấp phát đang chờ duyệt: danh sách ghi “Nháp”, chi tiết ghi “Chờ duyệt”.
- **V32-06** – Tải quyền lỗi hẳn (chặn request) thì trang trắng, menu ba mục, không có thông báo hay nút Thử lại.
- **V32-07** – Tìm toàn cục không ra “DNTT-2026-01202”, “SC-PE-2026”, “phiếu chi”, “Đề nghị thanh toán”; kết quả phiếu thanh toán hiện mã NCC.

### Vấn đề nhỏ (Thấp)

- V32-08: nút “Bù tủ” hiện cho Thủ kho, Nhân viên kho không có quyền lập phiếu bù.
- V32-09: liên kết “Xem kho →” (QC) và “Ủy quyền duyệt” (QC, Thủ kho, NV kho) dẫn tới trang không có quyền.
- V32-10: Yêu cầu chuyển kho còn “Routine”, “CẦN MANAGER”, “Tạo Stock Entry”.
- V32-11: Phiếu kiểm kê còn “Tự nạp items”, “Phiếu đã submit”, “All Items”, “TỔNG ITEMS”, “BIN”; nút “Tạo SR đối soát” hiện khi lệch 0; màn Nhập phiếu HIS có “phiếu đã submit”.
- V32-12: thông báo Xuất bút toán hiện `&quot;` và đường dẫn không bấm được.
- V32-13: form Phiếu kho có “(F37)”; phiếu xuất cấp phát mang nhãn nhóm “CHUYỂN KHO”.
- V32-14: danh sách Kế hoạch mua sắm, Nhật ký tích hợp HIS quá sơ sài.
- V32-15: “Xem phiếu chuyển” hiện trước khi có phiếu; đề nghị hủy tự điền lý do “Hết hạn” cho lô còn hạn; phiếu xác nhận nhận chuyển kho có “+ Thêm dòng”, cột Vật tư chỉ hiện mã.

### Đã thấy sửa

| Mã | Cách kiểm lại | Kết quả |
| --- | --- | --- |
| V30-01 | Mở thẳng /alerts, /list/SC Purchase Order khi tải quyền chậm 6, 12, 20 giây | Không còn “Không có quyền” giả |
| V30-03 | Khoa bấm “Tạo yêu cầu cấp phát”; Thủ kho bấm “Yêu cầu chờ xuất kho” | Mở đúng form và danh sách đã duyệt |
| V30-05 | Kế hoạch mua sắm, Nhật ký tích hợp HIS | Mở được |
| V30-06 | Trưởng phòng giảm SC-DR-2026-01555 từ 10 xuống 6 | Khoa thấy cột Lý do điều chỉnh |
| V31-02 | Xuất bút toán Tạm SC-XBT-2026-01546 | Cảnh báo đúng mức, kiểm tra trước khi hỏi xác nhận |
| V31-03 | Mở SC-GT-2026-1068 | Chế độ xem, không Lưu / Xóa |

### Đạt

| Luồng | Kết quả |
| --- | --- |
| Chuyển kho hai bước (TR-01547 → SE-01548 → NCK-01551) | Hàng qua kho Đang chuyển, yêu cầu ghi Đã nhận đủ |
| Cấp phát có giảm SL duyệt (DR-01555 → SE-01556) | Xuất đúng 6, lô theo hạn dùng |
| Phiếu kiểm kê lệch 0 | Ghi sổ được (trừ V32-03, V32-11) |
| Đề nghị hủy tới bước trình, rút lại, xóa | Đạt |
| Tủ trực (xem), form tạo mới của Thủ kho / NV kho | Nhãn tiếng Việt, số liệu đúng |

### Dữ liệu thử

- Đã xóa: SC-XBT-2026-01546, SC-DR-2026-01555, SC-SE-2026-01556, SC-ICS-2026-01558, BBH-2026-0002.
- Còn lại do V32-01: SC-TR-2026-01547, SC-SE-2026-01548, SC-NCK-2026-01551 (hiệu lực), SC-SE-2026-01552 (đã hủy); 2 Bơm tiêm 5ml đang ở “Kho Dịch truyền - Đang chuyển”.

### Chưa kiểm

- Đợt kiểm kê có khóa giao dịch; lập, duyệt phiếu bù tủ trực; duyệt đề nghị hủy tới cuối; Tạo SR đối soát; nhận chuyển kho có chênh lệch; phạm vi theo khoa với tài khoản có gắn khoa.

## Kết quả vòng 33 (17/12/2026, 19:09–19:37): kiểm thử tự động — tủ trực, chênh lệch nhận, thu hồi, mẫu in

Tác tử kiểm thử trong phiên dev dùng “Thao tác thay” cho Khoa, Thủ kho, Trưởng phòng VT, Dược, BHYT, An toàn hóa chất. Không có vấn đề mức cao; 4 mức trung bình, 5 mức thấp.

### Vấn đề mức trung bình

- **V33-01** – Nút “Bù tủ” (Khoa, Tủ trực Khoa ICU 01) mở lại nháp SC-BUTU-2026-01198 lập 15/12 mà không tính lại: Glucose ghi tồn 8, bù 12, trong khi tồn thật 18; ghi sổ sẽ đưa tủ lên 30, vượt tối đa 25. Khoa còn thấy Ghi sổ, Xóa nháp trên nháp của Administrator.
- **V33-02** – Ghi sổ phiếu bù SC-BUTU-2026-01564 sinh yêu cầu chuyển SC-TR-2026-01565 ở “Đã duyệt” ngay; cùng màn hình ghi “Cần Trưởng phòng VT duyệt: Có”, khung Phê duyệt “Nháp” và nhãn “Đã duyệt”. Cần BA xác nhận bù trong cơ số có tự duyệt không.
- **V33-03** – Phiếu kiểm kê SC-ICS-2026-01585: khung tổng quan báo lệch 1, bảng nhập đếm báo “Lệch: 0”; ô “ẩn SL hệ thống (đếm mù)” bật nhưng bảng vẫn hiện SL HT; dòng chưa đếm hiện ô “0”.
- **V33-04** – Bản in Phiếu nhập kho (C30-HD) của SC-PR-2026-01398 tính cả 5 chai không đạt kiểm nhập vào SL thực nhập và thành tiền; số lô in là lô NCC, biên bản in mã lô nội bộ.

### Vấn đề nhỏ (Thấp)

- V33-05: nút “Xử lý phần thiếu” hiện với Khoa, Thủ kho nhưng chỉ Trưởng phòng VT dùng được.
- V33-06: hộp Hủy liệt kê “sẽ đảo sổ kho…” rồi mới báo bị chặn (phiếu kho sinh từ phiếu nhận, phiếu bù đã xuất, yêu cầu chuyển).
- V33-07: Thông báo thu hồi còn “Voluntary”, “Class II (High)”, “Pending”, nút “Tự tìm items ảnh hưởng”, “Audit cấp phát”, “Tạo Return PR”; câu “You can disable this Lô…”, “Phải cancel Phiếu kho…”; mẫu in Đơn đặt hàng “Net 30”.
- V33-08: phiếu bù sau khi nhận thiếu 1, hỏng 1 vẫn ghi “Đã nhận”, “Đã cấp 5”; bản in phiếu chuyển không ghi hỏng, thiếu.
- V33-09: người lập không có nút Xóa nháp trên Yêu cầu cấp phát, Phiếu kiểm kê của chính mình.

### Đã thấy sửa

| Mã | Cách kiểm lại | Kết quả |
| --- | --- | --- |
| V32-01 | Hủy SC-SE-2026-01572 (sinh từ SC-NCK-2026-01571) | Chặn, nêu phiếu nhận gốc |
| V32-02 | Tổng quan test.ward, dieuduong.truong | Không còn khung chi phí, ABC-VEN, xu hướng |
| V32-03 | Ghi sổ SC-ICS-2026-01585 khi đếm 1/6 dòng | Chặn, nêu dòng chưa đếm |
| V32-04, V32-05 | SC-PI-2026-00783; danh sách Yêu cầu cấp phát | “Thanh toán một phần”; “Chờ duyệt” |
| V32-06 | Chặn request tải quyền | “Không tải được quyền” + Thử lại |
| V32-07 | Tìm “phiếu chi”, “đề nghị thanh toán”, “DNTT-2026-01202” | Ra đúng, kèm tên NCC |
| V32-08, V32-09 | Màn tủ trực, Ủy quyền duyệt theo vai | Nút hiện theo quyền |

### Đạt

| Luồng | Kết quả |
| --- | --- |
| Tủ trực: lập, ghi sổ, xuất, nhận (SC-BUTU-2026-01564 → SC-TR-2026-01565 → SC-SE-2026-01566) | Tự điền theo tồn, xuất theo hạn dùng |
| Nhận chuyển kho có chênh lệch (SC-NCK-2026-01571: gửi 5, nhận 3, hỏng 1, thiếu 1) | Hỏng vào Biệt trữ, Trưởng phòng xử lý thiếu, kho Đang chuyển về 0 |
| Thu hồi lô thử TESTAUTO-V33-LOT1 (SC-RCL-2026-01586) | Khóa lô, truy xuất hiện “Đã khóa”, hủy thì mở khóa |
| Mẫu in PF-05, PF-01, PF-06, PF-04, PF-03 | Tiếng Việt, số tiền bằng chữ, khung ký |
| Rà màn Dược, BHYT, An toàn hóa chất | Không lỗi, không trang trắng |

### Dữ liệu thử

- Đã xóa: SC-DR-2026-01587, SC-ICS-2026-01585. Đã hủy: SC-RCL-2026-01586.
- Để lại vì chặn hủy theo thiết kế: SC-BUTU-2026-01564, SC-TR-2026-01565, SC-SE-2026-01566, 01572, 01575, 01578, 01582, SC-NCK-2026-01571 (4 Ringer, 2 Glucose chuyển từ Kho Trung chuyển sang Tủ trực ICU 01, 1 Ringer vào Biệt trữ của tủ). Lô TESTAUTO-V33-LOT1 tồn 0, không xóa được vì gắn thu hồi đã hủy.

### Chưa kiểm

- Ghi sổ nháp của người khác; xử lý thiếu kiểu “Ghi giảm”; các nút thu hồi khi lô còn tồn; mẫu in yêu cầu chuyển và phiếu xác nhận nhận; bù tủ bằng truongphong.vattu, thukho.trungtam.

## Kết quả vòng 34 (17/12/2026, 19:44–20:16): kiểm thử tự động — đề nghị hủy, đếm mù, báo cáo, di động

### Vấn đề mức cao

**V34-01 — Đề nghị hủy đã duyệt kẹt ở “Đã duyệt — chờ ghi sổ”.** test.storekeeper lập BBH-2026-0002 (kho Chờ hủy, lô TESTAUTO-V33-LOT1, SL 3) → Trình → test.manager duyệt bậc 1/1. Thực tế: mọi vai (kể cả Administrator) chỉ còn “Rút lại để sửa” / “Trả về người lập”, form khóa; các ô Hội đồng hủy, Ngày hủy, Địa điểm, Biên bản hủy đã ký không nhập được trong khi máy chủ bắt buộc chúng mới cho ghi sổ; phiếu không tự ghi sổ sau duyệt. Mong đợi: sau duyệt, thủ kho / Trưởng phòng VT nhập hồ sơ hội đồng rồi Ghi sổ xuất hủy.

**V34-02 — Thủ kho tự sửa được “Trạng thái KCS” của lô.** test.storekeeper mở SC Batch TESTAUTO-V33-LOT1, đổi KCS sang Không đạt rồi Đạt, đều lưu được; lô dùng ngay cho chuyển kho (SC-SE-2026-01591) dù trước đó bị chặn “chờ kiểm nhập”. sc\_batch\_status vẫn “Chờ kiểm nhập” — hai trạng thái lệch nhau. test.qc lưu cùng ô thì hiện lỗi tiếng Anh về quyền SC Stock Ledger Entry kèm “Đã lưu”. Mong đợi: KCS chỉ đổi qua biên bản kiểm nhập / phiếu đổi trạng thái lô; ô chỉ đọc trên form Lô.

**V34-03 — Phiếu kho “Nhập kho” ghi giá 0 ₫, lần chuyển sau tự tính 20.000 ₫/cái.** SC-SE-2026-01589 (Nhập kho 10 VTTH-SYR-5ML, ô Đơn giá chỉ đọc) ghi sổ giá 0; chuyển 3 cái (SC-SE-2026-01591) ghi 20.000 ₫/cái, tồn nguồn 7 cái thành 140.000 ₫. Đề nghị hủy và kiểm kê cũng tính 20.000 ₫. Mong đợi: Nhập kho bắt buộc nhập đơn giá; giá xuất theo giá vốn thực. (Suy luận từ sổ kho của phiếu thử; hai phiếu đã hủy.)

### Vấn đề mức trung bình

**V34-04 — R-01 Thẻ kho: bấm Excel khi chưa chọn vật tư mở trang lỗi Python** (“stock\_card() missing … ‘item’”). Mong đợi: báo chọn vật tư hoặc làm mờ nút.

**V34-05 — Di động “Chuyển đến”: phiếu đã nhận vẫn trong danh sách chờ.** SC-TR-2026-01166 vẫn “chờ nhận”, bấm vào báo đã xác nhận ở SC-NCK-2026-01178; TR vẫn In Transit.

**V34-06 — Di động vai Khoa: tab Hàng NCC báo lỗi quyền đọc Phiếu nhập; Bảng tin hiện cảnh báo toàn viện** (email PO lỗi, ngưỡng hóa chất Kho Khoa Dược, hàng không đạt NCC); tab Nhiệt độ hiện kho Khoa Dược. Mong đợi: ẩn Hàng NCC với Khoa, lọc cảnh báo/nhiệt độ theo phạm vi.

**V34-07 — Kiểm toán thấy các nút hành động trên Thông báo thu hồi** (SC-RCL-2026-00796: Gửi phiếu cho khoa, Báo BS, Lập phiếu trả NCC, Tạo phiếu hủy, Rà soát, Cập nhật, Hủy…). Chưa bấm.

**V34-08 — Phiếu kiểm kê (sót của V33-03).** SC-ICS-2026-01595: ô “SL đếm lần 2” và bảng “Mặt hàng kiểm kê” vẫn hiện 0 cho ô chưa đếm; khi đếm mù cột SL HT hiện 0; nhập SL đếm ở bảng dưới lưu actual\_qty=6 nhưng is\_counted=0 (“Đã đếm 0/1”).

**V34-09 — CSV Báo cáo tài chính dùng tên cột kỹ thuật** (name, supplier, outstanding\_amount, bucket…; giá trị “current”, “NoBHYT”).

**V34-10 — test.ward thấy Yêu cầu cấp phát của khoa khác** (8 phiếu, vd SC-DR-2026-01539, SC-DR-2026-00768). Cần đối chiếu phạm vi tài khoản.

**V34-11 — SC-BUTU-2026-01564 vẫn “Đã nhận”** dù SC-NCK-2026-01571 thiếu 1, hỏng 1.

### Vấn đề nhỏ (Thấp)

**V34-12 — Còn chữ tiếng Anh / mã kỹ thuật:** “Loại Replenishment” (SC-TR-2026-01565); trên SC-RCL-2026-00796: Voluntary, Class II (High), Phương án Pending, Notified, Warehouse, “Kho Cách ly QC Warehouse — Stock Balance”, “UC-30 step 6”, “PR trả NCC”; báo cáo công nợ “outstanding”, BUCKET, current; BHYT “NoBHYT”; “Phạm vi All Items”; lịch sử sổ kho trên Lô ghi “SC Stock Entry”.

**V34-13 — Báo cáo kho:** R-03, R-04 không có Excel/In; R-04 mặc định trống không có thông báo; Excel R-02 thiếu dòng tổng.

**V34-14 — Đường dẫn cũ /supplycore/my-approvals báo “Không tìm thấy trang”** (trang đúng là /approvals).

**V34-15 — Chữ màn hình kiểm kê:** thông báo “còn dòng chưa đếm —, chưa đếm lại \[1\]”; còn “Bước 1: Bấm ‘Nạp vật tư theo phạm vi’” dù đã nạp; “Thủ kho đếm” trống sau khi đếm; nhãn đầu trang đợt kiểm kê vẫn “Nháp”.

**V34-16 — Số 0 lẻ:** di động “Tồn -0”; báo cáo có dòng SL 0 nhưng còn giá trị (Băng gạc −24.000 ₫, Glucose 5% 28.000 ₫ ở Kho Khoa Dược).

**V34-17 — Thủ kho không có “Xóa nháp” trên phiếu kho nháp của mình** (SC-SE-2026-01589); không có nút Hủy (có thể là thiết kế).

**V34-18 — Giám đốc mở Phiếu kho / Yêu cầu chuyển kho báo không có quyền** (SC-SE-2026-01566, SC-TR-2026-01565) nhưng có nút Nhập / Tạo mới ở danh sách Đề nghị hủy.

### Đã thấy sửa

| Mã | Cách kiểm lại | Kết quả |
| --- | --- | --- |
| V33-01 | test.ward bấm Bù tủ ở Tủ trực Khoa ICU 01 | Đạt: SC-BUTU-2026-01198 tính lại còn 1 dòng (DTRC-RL bù 2) |
| V33-02 | Mở SC-TR-2026-01565 | Đạt (người duyệt hiện là test.ward — đề nghị xem lại) |
| V33-03 | Đợt đếm mù SC-DKK-2026-1594 / SC-ICS-2026-01595 | Một phần, xem V34-08 |
| V33-04 | In PF-01 SC-PR-2026-01398 | Đạt |
| V33-05 | SC-NCK-2026-01571 với thủ kho, kho, Trưởng phòng VT | Đạt theo cấu hình |
| V33-06 | Hủy SC-SE-2026-01572, SC-BUTU-2026-01564, SC-TR-2026-01565 | Đạt: báo chặn ngay |
| V33-07 | SC-RCL-2026-00796 | Chưa đạt, xem V34-12 |
| V33-08 | SC-BUTU-2026-01564; In PF-03 SC-SE-2026-01566 | Một phần: PF-03 đạt, trạng thái chưa (V34-11) |
| V33-09 | test.ward lập rồi xóa SC-DR-2026-01588 | Đạt |

### Đạt

| Luồng | Kết quả |
| --- | --- |
| R-02 Nhập xuất tồn (Xem, Excel, PF-17) | Số khớp, Excel tiêu đề tiếng Việt |
| R-01 Thẻ kho DTRC-RL (Excel, PF-07) | Khớp (cuối 61, 2.135.000 ₫) |
| Báo cáo tài chính 4 tab, CSV | Tải được; công nợ 12.375.000 ₫ khớp |
| Tồn kho hiện tại | 1.537 + 3.352 = 4.889 khớp |
| Di động thủ kho / tra cứu / duyệt | Mở được, không tràn ngang |
| Đếm mù (mở đợt → đếm → đếm lại → chốt) | Ẩn tồn sổ, cờ đếm lại đúng, chặn người đếm lần 1 nhập lần 2 |
| Hủy chứng từ có lý do | Hộp xác nhận nêu rõ đảo sổ |
| Kiểm toán: dashboard, PO, phiếu kho, báo cáo | Chỉ nút xem/in/xuất (trừ V34-07) |

### Dữ liệu thử (TEST AUTO v34)

SC-DR-2026-01588 đã xóa; SC-SE-2026-01589, SC-SE-2026-01591 đã hủy; BBH-2026-0002 rút lại rồi xóa; SC-DKK-2026-1594 đã hủy đợt; SC-ICS-2026-01595 đã hủy; lô TESTAUTO-V33-LOT1 KCS trả về Chờ, tồn 0; SC-BUTU-2026-01198 chỉ được tính lại (vẫn Nháp).

### Chưa kiểm

Bước ghi sổ xuất hủy (chặn ở V34-01); nút Xử lý phần thiếu với Trưởng phòng VT (không có phiếu thiếu chưa xử lý); ký biên bản kiểm kê và điều chỉnh tồn; nhận hàng thật trên di động; tải PDF; quét mã vạch.

## Kết quả vòng 35 (17/12/2026, 20:28–20:54): kiểm thử tự động — trả NCC, thanh toán, cấp phát người bệnh

### Vấn đề mức cao

**V35-01 — Phiếu trả NCC: không chọn được phiếu nhập gốc, dòng không có ô lô nội bộ.** test.storekeeper lập SC-PR-2026-01616 (NCC SC-SUP-00672, 5 Cái VTTH-SYR-5ML) rồi tạo phiếu mới tick “Phiếu trả NCC”: ô “Trả theo phiếu nhập” trống (API trả cả phiếu NCC khác và phiếu trả); thêm dòng tay chỉ có “Số lô NCC”, nhãn “SL nhận” dưới cột “SL TRẢ”; nháp SC-PR-2026-01620 lưu được với đơn giá 0, hạn dùng trống. Mong đợi: chọn phiếu nhập gốc đúng NCC, dòng tự điền vật tư / lô / đơn giá, SL trả không vượt SL đã nhập.

**V35-02 — Báo cáo tài chính “Tồn kho — giá trị” có dòng SL 0 còn giá trị** (VTTH-GAUZE-5 Kho Khoa Dược −24.000; DTRC-RL Kho Cách ly QC −80.000; VTPT-IODINE Kho Cách ly QC 200.000, Kho Khoa Dược 35.000; và một số dòng không lô khác). Mong đợi: SL 0 thì giá trị 0.

### Vấn đề mức trung bình

**V35-03 — (V34-07) Kiểm toán vẫn thấy nút Cập nhật / Thu / Hủy trong bảng theo dõi thu hồi** SC-RCL-2026-00796 (hộp thoại mở được, chưa lưu).

**V35-04 — Ô Hội đồng hủy không lọc loại / hiệu lực, chỉ hiện mã** (có cả hội đồng Kiểm nhập, Kiểm kê, đã Thay thế; chọn sai mới báo khi Lưu).

**V35-05 — Nút sai vai:** test.purchaser thấy “Xuất ủy nhiệm chi (CSV)” trên SC-DNTT-2026-01202; test.accountant, test.purchaser thấy “Lập biên bản kiểm nhập”, “Bổ sung chứng từ” trên phiếu nhập.

**V35-06 — Người lập không xóa được nháp phiếu nhập / phiếu trả (SC-PR-2026-01620) và cấp phát người bệnh (SC-PD-2026-01613).**

**V35-07 — Phiếu đổi trạng thái lô: chỉ có một tài khoản QC (người trình) nên không ai duyệt được** trừ Administrator (SC-DTL-2026-01601).

**V35-08 — Cấp phát người bệnh:** không có ô Ghi chú; màn xem không hiện Mã lượt khám; tỷ lệ BHYT mặc định 80% dù cảnh báo BN không có thẻ (màn xem “BHYT chi trả 0 ₫ — 80% theo BHYT”); người lập không có nút Hủy.

### Vấn đề nhỏ (Thấp)

**V35-09** — Cột Đơn giá phiếu Nhập kho thiếu dấu \* (SC-SE-2026-01599).

**V35-10** — Đề nghị hủy đã duyệt: ô trong bảng vật tư vẫn sửa được (máy chủ chặn khi Lưu, câu báo “đang đã duyệt”); người lập thấy “Trả về người lập”.

**V35-11** — Màn xem đề nghị hủy đã ghi sổ: liên kết phiếu xuất hủy mang nhãn “Phiếu xuất chuyển”; “Có hóa chất”, “Lúc —” trống.

**V35-12** — CSV tồn kho giá trị còn tiêu đề `expiry_date`, `loose`.

**V35-13** — Hộp thoại cập nhật thu hồi “Vị trí: Kho Cách ly QC (Warehouse)”.

**V35-14** — Phiếu kiểm kê SC-ICS-2026-01609: “SL đếm lần 3 = 0” trước khi đếm; “% lệch = 0”.

**V35-15** — Hướng dẫn lấy hàng cấp phát BN ghi “còn 745d”.

**V35-16** — Phiếu trả NCC vẫn hiện “Cần KCS” (mặc định tick), danh sách ghi “Chờ KCS”.

**V35-17** — Đề nghị thanh toán: test.purchaser thấy “+ Thêm dòng” dù không được lập; “Đề nghị trả” không tự điền bằng “Còn nợ”.

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V34-01 | Đạt: BBH-2026-0002 trình → duyệt → nhập hội đồng, ngày, địa điểm, biên bản → Ghi sổ; sinh SC-SE-2026-01605 (45.000), GL Nợ 642 / Có 152 |
| V34-02 | Đạt: ô KCS chỉ đọc |
| V34-03 | Đạt: Nhập kho không giá bị chặn; chuyển tự lấy 15.000 cả hai đầu |
| V34-04 | Đạt: Excel / In PF-07 mờ khi chưa chọn vật tư |
| V34-05/06 | Đạt: di động vai Khoa không có Hàng NCC, Bảng tin sạch, không còn SC-TR-2026-01166 |
| V34-08 | Đạt: ô SL đếm trống ở cả hai bảng |
| V34-09 | Một phần (V35-12) |
| V34-07 | Chưa đạt (V35-03) |

### Đạt

Đổi trạng thái lô (sau khi Administrator duyệt) tự ghi sổ; cấp phát người bệnh gợi ý FEFO đúng lô, sổ kho đảo đúng khi hủy; phiếu nhập không PO sinh lô, cảnh báo NCC thiếu giấy tờ; đề nghị thanh toán lọc hóa đơn đúng NCC; Mua sắm bị chặn đọc hóa đơn / phiếu chi bằng tiếng Việt; hủy chứng từ kho đảo sổ kho và GL đúng.

### Dữ liệu thử (TEST AUTO v35)

Đã xóa: SC-PR-2026-01620, SC-ICS-2026-01609. Đã hủy: SC-PD-2026-01613, SC-PR-2026-01616, SC-SE-2026-01610, BBH-2026-0002 (kèm SC-SE-2026-01605), SC-SE-2026-01602, SC-SE-2026-01599. Còn lại: SC-DTL-2026-01601 (chặn hủy theo thiết kế); lô TESTAUTO-V33-LOT1 tồn 0, nay Khả dụng / Accepted; lô VTTH-SYR-5ML-202812-001 tồn 0; tệp /files/bbh\_test\_v35.png.

### Chưa kiểm

V34-11..18; ghi sổ phiếu trả NCC (chặn ở V35-01); lưu / ghi sổ đề nghị thanh toán, phiếu chi; lập hóa đơn mua thử; bấm thật các nút sai vai ở V35-05; Kế toán / Mua sắm trên di động.

## Kết quả vòng 36 (17/12/2026, 21:04–21:34): kiểm thử tự động — trả NCC, kiểm kê, BHYT

### Vấn đề mức cao

**V36-01 — Hủy được phiếu nhập dù lô đã chuyển kho khác, tồn âm.** SC-PR-2026-01630 (6 Cái lô VTTH-SYR-5ML-202812-002 vào kho Chờ kiểm nhập) → trả 2 (SC-PR-2026-01634) → SC-DTL-2026-01637 sinh SC-SE-2026-01638 chuyển 4 sang Kho Vật tư tiêu hao → đối soát SC-SR-2026-01645 trừ 1 → test.manager hủy 01634 rồi 01630: được. Kho Chờ kiểm nhập còn −4, Kho Vật tư tiêu hao còn 3 Cái từ phiếu nhập đã hủy. Mong đợi: chặn hủy khi tồn lô tại kho nhập không đủ để đảo.

**V36-02 — Đợt kiểm kê có chênh lệch kẹt ở “Chờ ký biên bản”.** SC-DKK-2026-1643 / SC-ICS-2026-01644: đếm 3 so với sổ 4, đếm lại 3, Chốt đếm → “Hội đồng ký biên bản” báo “Chưa ghi nguyên nhân chênh lệch: SC-ICS-2026-01644#1” nhưng không có ô nào ghi nguyên nhân; phiếu đếm đã ghi sổ nên không sửa được.

**V36-03 — Ghi sổ được phiếu điều chỉnh tồn khi đợt chưa ký biên bản.** Trên SC-ICS-2026-01644 bấm “Tạo phiếu điều chỉnh tồn” → SC-SR-2026-01645 → test.manager Ghi sổ: tồn giảm 1 mà chưa ký / duyệt đợt (suy luận: duyệt đợt sau đó có thể điều chỉnh lần hai).

### Vấn đề mức trung bình

**V36-04** — SC-SR-2026-01645 và SC-ICS-2026-01644 khóa lẫn nhau khi hủy; đợt đã hủy không xóa được.

**V36-05** — Giấy báo nợ tự tạo SC-PI-2026-01636 hiện như “Hóa đơn mua” số dương 26.400 ₫; chỉ Administrator có “Trình duyệt”; sau khi hủy phiếu trả không xóa được giấy báo nợ.

**V36-06** — Cấp phát BN: FEFO tự chọn lô Chờ KCS / không tồn tại kho đã chọn (DTRC-NACL09-202712-001; VTTH-SYR-5ML 202806-001), danh sách lô trống khi ô đã có giá trị.

**V36-07** — test.bhyt không mở được Quyết toán BHYT (/financial-reports bị chặn), menu không có báo cáo BHYT.

**V36-08** — Phiếu nhập gốc không hiện phiếu trả đã lập (“Phiếu trả NCC” vẫn “—”), không hiện SL đã trả / còn trả được.

**V36-09** — Người đếm lần 1 nhập “SL đếm lần 2” ở bảng chi tiết vẫn lưu được (bảng nhập nhanh thì chặn).

### Vấn đề nhỏ (Thấp)

**V36-10** — Phiếu trả dùng chữ phiếu nhập: hộp xác nhận “Ghi nhập kho…”, trang “PHIẾU NHẬP KHO”, “NHẬN VƯỢT”, aria-label “SL nhận”.

**V36-11** — Chữ tiếng Anh / kỹ thuật: “Pending Supplier Response”, “Tạo Credit Note”, “Manager từ chối”, “Accept / Reject tất cả”, “— Chọn Inventory Count Sheet —”, “Phạm vi All Items”, “Items điều chỉnh”, “Settings.large\_variance\_threshold”; CSV BHYT patient\_count, total\_bhyt\_covered, total\_ceiling\_overage.

**V36-12** — “trả 8.0 vượt … 6.0”; % lệch +25 ở form / biên bản nhưng −25% ở bảng nhập nhanh; lý do “Sai lệch kiểm đếm” thành “Lỗi đếm”.

**V36-13** — Đợt kiểm kê: bảng phiếu đếm “Đã đếm 0” khác tổng hợp “1”; “Xóa nháp” hiện khi đang đếm / đã hủy; “Mở đợt” không hỏi xác nhận.

**V36-14** — Quyết toán BHYT ghi “bấm một dòng để xem chứng từ” nhưng bấm không có gì.

**V36-15** — Phiếu đổi trạng thái lô: ô “Kho đang chứa” gợi ý cả kho không có tồn của lô.

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V35-01 | Đạt: lập phiếu trả từ SC-PR-2026-01630 tự điền lô / kho / đơn giá; trả vượt bị chặn; trả 2 ghi sổ đúng; giấy báo nợ SC-PI-2026-01636 tự tạo (còn V36-05, 08, 10) |
| V35-07 | Đạt: test.manager duyệt thay SC-DTL-2026-01637, có câu giải thích |
| V35-02 | Đạt: không dòng SL 0; khối chênh lệch 227.000 ₫ khớp |
| V35-03, V35-05 | Đạt: kiểm toán không có cột hành động; mua sắm không có nút ủy nhiệm chi |
| V35-06 | Đạt: người lập xóa nháp SC-PR-2026-01641, SC-PD-2026-01642 |
| V35-08 | Đạt: mã lượt khám hiện, BHYT 0% khi không thẻ |
| V35-14 | Đạt: ô chưa đếm và % lệch để trống |
| V35-04 | Chỉ kiểm qua mã |

### Đạt

Phiếu nhập không PO (tự tạo lô, phiếu KCS, cảnh báo giấy tờ NCC); chặn trả vượt; đợt kiểm kê mở → đếm → đếm lại → chốt; Quyết toán BHYT với test.accountant (20 dòng, 1.273.400 = 921.600 + 351.800, lọc và xuất CSV đúng); xuất danh mục BHYT báo rõ khi không có vật tư.

### Dữ liệu thử (TEST AUTO v36)

Đã hủy: SC-PR-2026-01630, SC-PR-2026-01634. Đã xóa: SC-QI-2026-01632, SC-PR-2026-01641, SC-PD-2026-01642. Để lại: SC-PI-2026-01636 (giấy báo nợ nháp), SC-DTL-2026-01637 + SC-SE-2026-01638, SC-SR-2026-01645 + SC-ICS-2026-01644 (đã ghi sổ, khóa lẫn nhau), SC-DKK-2026-1643 (đã hủy). Lô VTTH-SYR-5ML-202812-002: Kho Vật tư tiêu hao +3, kho Chờ kiểm nhập −4 — cần dev dọn.

### Chưa kiểm

Ký biên bản → điều chỉnh qua đợt (chặn ở V36-02); Quyết toán BHYT bằng test.bhyt (V36-07); ô Hội đồng hủy trên giao diện; xuất Excel danh mục BHYT; di động.

## Kết quả vòng 37 (17/12/2026, 21:45–22:10): kiểm thử tự động — kiểm kê, trả NCC, giấy báo nợ

### Vấn đề mức cao

**V37-01 — Báo cáo Công nợ NCC (Aging) cộng giấy báo nợ thành tiền phải trả.** SC-PR-2026-01664 → phiếu trả SC-PR-2026-01672 → giấy báo nợ SC-PI-2026-01674 (kế toán trình, Trưởng phòng VT duyệt, tự ghi sổ). Aging lọc NCC SC-SUP-01359: dòng 01674 Tổng 26.400, Còn lại 26.400 (dương), “Tổng công nợ còn phải trả: 26.400 ₫”. Mong đợi −26.400 và giảm tổng công nợ (danh sách hóa đơn và sổ cái đã đúng).

**V37-02 — Phiếu trả NCC và giấy báo nợ đã ghi sổ chặn hủy lẫn nhau.** Hủy SC-PI-2026-01674 → “vì Phiếu nhập SC-PR-2026-01672 đang liên kết”; hủy SC-PR-2026-01672 → “hủy giấy báo nợ trước”; nên SC-PR-2026-01664 cũng kẹt. Mong đợi: hủy được giấy báo nợ trước, rồi phiếu trả, rồi phiếu nhập.

### Vấn đề mức trung bình

**V37-03 — Hủy được phiếu điều chỉnh tồn của đợt kiểm kê đã hoàn tất.** SC-DKK-2026-1658 (Hoàn tất) sinh SC-SR-2026-01660; test.manager hủy 01660 thành công; đợt vẫn “Hoàn tất” và trỏ tới phiếu đã hủy, phiếu đếm SC-ICS-2026-01659 về Counted, tồn quay về số sổ dù biên bản đã ký. Nút Hủy của đợt vẫn hiện dù bị chặn.

**V37-04 — Di động “Tiếp nhận”: phiếu trả NCC nháp hiện như phiếu nhận hàng và ghi sổ ngay không hỏi lại** (SC-PR-2026-01681: “Kho nhập…”, “SL nhận”, “Xác nhận nhận hàng”). Phiếu trả nháp SC-PR-2026-01423, SC-PR-2026-01417 cũng hiện ở đó.

### Vấn đề nhỏ (Thấp)

**V37-05** — Phiếu đếm thuộc đợt vẫn hướng dẫn bấm “Tạo phiếu điều chỉnh tồn” (nút đã bỏ).

**V37-06** — test.bhyt vào /stock-reports, bấm Xem: lỗi tiếng Anh về quyền SC Stock Ledger Entry (không lộ dữ liệu).

**V37-07** — SC-SR-2026-01660 ghi “hội đồng ký 2026-12-17 21:51:07.280719”; đợt SC-DKK-2026-1658 có cột ROW mã nội bộ, “Ký biên bản” hiện email thay vì họ tên.

**V37-08** — % lệch mất dấu âm ở bảng chi tiết / bản xem (−40% thành 40); “Cần đếm lại 1” vẫn hiện sau khi đã đếm lần 2.

**V37-09** — Phiếu trả: SL âm báo lỗi tiếng Anh “Value cannot be negative for SL nhận”; nhãn ô “SL nhận dòng 1”; câu chặn hủy “nhập 4.0, còn 2.0”; giấy báo nợ nháp vẫn tiêu đề “Hóa đơn mua”, số dương.

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V36-01 | Đạt: hủy SC-PR-2026-01668 sau khi chuyển 2 Cái bị chặn, câu rõ |
| V36-02/03 | Đạt: đợt SC-DKK-2026-1658 đi trọn, hộp ký có nguyên nhân, duyệt xong tự ghi sổ SC-SR-2026-01660 (Nợ 1381 / Có 152 30.000); phiếu đếm không còn nút lập điều chỉnh |
| V36-05 | Một phần: danh sách −26.400, nhãn giấy báo nợ, sổ cái Nợ 331 / Có 152, 1331 đúng; Aging sai dấu (V37-01) |
| V36-06 | Đạt: lô gợi ý theo kho dòng |
| V36-07 | Đạt: test.bhyt chỉ thấy tab Quyết toán BHYT |
| V36-08 | Đạt: phiếu nhập gốc liệt kê phiếu trả |
| V36-09 | Đạt: cả hai bảng chặn người đếm lần 1 |

### Đạt

Tách lập / duyệt đợt kiểm kê; chặn hủy phiếu nhập khi còn phiếu trả; hủy phiếu trả có giấy báo nợ nháp tự xóa nháp; R-02 khớp sổ; di động duyệt và tab Chuyển đến.

### Dữ liệu thử (TEST AUTO v37)

Đã hủy: SC-SE-2026-01656, SC-SR-2026-01660, SC-PR-2026-01668, SC-SE-2026-01678, SC-PR-2026-01681 (giấy báo nợ nháp SC-PI-2026-01683 tự xóa). Đã xóa: SC-QI-2026-01670. Để lại: SC-DKK-2026-1658, SC-ICS-2026-01659; SC-PR-2026-01664, SC-PR-2026-01672, SC-PI-2026-01674 (đã ghi sổ, −26.400 công nợ SC-SUP-01359), SC-QI-2026-01666 — kẹt vì V37-02. Lô VTTH-SYR-5ML-202812-003 còn 4 Cái ở kho Chờ kiểm nhập.

### Chưa kiểm

Sổ cái trên giao diện; R-01 theo lô; nhận chuyển kho hai bước trên di động.

## Kết quả vòng 38 (17/12/2026, 22:15–22:50): kiểm thử tự động — luồng mua đầy đủ

### Vấn đề mức cao

**V38-01 — Xóa đơn mua nháp tạo từ yêu cầu vật tư thì đề nghị kẹt “Đã đặt mua”.** SC-MR-2026-01701 (test.nguoilap lập, test.manager duyệt) → test.purchaser “Tạo Đơn mua (PO)” → SC-PO-2026-01702 nháp → Administrator “Xóa nháp”. MR vẫn Ordered, không còn nút tạo / gộp PO, màn /po-consolidation không liệt kê dòng của MR. Mong đợi: xóa / hủy PO nháp thì MR về Approved.

### Vấn đề mức trung bình

**V38-02 — Phiếu nhập đã ký biên bản kiểm nhập (qc\_status Pass) mất nút “Tạo Hoá đơn mua (PI)” và “Xếp hàng lên kệ”** (SC-PR-2026-01707 / BBKN-2026-0003); điều kiện nút chỉ nhận “Accepted”. Vòng qua bằng “Lấy từ Phiếu nhập” trên hóa đơn mới.

**V38-03 — Đơn mua có dòng chưa có nguồn chỉ bị chặn sau khi đã duyệt xong** (SC-PO-2026-01705: “Đã duyệt nhưng chưa ghi sổ được: Dòng 1 … chưa có nguồn”), phải rút lại và trình lại từ bậc 1.

**V38-04 — “Tạo Đơn mua (PO)” từ yêu cầu vật tư tự gán NCC / HĐ khung không hỏi** (Boston Scientific, SC-FC-2026-00807, giá 3.000), ô NCC / HĐ khung bị khóa, không có “Đặt lại”, thủ mua không có “Xóa nháp”.

### Vấn đề nhỏ (Thấp)

**V38-05** — Thủ kho thấy nút “Phát hành đơn” trên PO đã duyệt (bấm thì báo không có quyền).

**V38-06** — Mô tả tab Tiếp nhận trên di động vẫn ghi “… và phiếu trả NCC chờ ghi sổ”.

**V38-07** — Nhãn bậc Giám đốc “từ 50.000.000 ₫” trên PO khẩn cấp 120.000 ₫ (bậc bật vì khẩn cấp, nhãn không nói lý do).

**V38-08** — Nút “Lập phiếu chi” mở chứng từ tên “Phiếu thanh toán”; hóa đơn “Lấy từ Phiếu nhập” để trống cột Kho và tham chiếu dòng PR; thẻ “Đơn mua đang chờ” không đếm PO chờ duyệt; bảng tuổi nợ ở /supplier-recon xếp giấy báo nợ −26.400 vào cột “1–30 ngày”.

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V37-01 | Đạt: Aging hiện giấy báo nợ −26.400, hủy xong thì NCC biến mất khỏi bảng |
| V37-02 | Đạt: hủy SC-PI-2026-01674 → SC-PR-2026-01672 → SC-PR-2026-01664 trên giao diện; bút toán đảo đủ; lô VTTH-SYR-5ML-202812-003 về 0 |
| V37-03 | Đạt: hủy SC-SR-2026-01660-1 bị chặn ngay |
| V37-04 | Đạt: di động không còn phiếu trả; xác nhận nhận hàng có hộp hỏi lại |

### Đạt

Đối chiếu công nợ SC-DCCN-2026-01695 (cột Trả hàng = 26.400, tính lại về 0 sau khi hủy); yêu cầu vật tư → duyệt; đơn mua khẩn cấp duyệt 2 bậc; phiếu nhập từ PO, sinh lô và phiếu KCS; biên bản kiểm nhập ký đủ; hóa đơn khớp 3 chiều ghi sổ 152/1331/331; đề nghị thanh toán chặn khi thiếu chứng từ, gom hồ sơ, Kế toán trưởng và Giám đốc duyệt; phiếu chi Nợ 331 / Có 1121, hóa đơn về Đã thanh toán; hủy ngược toàn chuỗi sạch sổ kho và sổ cái.

### Dữ liệu thử (TEST AUTO v38)

Đã hủy: chuỗi V37 (SC-PI-2026-01674, SC-PR-2026-01672, SC-PR-2026-01664); SC-PE-2026-01719, SC-DNTT-2026-01718, SC-PI-2026-01714, BBKN-2026-0003, SC-PR-2026-01707, SC-PO-2026-01705, SC-MR-2026-01701. Đã xóa nháp: SC-PO-2026-01702, SC-DCCN-2026-01695. Lô thử về 0.

### Chưa kiểm

Sổ cái trên giao diện; đối chiếu các số Dashboard; nút Gửi NCC (cố ý không bấm); xuất ủy nhiệm chi; màn “Lấy từ HĐ khung / Yêu cầu vật tư” trên PO mới.

## Kết quả vòng 39 (17/12/2026, 22:54–23:29): kiểm thử tự động — mua, cấp phát, hủy vật tư

### Vấn đề mức cao

**V39-01 — Thủ kho bấm “Tạo Đơn mua (PO)” được, tạo ra PO nháp thật.** SC-MR-2026-01763 (đã duyệt) → test.storekeeper thấy “Tạo Đơn mua (PO)”, “Gộp nhiều đề nghị thành PO”, “Gợi ý PO”; bấm tạo → SC-PO-2026-01764, người tạo test.storekeeper (vai Thủ kho không có quyền tạo Đơn mua). Sau đó chỉ Administrator xóa được. Mong đợi: ẩn các nút này với vai không được tạo Đơn mua, máy chủ kiểm quyền trước khi tạo.

### Vấn đề mức trung bình

**V39-02** — Hủy được yêu cầu vật tư SC-MR-2026-01763 khi vẫn còn PO nháp SC-PO-2026-01764 lập từ nó; PO nháp trỏ về đề nghị đã hủy.

**V39-03** — Biên bản hủy đã ký (PF-09) tải lên ở BBH-2026-0003 thành tệp công khai (/files/…, mở không cần đăng nhập). Theo dữ liệu, tệp báo giá NCC, quyết định trúng thầu, quyết định thành lập hội đồng cũng đang công khai.

**V39-04** — Đề nghị hủy lập từ màn /disposal tự điền Lý do “Hết hạn” và Hình thức “Thuê đơn vị xử lý” cho lô còn hạn (TESTAUTO-V33-LOT1, hạn 31/12/2028).

**V39-05** — Đề nghị hủy bị hủy chứng từ hiện “Đã hủy” ở đầu trang, trùng chữ với trạng thái “đã tiêu hủy” (BBH-2026-0001).

### Vấn đề nhỏ (Thấp)

**V39-06** — Phiếu kho SC-SE-2026-01745, 01753: “Loại GD: Material Issue”, “Mục đích: Dispensing Request SC-DR-2026-01744”.

**V39-07** — Phiếu đổi trạng thái lô có nút Hủy nhưng luôn bị từ chối; ô “Sang trạng thái” cho chọn cả bước chuyển không hợp lệ, chỉ báo khi Lưu.

**V39-08** — Câu chặn trình PO dính chữ “…(Báo giá)Chọn hợp đồng…”.

**V39-09** — Hộp kết quả “Tạo Đơn mua (PO)” và khối Kiểm tra QC hiện mã NCC thay vì tên.

**V39-10** — Nút theo vai cần xem lại: Thủ kho / Giám đốc thấy “Ghi nhận NCC xác nhận đủ”; Giám đốc thấy “Tạo phiếu nhập”, “Ghi sổ / Lưu” trên đề nghị hủy; Kế toán thấy “Xếp hàng lên kệ”; Thủ kho / Khoa Dược thấy “Điều chỉnh SL duyệt” khi yêu cầu cấp phát đang chờ duyệt; yêu cầu cấp phát đã duyệt ghi “Đã ghi sổ”.

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V38-04 | Đạt: hộp báo trước khi tạo PO từ đề nghị |
| V38-01 | Đạt: xóa PO nháp SC-PO-2026-01731, 01732 → đề nghị về Đã duyệt, hiện lại nút, có trong /po-consolidation |
| V38-03 | Đạt: PO tay thiếu nguồn SC-PO-2026-01743 bị chặn ngay khi trình |
| V38-02 | Đạt: sau BBKN-2026-0004 có “Tạo Hoá đơn mua (PI)” và “Xếp hàng lên kệ” |
| V38-05 | Đạt: thủ kho không thấy “Phát hành đơn” |

### Đạt

Mua hàng MR-01730 → PO-01733 → PR-01735 → kiểm nhập → chuyển kho SE-01739; cấp phát SC-DR-2026-01744 → SE-01745 (sổ kho −2), chặn hủy yêu cầu khi còn phiếu xuất; đưa lô đi hủy qua DTL-01748/01749; đề nghị hủy BBH-2026-0003 tới Ghi sổ (SE-01753, Nợ 642 / Có 152 45.000 ₫, ô Hội đồng hủy chỉ gợi ý hội đồng Hủy hiệu lực có tên) và hủy ngược đủ; vai Giám đốc / Kế toán không thấy chữ tiếng Anh ngoài V39-06.

### Dữ liệu thử (TEST AUTO v39)

Đã hủy: SC-MR-2026-01730, 01763, SC-PO-2026-01733, SC-PR-2026-01735 (+ SE-01739), BBKN-2026-0004, SC-DR-2026-01744, SE-01745, BBH-2026-0003 (+ SE-01753). Đã xóa nháp: SC-PO-2026-01731, 01732, 01742, 01743, 01764. Để lại: SC-DTL-2026-01748, 01749, SE-01750; lô TESTAUTO-V33-LOT1 3 Cái ở kho Chờ hủy (Chờ hủy). Tệp /files/auto39\_bb\_huy.pdf (công khai).

### Chưa kiểm

Bước khoa xác nhận nhận hàng (không thấy trên giao diện); bút toán sổ cái của phiếu cấp phát (không sinh — chưa rõ thiết kế); phạm vi khoa của test.ward; gửi đơn NCC; di động.

## Kết quả vòng 40 (17–18/12/2026, 23:35–00:06): kiểm thử tự động — tệp riêng tư, chuyển kho hai bước, đếm mù

### Vấn đề mức cao

**V40-01 — Tệp vừa tải lên vẫn nằm công khai trên đĩa, mở được khi chưa đăng nhập.** Mọi ô đính kèm tải lên dạng công khai trước (is\_private 0), chỉ chuyển riêng tư khi lưu. Bản công khai còn lại khi: lưu lỗi / bỏ ngang (quyết định hội đồng auto40\_qd.pdf mở được 200 trước khi lưu được SC-HD-2026-1769); trường bị bỏ qua khi lưu (giấy phép auto40\_bb2.pdf trên BBH-2026-0004); nội dung trùng tệp riêng tư đã có (auto40\_bb.pdf — bản ghi File bị xóa nhưng tệp trên đĩa còn, 200). Mong đợi: tải thẳng vào riêng tư.

### Vấn đề mức trung bình

**V40-02** — Phiếu kiểm kê SC-ICS-2026-01787 sau khi đếm lại: cột Thực vẫn là số lần 1 (13) trong khi Δ theo số chốt (14); tổng quan ghi “Tổng lệch giá trị −8.0k VND” còn thẻ dưới ghi “−4k ₫” (dữ liệu đúng: −4.000 ₫, SC-SR-2026-01788 trừ đúng 1).

**V40-03** — “+ Tạo lô mới” trên dòng phiếu kho chuyển sang trang Tạo Lô không điền sẵn mã lô / mã VT, quay về thì mất phiếu đang nhập.

### Vấn đề nhỏ (Thấp)

**V40-04** — Yêu cầu chuyển kho không hiện cách chuyển (Hai bước) và kho Đang chuyển; vừa duyệt đã ghi “Đã ghi sổ”; nhận có chênh lệch chỉ ghi “Đã nhận” (SC-TR-2026-01771).

**V40-05** — Bảng chọn tồn ghi “PendingKhoá”; phiếu kiểm kê “Phạm vi All Items”, lẫn “VND” với “₫”.

**V40-06** — Phiếu nhập kho / xuất kho mang nhãn đầu trang “CHUYỂN KHO” (SC-SE-2026-01767, 01745).

**V40-07** — Nút Hủy hiện nhưng luôn bị từ chối, hướng dẫn tự mâu thuẫn: SC-SR-2026-01788, SC-SE-2026-01772, SC-TR-2026-01771.

**V40-08** — test.pharmacy thấy nút “Nhập” (nhập từ tệp) trên danh sách Phiếu kho dù không có quyền import. Trang “Không có quyền truy cập” còn hiện tên DocType tiếng Anh.

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V39-01 | Đạt: thủ kho / khoa không có nút tạo / gộp / gợi ý PO; gọi thẳng API bị 403; thủ mua vẫn đủ |
| V39-02 | Đạt: hủy SC-MR-2026-01765 khi còn SC-PO-2026-01766 nháp bị chặn, nêu số PO |
| V39-03 | Đạt một phần: đường dẫn lưu là /private/files/…, curl không phiên 403; còn lỗi bản công khai (V40-01) |
| V39-04 | Đạt: lô còn hạn → lý do “Khác” |
| V39-06 | Đạt: “Phiếu xuất kho”, “Xuất kho”, “Yêu cầu cấp phát …” |

### Đạt

Nhập lô thử TESTAUTO-V40-LOT1 (SC-SE-2026-01767), lô chờ KCS bị chặn chuyển, đổi trạng thái SC-DTL-2026-01770; chuyển kho hai bước SC-TR-2026-01771 → SC-SE-2026-01772 → nhận trên di động SC-NCK-2026-01775 (4 nhận, 1 hỏng vào Biệt trữ, 1 thiếu) → “Trả về kho xuất” SC-SE-2026-01783; đếm mù SC-DKK-2026-1786 (không lộ tồn sổ cả qua API / CSV), đếm lại phải người khác, ký có nguyên nhân, tự sinh SC-SR-2026-01788; vai Dược sĩ / An toàn hóa chất không thấy nút sai quyền ngoài V40-08.

### Dữ liệu thử (TEST AUTO v40)

Đã hủy / xóa: SC-MR-2026-01765, SC-PO-2026-01766, BBH-2026-0004, SC-HD-2026-1769. Để lại (đã ghi sổ / chặn theo thiết kế): SC-SE-2026-01767, SC-DTL-2026-01770, SC-TR-2026-01771, SC-SE-2026-01772, 01776, 01779, 01783, SC-NCK-2026-01775, SC-DKK-2026-1786, SC-ICS-2026-01787, SC-SR-2026-01788. Lô TESTAUTO-V40-LOT1: Kho VTTH 14, Kho Khoa Cấp cứu 4, Kho Khoa Cấp cứu - Biệt trữ 1. Tệp còn lại: /files/auto40\_bb.pdf (trên đĩa), /files/auto40\_bb2.pdf, /private/files/auto40\_qd.pdf (2 bản).

### Chưa kiểm

Phiếu chuyển trả để đảo luồng chuyển kho; nhập thật bằng nút Nhập của Dược sĩ; đếm mù có hội đồng kiểm kê; ghi chú dòng khi nhận trên di động.

## Kết quả vòng 41 (18/12/2026, 00:12–00:28): kiểm thử tự động — tệp đính kèm, nhập Excel, mẫu in

### Vấn đề mức cao

**V41-01 — Tệp ở ô “Tài liệu đính kèm (nhiều tệp)” và ô ảnh trong dòng chi tiết không gắn vào chứng từ: vai có quyền đọc phiếu vẫn không mở được tệp.** Phiếu nhập SC-PR-2026-01793 (test.storekeeper) tải auto41\_pgh.pdf vào ô nhiều tệp → test.accountant / test.qc / test.manager đọc được phiếu nhưng mở tệp 403. BBH-2026-0004: ảnh dòng 1 auto41\_dr\_extra.pdf, test.manager 403. Bản ghi File không gắn chứng từ; xóa nháp thì File vẫn còn. (Ô đính kèm đơn thì đúng.) Suy luận: cùng cơ chế ở đơn mua, hợp đồng khung, phiếu KCS, hóa đơn, đề nghị hủy, biên bản kiểm nhập.

**V41-02 — Nhập Excel vào lưới Phiếu nhập đọc “12.500” (dấu chấm ngăn nghìn) thành 12,5, không cảnh báo.** SC-PR-2026-01793, VTTH-GAUZE-5 SL 5 đơn giá “12.500” → rate 12,5, amount 62,5; PF-01 ra tổng 40.062 đ thay vì 102.500 đ.

### Vấn đề mức trung bình

**V41-03** — Phiếu kiểm kê SC-ICS-2026-01787: dòng TỔNG cột “Thực (chốt)” = 13 trong khi dòng chi tiết = 14 (cộng lần đếm 1).

### Vấn đề nhỏ (Thấp)

**V41-04** — Phiếu kho (SC Stock Entry) không có “Tải mẫu / Nhập từ Excel”.

**V41-05** — Hộp thoại nhập lưới trên chứng từ ghi “Nhập danh mục: Chi tiết”; nút “Nhập từ Excel” cùng biểu tượng với “Tải mẫu”.

**V41-06** — Mẫu nhập Vật tư có cột “Disabled”, “… — F22”; xem trước hiện Mã “—” và “69 trường” cho mọi dòng.

**V41-07** — Tải PDF hỏng: thông báo đúng (SC-E121) nhưng máy chủ trả HTTP 500.

**V41-08** — Ô “Ảnh” của dòng đề nghị hủy nhận tệp PDF.

**V41-09** — PF-09 bản nháp chưa chọn hội đồng: câu “hội đồng hủy gồm: đã tiến hành…” trống tên thành viên.

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V40-01 | Đạt cho ô đính kèm đơn: /private/files, curl không phiên 403, 5 vai có quyền đọc mở được, ward / purchaser 403 đúng; còn V41-01 |
| V40-02 | Đạt: tạo nhanh lô TESTAUTO-V41-LOT1 trong hộp thoại, phiếu không mất |
| V40-04 | Đạt: ô “Cách chuyển” có gợi ý |
| V40-07 | Đạt: SC-TR-2026-01771, SC-SE-2026-01772, SC-SR-2026-01788 không còn nút Hủy, có “Không hủy được” |
| V40-08 | Đạt: test.pharmacy không còn nút Nhập |
| V40-02 (kiểm kê) | Đạt ở dòng chi tiết (14); dòng tổng còn sai (V41-03) |

### Đạt

Mọi upload trả /private/files (is\_private 1); bỏ ngang / lưu lỗi không lộ tệp; PDF hỏng bị chặn; curl không phiên 403; nhập Excel vào lưới phiếu nhập (loại dòng sai mã / SL âm, ngày dạng dd/mm/yyyy đúng); nhập danh mục Vật tư bước xem trước chặn khi có lỗi; nút Nhập danh mục theo quyền; in PF-01, PF-02, PF-03, PF-09 đủ tiêu đề, số liệu, chữ ký, dấu NHÁP.

### Dữ liệu thử (TEST AUTO v41)

Đã xóa: SC-HD-2026-1794, BBH-2026-0004, SC-PR-2026-01793, SC-SE-2026-01792. Còn lại: 3 bản ghi File mồ côi (auto41\_pgh.pdf ×2, auto41\_dr\_extra.pdf); lô TESTAUTO-V41-LOT1 (chưa có tồn).

### Chưa kiểm

Ô đính kèm hóa đơn mua (chỉ có ô nhiều tệp); tệp ô nhiều tệp có được gắn khi Ghi nhập kho không; nhập Excel cho yêu cầu chuyển kho / phiếu lĩnh / phiếu kiểm kê; CSV dấu phẩy thập phân; Get PDF; di động; nút Hủy trên SC-ICS-2026-01787 khi phiếu điều chỉnh không hủy được.

## Kết quả vòng 42 (18/12/2026, 00:36–00:53): kiểm thử tự động — tệp đính kèm, nhập Excel, di động

### Vấn đề mức cao

Không có.

### Vấn đề mức trung bình

**V42-01 — Hóa đơn mua: để trống “Số HD NCC” thì không lưu được nhưng ô không có dấu sao bắt buộc, thông báo không nêu ô nào.** test.accountant lập hóa đơn mới → 417 MandatoryError, toast “Thiếu trường bắt buộc…”, không ô nào tô đỏ. Mỗi lần lưu hỏng để lại một bản ghi File; sau khi lưu được (SC-PI-2026-01797) cả 3 bản auto42\_pi.pdf cùng gắn vào hóa đơn.

**V42-02 — PF-01 in đơn giá lẻ bị làm tròn, số trên phiếu không khớp.** SC-PR-2026-01795 dòng VTTH-GAUZE-5 SL 3 đơn giá 12,5 (CSDL đúng) → PF-01 in đơn giá 12, thành tiền 38; dòng Cộng 1.259.604 thay vì 1.259.604,5.

### Vấn đề nhỏ (Thấp)

**V42-03** — Ô “Ảnh” của dòng đề nghị hủy vẫn chọn và lưu được PDF (accept vẫn gồm .pdf).

**V42-04** — Nhãn viết tắt / thiếu dấu: “Thông tin HD”, “Ngày HD”, “Số HD NCC”; phiếu kho “Loại GT”.

**V42-05** — Di động /m/receiving: phiếu nhập không có đơn mua vẫn hiện “(SL PO: 0)” mỗi dòng.

**V42-06** — Di động /m/approve: “Đối tượng” hiện mã NCC (SC-SUP-01359) thay vì tên.

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V41-01 | Đạt: tệp ở ô nhiều tệp của SC-PR-2026-01795, SC-PO-2026-01796, SC-PI-2026-01797 và đề nghị hủy gắn đúng chứng từ; vai có quyền đọc 200, không quyền 403, không phiên 403; xóa nháp thì tệp biến mất theo |
| V41-02 | Đạt: “12.500” / “12,5” / “1.234.567” vào phiếu nhập lưu đúng 12500 / 12,5 / 1234567; phiếu kho kiểm lưới đúng |
| V41-04 / 05 / 06 | Đạt: tiêu đề hộp nhập; mẫu danh mục “Ngừng sử dụng”, xem trước hiện mã; PDF hỏng 417 với thông báo SC-E121 |
| V41-08 | Chưa đạt (V42-03) |

### Đạt

Di động 390×844 với thủ kho / khoa / Trưởng phòng VT: không tràn ngang, không chữ tiếng Anh, không lỗi HTTP / console; tra cứu đúng tồn; tiếp nhận hàng NCC đủ thông tin, khoa không thấy phiếu nhập; duyệt hóa đơn trên di động; nhiệt độ hiện đúng ngưỡng; hủy hóa đơn đã duyệt qua nút; xóa nháp xóa theo tệp. Ghi nhận: các tài khoản thử test.ward / storekeeper / pharmacy có phạm vi kho không giới hạn (cấu hình).

### Dữ liệu thử (TEST AUTO v42)

Đã xóa: SC-PR-2026-01795, BBH-2026-0004, SC-PO-2026-01796 (kèm tệp). Đã hủy: SC-PI-2026-01797 (kèm 3 bản ghi File auto42\_pi.pdf). Không phát sinh bút toán kho; lô TESTAUTO-V33-LOT1 không đổi.

### Chưa kiểm

Nhận chuyển kho trên di động (không có phiếu đang chờ); ghi số đo nhiệt độ thật; lưu phiếu kho sau khi nhập Excel; nhập Excel vào đơn mua; ô “Nguồn” dòng đơn mua (chưa rõ do giao diện hay script); nút In trong SPA (thanh /printview còn “Print / Get PDF” của Frappe).

## Kết quả vòng 43 (18/12/2026, 01:00–01:21): kiểm thử tự động — đấu thầu, hợp đồng khung

### Vấn đề mức cao

**V43-01 — Ô đơn giá (tiền) bỏ dấu thập phân mà không báo, giá trị bị nhân 10.** Phiếu nhập nháp SC-PR-2026-01805: gõ Đơn giá “12,5” → ô hiện 125, lưu 125 / thành tiền 375; “12.5” cũng ra 125, “1.234,5” ra 12.345. Đơn giá dòng đơn mua cũng vậy. Ô SL nhận nhận “2,5” bình thường.

### Vấn đề mức trung bình

**V43-02** — Hợp đồng khung do test.tender tạo từ kết quả (SC-FC-2026-01809): ô sửa được nhưng không có nút Lưu / Trình duyệt, không câu báo nào (vai đấu thầu chỉ có quyền đọc hợp đồng).

**V43-03** — Chứng từ đã ghi sổ không mở được tệp đính kèm: SC-KQLCNT-2026-1808 ô “Quyết định (scan)” chỉ hiện chữ đường dẫn; SC-FC-2026-01809 mục “Tệp đính kèm” hiện “—” dù có bản scan.

**V43-04** — Kế hoạch lựa chọn nhà thầu đã duyệt (SC-KHLCNT-2026-1806): hộp “Nhập quyết định phê duyệt” không có ô tải bản scan; màn xem “Tệp quyết định —”.

### Vấn đề nhỏ (Thấp)

**V43-05** — PF-01: số 37,5 nhưng bằng chữ “Ba mươi tám đồng”.

**V43-06** — Kế toán không xóa được hóa đơn mua nháp của mình (SC-PI-2026-01804).

**V43-07** — Ngày hết hạn hợp đồng khung lệch 1 ngày: tạo từ kết quả ra 17/12/2027, nhập Ngày ký trên form ra 18/12/2027.

**V43-08** — Bảng gói thầu của kế hoạch mới hướng dẫn bấm “+ Thêm dòng” nhưng chỉ có nút “Thêm gói thầu” (hiện sau khi lưu).

**V43-09** — Gói thầu của kế hoạch đã hủy (SC-GT-2026-1807) về “Dự kiến”, vẫn sửa được, không xóa được vì hợp đồng đã hủy còn liên kết.

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V42-01 | Đạt: ô Số HĐ NCC có dấu sao, chặn ngay trên form với câu nêu tên ô |
| V42-02 | Đạt: PF-01 in 12,5 / 37,5 (bằng chữ còn lệch — V43-05) |
| V42-03 | Đạt: ô Ảnh chỉ nhận ảnh, ép PDF qua API hoặc giao diện bị chặn khi Lưu |
| V42-05 / 06 | Đạt: di động không còn “(SL PO: 0)”; Chờ duyệt hiện tên NCC kèm mã |

### Đạt

Lập kế hoạch và gói thầu, tự sinh mốc tiến độ; duyệt kế hoạch 2 bậc, gói khóa; tiến trình gói tới kết quả; chặn giá trúng vượt giá gói; ghi nhận kết quả (tệp riêng tư); hợp đồng khung chặn trình khi thiếu scan / bảo đảm, duyệt 2 bậc (người trình không tự duyệt), “Đang hiệu lực”; tệp riêng tư ward 403 / auditor 200; hủy ngược hợp đồng → kết quả → kế hoạch; test.auditor chỉ xem.

### Dữ liệu thử (TEST AUTO v43)

Đã hủy: SC-KHLCNT-2026-1806, SC-KQLCNT-2026-1808, SC-FC-2026-01809. Đã xóa: SC-PI-2026-01804 (bằng Administrator), SC-PR-2026-01805, BBH-2026-0004. Để lại: gói SC-GT-2026-1807 (“Dự kiến”, không xóa được); 6 bản ghi File auto43\_real.pdf gắn kết quả / hợp đồng đã hủy. Không phát sinh tồn kho.

### Chưa kiểm

Xuất file công khai kết quả; phụ lục hợp đồng; yêu cầu vật tư từ hợp đồng khung; hủy thầu từng phần; nhà thầu mới; mua sắm tập trung; giải trình giá trúng phần cao hơn dự toán; hội đồng; đấu thầu trên di động; in kế hoạch.

## Kết quả vòng 44 (18/12/2026, 01:29–01:55): kiểm thử tự động — đơn giá lẻ, phụ lục, đơn mua theo hợp đồng

### Vấn đề mức cao

**V44-01 — Ô tiền: gõ dấu chấm phân cách nghìn bị hiểu là thập phân, sai 1000 lần, không báo.** SC-PR-2026-01810, gõ từng phím: “12.500” → 12,5; “1.234” → 1,23; “1.234,5” → 1,23. Dán cùng chuỗi thì đúng (12.500; 1.234,5) — gõ và dán cho kết quả khác nhau.

### Vấn đề mức trung bình

**V44-02** — Màn xem chỉ đọc làm tròn đơn giá lẻ: hợp đồng SC-FC-2026-01816 hiện 1.471 / 1.401 ₫ (thật 1.470,5 / 1.400,5), lịch sử giá, yêu cầu vật tư, đơn mua SC-PO-2026-01820 (1.401 × 100 ≠ 140.050), báo cáo /contract-execution. Chế độ sửa, PF-20 và CSDL đúng.

**V44-03** — Nút “Tạo Yêu cầu vật tư” trên hợp đồng khung hiện với Mua sắm / Đấu thầu dù không có quyền tạo yêu cầu vật tư; SC-MR-2026-01819 do test.purchaser tạo bị bỏ dở (chỉ xem, thiếu Loại, Kho nhận).

**V44-04** — Hợp đồng đã có phụ lục hiệu lực không hủy được, thông báo dẫn vòng tròn (“xử lý phụ lục trước” → phụ lục “không hủy được”); nút Hủy trên phụ lục hiệu lực vẫn hiện. Lối ra: phụ lục Thanh lý (SC-PLHD-2026-1822).

### Vấn đề nhỏ (Thấp)

**V44-05** — Lịch sử giá không đóng dòng giá cũ (cả hai “từ 18/12/2026 — đến —”).

**V44-06** — Báo cáo thực hiện hợp đồng: định nghĩa “Đã đặt (PO đã gửi + lệnh giao đã duyệt)” nhưng tính cả PO đã duyệt chưa gửi.

**V44-07** — Tạo đơn mua từ yêu cầu vật tư: ở lại trang, không có liên kết tới đơn mua SC-PO-2026-01820.

**V44-08** — Gói thầu của kế hoạch đã hủy (SC-GT-2026-1807): ô khóa nhưng vẫn còn nút “Lấy giá…”, “Hủy thầu”.

**V44-09** — Tải tệp trùng nội dung hiện tên tệp cũ (auto43\_real.pdf); lưu lỗi để lại tệp mồ côi (auto44\_fc.pdf).

**V44-10** — Vai chỉ xem vẫn thấy nút “Hoàn tác”.

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V43-01 | Đạt khi gõ “12,5”, “12.5”, “1234,5”, “12500” trên phiếu nhập, đơn mua, hóa đơn, kết quả trúng thầu: hiển thị, CSDL, in PF-01 / PF-05, bằng chữ đúng. Dấu chấm ngăn nghìn còn lỗi (V44-01) |
| V43-02 | Đạt: test.tender mở hợp đồng nháp chỉ xem, có lời nhắc |
| V43-03 | Đạt: tệp trên màn xem là liên kết; vai có quyền 200, test.ward 403 |
| V43-04 | Đạt: “Nhập quyết định phê duyệt” có ô bản scan |
| V43-06 / 07 | Đạt: kế toán xóa nháp hóa đơn; hạn hợp đồng 12 tháng trừ 1 ngày ở cả hai cách |
| V43-09 | Ô khóa; nút hành động còn (V44-08) |

### Đạt

Kế hoạch → gói → kết quả (đơn giá lẻ) → hợp đồng khung hiệu lực (duyệt 2 bậc); phụ lục đổi giá và đổi số lượng cập nhật hợp đồng đúng; yêu cầu vật tư / đơn mua lấy giá hợp đồng (khóa), số còn lại giảm đúng; hủy đơn mua trả lại số lượng; phụ lục Thanh lý; báo cáo hợp đồng đúng số (trừ V44-02, 06).

### Dữ liệu thử (TEST AUTO v44)

Đã xóa: SC-PR-2026-01810, SC-PO-2026-01811, SC-PI-2026-01812. Đã hủy: SC-MR-2026-01819, SC-PO-2026-01820. Để lại (chặn theo thiết kế): SC-FC-2026-01816 (Đã thanh lý), SC-PLHD-2026-1817 / 1818 / 1822, SC-KQLCNT-2026-1815, SC-KHLCNT-2026-1813, SC-GT-2026-1814. Tệp mồ côi /private/files/auto44\_fc.pdf (02c1bb8839). Không phát sinh tồn kho.

### Chưa kiểm

Báo giá NCC nháp; gõ / dán nhiều giá trị trên đơn mua / hóa đơn / kết quả; test.tender bấm “Tạo Yêu cầu vật tư”; áp giá mới cho hàng chưa giao và các loại phụ lục khác; phụ lục đổi giá khi có đơn mua mở; di động.

## Kết quả vòng 45 (18/12/2026, 02:02–02:21): kiểm thử tự động — ô tiền, báo giá và so sánh báo giá

### Vấn đề mức cao

Không có.

### Vấn đề mức trung bình

**V45-01 — So sánh báo giá cho chọn và ghi sổ một báo giá còn nháp, không cảnh báo khi báo giá được chọn đắt hơn.** test.purchaser: SC-BG-2026-01826 (125 đ, đã duyệt), SC-BG-2026-01828 (157,5 đ, nháp); so sánh SC-SSBG-2026-1829 chọn 01828 với lý do “giá thấp nhất” → ghi sổ được. Đơn mua SC-PO-2026-01830 theo báo giá 01826 (không phải báo giá được chọn) cũng không cảnh báo; so sánh đã ghi sổ không có nút tạo đơn mua.

**V45-02 — Báo giá nháp SC-BG-2026-01828 không xóa được sau khi so sánh SC-SSBG-2026-1829 đã hủy** (“So sánh báo giá … đang liên kết”); so sánh đã hủy không có nút xóa.

### Vấn đề nhỏ (Thấp)

**V45-03** — Ô tiền: gõ “1,234” ra 1,23 không báo; gõ “-5” nhận số âm không báo đỏ ngay.

**V45-04** — Báo giá NCC không tự tính Thành tiền khi đang nhập (chỉ sau khi Lưu).

**V45-05** — Ô chọn Báo giá trên dòng đơn mua liệt kê cả báo giá nháp và báo giá NCC khác (máy chủ chặn khi lưu).

**V45-06** — Nút Hủy trên báo giá đang được so sánh / đơn mua liên kết không báo trước “Không hủy được”; báo giá / so sánh đã duyệt hiện nhãn “Đã ghi sổ”.

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V44-01 / 02 | Đạt: gõ, dán, insertText 8 chuỗi trên phiếu nhập, đơn mua, hóa đơn, báo giá, kết quả trúng thầu — cùng kết quả; CSDL 1234.5; PF-01 / PF-05 và bằng chữ khớp; màn chỉ đọc 1.234,5 |
| V44-03 | Đạt: purchaser / tender không còn nút, API 403 |
| V44-04 / 05 / 06 | Đạt: phụ lục và hợp đồng có phụ lục hiện “Không hủy được” |
| V44-07 | Đạt: yêu cầu vật tư có “Đơn mua đã lập” |
| V44-08 | Đạt: SC-GT-2026-1807 chỉ còn Danh sách, Lịch sử sửa |
| V44-10 | Đạt: vai chỉ xem không còn “Hoàn tác” |

### Đạt

Báo giá NCC → duyệt 1 bậc; đơn mua theo báo giá (đơn giá khóa 12,5) → duyệt; chặn báo giá NCC khác khi lưu; hủy ngược theo thứ tự sau khi gỡ liên kết; người lập xóa nháp phiếu nhập, đơn mua, hóa đơn, kết quả trúng thầu.

### Dữ liệu thử (TEST AUTO v45)

Đã xóa: SC-PR-2026-01823, SC-PO-2026-01824, SC-PI-2026-01825, SC-KQLCNT-2026-1827. Đã hủy: SC-PO-2026-01830, SC-SSBG-2026-1829, SC-BG-2026-01826. Còn nháp không xóa được: SC-BG-2026-01828 (V45-02). Tệp: /private/files/ta45\_baogia.pdf (2 bản, gắn báo giá). Không phát sinh tồn kho.

### Chưa kiểm

Phụ lục gia hạn / thay hàng trên hợp đồng mới (sẽ để lại hợp đồng không hủy được); quy tắc tối thiểu 3 báo giá khi vượt ngưỡng; lưu giá âm trên các chứng từ khác; in hóa đơn mua / kết quả trúng thầu; di động.

## Kết quả vòng 46 (18/12/2026, 02:26–02:46): kiểm thử tự động — báo giá, cảnh báo, kiểm toán, Tổng quan

### Vấn đề mức cao

Không có.

### Vấn đề mức trung bình

**V46-01 — Trung tâm cảnh báo không giới hạn theo vai.** test.storekeeper và test.accountant thấy đủ 11 cảnh báo đang mở như test.manager (sự cố hóa chất, tủ lạnh vắc xin, HIS, chênh lệch công nợ, gửi email đơn…), có nút Xử lý / Tạm ẩn / Phân công. test.ward bị chặn trang nhưng API get\_list vẫn đọc được 37 cảnh báo (tiêu đề có số dư công nợ).

**V46-02 — So sánh báo giá ghi sổ được khi có báo giá nháp / hết hạn và lấy báo giá nháp làm mốc giá thấp nhất** (SC-SSBG-2026-1836 gồm SC-BG-2026-01834 nháp, SC-BG-2026-01835 hết hạn).

**V46-03 — Thẻ Tổng quan mở danh sách không lọc**: “1 Đơn mua đang chờ” → 27 bản ghi; “2 Hợp đồng hết hạn trong 30 ngày” → 16; “0 Lô hết hạn” → 47; “Vật tư dưới tồn an toàn” mở trang phân hệ Kho. (Số trên thẻ đúng.)

**V46-04 — Sắp xếp “Mức độ” ở /alerts đưa Nghiêm trọng xuống cuối** (xếp theo mã tiếng Anh), không đổi chiều được.

### Vấn đề nhỏ (Thấp)

**V46-05** — Báo giá đã duyệt nhưng hết hạn bị chặn với câu “chưa được duyệt”; báo giá hết hạn vẫn trình / duyệt được không cảnh báo.

**V46-06** — Ô tiền gõ “1,234” thành 1,23 không có thông báo.

**V46-07** — Tải tệp trùng nội dung hiện tên tệp cũ (ta45\_baogia.pdf); lưu lỗi để lại File mồ côi bb0d57d76d.

**V46-08** — Cảnh báo cũ “Item … dưới safety stock”; “HIS HIS”; nhãn “Tạm ẩn 15/12/2026 13:32” đã quá hạn vẫn hiện; thông báo so sánh dùng “đ”.

**V46-09** — Vai kiểm toán trên đơn mua nháp vẫn sửa được ô dòng và ô ngày (không lưu được); Lịch sử sửa không ghi người thao tác thay.

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V45-01 | Đạt: thiếu lý do / lý do “giá thấp nhất” sai bị chặn; chọn báo giá nháp / hết hạn làm báo giá trúng bị chặn |
| V45-02 | Đạt: test.purchaser xóa nháp SC-BG-2026-01828 bằng nút |
| V45-03 | Đạt phần số âm (“-5” → 5); 3 chữ số lẻ còn V46-06 |
| V45-04 | Đạt: báo giá tính Thành tiền / Tổng ngay |
| V45-05 | Đạt: ô báo giá dòng đơn mua chỉ gợi ý báo giá đã duyệt đúng NCC, đơn giá tự điền và khóa |
| V45-06 | Đạt: báo giá đang dùng có “Không hủy được”; nhãn Đã duyệt / Hết hạn / Đã chọn báo giá |

### Đạt

Báo giá trình → duyệt 1 bậc; chặn hiệu lực trước ngày báo giá; trạng thái báo giá nháp khóa; bộ lọc /alerts khớp DB; hộp thoại cảnh báo tiếng Việt; test.ward bị chặn trang /alerts; kiểm toán không có nút Lưu / Xóa / Hủy, API 403; Lịch sử sửa khớp bảng Version; số trên Tổng quan đúng; Chờ tôi duyệt hợp lý.

### Dữ liệu thử (TEST AUTO v46)

Đã xóa nháp: SC-PO-2026-01839, SC-SSBG-2026-1837, 1838, SC-BG-2026-01834; SC-BG-2026-01828 (v45). Đã hủy: SC-SSBG-2026-1836, SC-BG-2026-01832, 01833, 01835. Tệp: 3 bản ghi File gắn báo giá đã hủy (trỏ /private/files/ta45\_baogia.pdf), 1 mồ côi bb0d57d76d. Không đổi tồn, không xử lý cảnh báo nào.

### Chưa kiểm

Xử lý / tạm ẩn / phân công thật trên cảnh báo (không có cảnh báo do dữ liệu thử); bấm Xử lý bằng vai kế toán / thủ kho; trang nhật ký truy vết riêng; Tổng quan các vai còn lại; di động; gửi đơn mua nguồn báo giá tới nhận hàng.

## Kết quả vòng 47 (18/12/2026, 02:54–03:30): kiểm thử tự động — cảnh báo theo vai, hồi quy luồng chính

### Vấn đề mức cao

**V47-01 — Hủy phiếu chuyển kho khi lô đã chuyển tiếp đi nơi khác làm tồn lô bị âm.** SC-SE-2026-01847 chuyển 5 cái lô VTTH-SYR-5ML-202812-007 sang Kho Khoa Dược; SC-TR-2026-01850 / SC-SE-2026-01851 chuyển tiếp 3 cái sang Kho Khoa ICU; test.manager hủy 01847 thành công → lô tại Kho Khoa Dược −3. (Kho Khoa Dược / Kho Trung chuyển có sẵn nhiều dòng âm ở lô trống, có thể cùng nguyên nhân.)

**V47-02 — Hủy được biên bản kiểm nhập BBKN-2026-0005 và phiếu nhập SC-PR-2026-01840 khi hàng của lô vẫn còn ở Kho Khoa ICU** (2 cái, lô quay về Chờ KCS / Khóa, không xuất / chuyển được nữa).

**V47-03 — Sáu vai (Mua sắm, Kiểm toán, QC, An toàn hóa chất, BHYT, Đấu thầu) vào trang Cảnh báo nhưng không đọc được cảnh báo nào**, trang hiện “0 cảnh báo”; API 403 vì SC Alert không cấp quyền đọc cho các vai này (test.purchaser lẽ ra thấy 12, test.auditor 37).

### Vấn đề mức trung bình

**V47-04** — Ô “Cảnh báo đang mở” trên Tổng quan đếm toàn viện cho mọi vai (11 · 4 · 7), bấm vào /alerts chỉ 2 / 1 / 0; ô “Tồn thấp” bảng tin di động cũng vậy.

**V47-05** — Bảng tin di động của thủ kho báo “Không có cảnh báo” dù có 2 cảnh báo trong phạm vi (lọc thêm phía máy khách chỉ cảnh báo giao cho mình).

### Vấn đề nhỏ (Thấp)

**V47-06** — Trang chi tiết cảnh báo còn tiếng Anh / mã nội bộ: “Snooze”, “Rule”, “Link tham chiếu DocType”, “Document”, “Escalation…”, lựa chọn Critical / Warning / Info, Acknowledged / Acted Upon / Dismissed / Escalated, chú thích “UC-34 4a”, “UX-B05”.

**V47-07** — Số tiền rút gọn làm tròn lệch: “8k ₫” cho 7.500 ₫; “5k ₫” cho 4.500 ₫; phiếu kiểm kê “−1.5k” và “−2k” cùng trang.

**V47-08** — Ô chọn Kho ở Báo cáo kho xếp kho tạm lên đầu, kho chính dồn cuối.

**V47-09** — So sánh có báo giá nháp đã hết hạn chỉ báo “chưa được duyệt”, không nêu hết hiệu lực; báo giá hết hạn vẫn “Nháp” và còn nút Trình duyệt.

**V47-10** — Đợt kiểm kê SC-DKK-2026-1858 ghi “Đếm lại 0” trong khi phiếu đếm ghi 1 dòng đếm lại; ô Tiến độ trống khi đang đếm.

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V46-01 | Đạt với thủ kho (5), kế toán (1), khoa (0, bị chuyển 403), Trưởng phòng VT (37); thao tác ngoài phạm vi (get, snooze, assign, set\_value) đều 403. Vai khác: V47-03 |
| V46-04 | Đạt: sắp Mức độ — Nghiêm trọng trước; lọc khớp DB |
| V46-03 | Đạt: “1 Đơn mua đang chờ” → 1 (Bỏ lọc → 26); “2 Hợp đồng hết hạn” → 2; lô hết hạn → R-04 30 ngày; giá trị tồn → /stock-balance khớp. Ô Cảnh báo: V47-04 |
| V46-05 | Đạt: báo giá hết hạn không trình duyệt được |
| V46-02 | Đạt: so sánh có báo giá nháp bị chặn (lý do: V47-09) |

### Đạt

Phiếu nhập không PO đơn giá “1.500” (30.000 ₫, sinh lô Chờ KCS); kiểm nhập ký đủ chuyển hàng vào kho; chuyển kho một bước; cấp phát cho khoa hai bước tới “Đã nhận đủ”; kiểm kê đếm mù có chênh lệch tới điều chỉnh SC-SR-2026-01860; R-01 / R-02 / tồn kho khớp sổ; các chặn hủy theo thiết kế; di động không tràn ngang, không tiếng Anh.

### Dữ liệu thử (TEST AUTO v47)

Đã xóa: SC-SSBG-2026-1866, SC-BG-2026-01865, 01864. Đã hủy: SC-SE-2026-01847, BBKN-2026-0005 (kèm SC-SE-2026-01844), SC-PR-2026-01840. Để lại (chặn hủy): SC-TR-2026-01850, SC-SE-2026-01851, SC-NCK-2026-01854, SC-SE-2026-01855, SC-DKK-2026-1858, SC-ICS-2026-01859, SC-SR-2026-01860. Phiếu bù tồn âm do V47-01: SC-SE-2026-01872, 01874 (Nhập kho Kho Khoa Dược). Lô VTTH-SYR-5ML-202812-007: Kho Khoa ICU 2 cái (khóa Chờ KCS), nơi khác 0.

### Chưa kiểm

Báo giá đã duyệt rồi mới hết hạn trong so sánh; ô tìm Tra cứu di động; di động vai kế toán / mua sắm; bấm thẻ Cảnh báo / Dưới tồn an toàn trên Tổng quan; xử lý thật cảnh báo trong phạm vi.

## Kết quả vòng 48 (18/12/2026, 03:37–04:12): kiểm thử tự động — hủy ngược, cảnh báo theo vai, mua hàng có PO

### Vấn đề mức cao

Không có.

### Vấn đề mức trung bình

**V48-01 — Hóa đơn của lần nhận một phần bị so với toàn bộ PO, báo “Lệch”, phải trình Giám đốc và bị tạm giữ thanh toán.** SC-MR-2026-01900 → PO SC-PO-2026-01901 (30 × 3.000 ₫) → nhận 10 (SC-PR-2026-01903, BBKN-2026-0007) → PI SC-PI-2026-01910: “hóa đơn 30.000, đơn mua 90.000 (lệch 66,67%), phiếu nhập 30.000 (lệch 0%)”, bắt giải trình, quy tắc “Hóa đơn mua lệch 3 chiều”, sau ghi sổ “Lệch 60.000 ₫ — Tạm giữ thanh toán”. Mong đợi: so với phần đã nhận.

**V48-02 — Trang chi tiết cảnh báo vẫn là biểu mẫu thô có tiếng Anh (low\_stock, Critical / Warning, “— Chọn DocType —”, “Lý do snooze”, tiêu đề cũ “Item … dưới safety stock”), mọi ô sửa được và có nút Lưu, kể cả cảnh báo đã xử lý (thủ kho, SC-ALR-2026-00000799).** Mong đợi: chỉ đọc, thao tác qua nút.

**V48-03 — Đợt kiểm kê: dòng phiếu trong bảng “Phiếu đếm theo kho” không cập nhật (SC-DKK-2026-1898 / SC-ICS-2026-01899: 0 / 0 trong khi đầu đợt 1 / 1; đợt demo SC-DKK-2026-1162 cũng lệch); danh sách đợt không có cột “Chờ đếm lại”; khi đếm mù các ô chênh lệch hiện 0 thay vì “—”.**

### Vấn đề nhỏ (Thấp)

**V48-04** — Báo giá hết hạn SC-BG-2026-01896: ô Trạng thái “Hết hạn” nhưng nhãn đầu trang và khung Phê duyệt vẫn “Nháp”.

**V48-05** — Phiếu so sánh chọn và lưu được báo giá nháp / hết hạn, chỉ bị chặn khi Ghi sổ.

**V48-06** — Đợt và phiếu kiểm kê đã hủy vẫn có nút Trình duyệt, Lưu, Ghi sổ.

**V48-07** — Câu chặn hủy phiếu nhập không nêu tên biên bản kiểm nhập cần hủy trước; hộp thoại hủy biên bản không báo trước phiếu kho sẽ bị đảo.

**V48-08** — Lặp số “90.000 ₫ 90.000 ₫” (PO), “33.000 ₫ 33.000 ₫” (PI); bảng tin di động mua sắm ghi ngày ISO “2027-01-09”; hộp thoại Duyệt có nút “Hủy” dễ lẫn.

**V48-09** — Tạo PO từ đề nghị không mở PO vừa tạo; Báo cáo kho “Đến ngày” mặc định hôm qua; di động kế toán / mua sắm mở vào Tra cứu tồn kho và có tab Tiếp nhận.

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V47-01 / 02 | Hủy sai thứ tự (SE-01883, BBKN-0006, PR-01876) đều bị chặn, nêu lô / kho / số còn; hủy đúng thứ tự ngược đi hết, lô về 0 |
| V47-03 | get\_count SC Alert: mua sắm 12, kiểm toán 39, QC 0, BHYT 4, đấu thầu 1 — không còn 403, khớp /alerts |
| V47-04 / 05 | Ô Cảnh báo đang mở khớp /alerts với 8 vai; bảng tin di động thủ kho 2 cảnh báo |
| V47-07 / 08 | Tiền dưới 1 triệu ghi đủ; ô chọn Kho nhóm theo kho chính |
| V47-09 | Báo giá quá hạn “Hết hạn”, không có nút Trình duyệt; so sánh nêu đủ lý do |

### Đạt

Nhập không PO → kiểm nhập; yêu cầu vật tư → duyệt; PO từ đề nghị theo HĐ khung → duyệt; nhận một phần (PO 33,3%); hóa đơn ghi sổ; hủy ngược chuỗi PO (trả 30 đơn vị về HĐ khung); di động kế toán / mua sắm không tràn, không tiếng Anh.

### Dữ liệu thử (TEST AUTO v48)

Đã hủy: SC-PR-2026-01876, 01903; BBKN-2026-0006, 0007; SC-SE-2026-01880, 01883, 01886, 01907; SC-MR-2026-01900, SC-PO-2026-01901, SC-PI-2026-01910; đợt SC-DKK-2026-1898 và phiếu SC-ICS-2026-01899 (Đã hủy, để lại). Đã xóa: SC-SSBG-2026-1897, SC-BG-2026-01896. Lô thử về 0 ở mọi kho.

### Chưa kiểm

Đề nghị thanh toán và công nợ (vướng V48-01); số dư HĐ khung sau hủy PO; mở khóa Kho Khoa ICU sau hủy đợt; lưu thật trên trang cảnh báo.

## Kết quả vòng 49 (18/12/2026, 04:21–04:49): kiểm thử tự động — giao nhiều lần, hóa đơn, thanh toán

### Vấn đề mức cao

**V49-01 — Đơn mua có nhiều phiếu nhập: hóa đơn từng lần vẫn “Lệch”, tạm giữ thanh toán, Giám đốc duyệt rồi vẫn không thanh toán được.** SC-PO-2026-01921 (60 × 3.000 ₫) nhận 3 lần SC-PR-2026-01923 / 01930 / 01937 (20 / 20 / 15, có biên bản kiểm nhập); hóa đơn SC-PI-2026-01944 / 01945 (60.000 ₫) báo “đơn mua 165.000 (lệch 63,64%), phiếu nhập 165.000”, phải giải trình, qua Giám đốc, sau ghi sổ vẫn “Tạm giữ thanh toán”, Lịch thanh toán không chọn được; chỉ hóa đơn cuối “Khớp”. Mong đợi: so với chính phiếu nhập trên hóa đơn.

### Vấn đề mức trung bình

**V49-02** — Hóa đơn ghi số lượng vượt phiếu nhập (SC-PI-2026-01946: 20 so với 15 đã nhận) vẫn lưu được, câu báo chỉ là “lệch” chung, không nói vượt 5 cái.

**V49-03** — Phiếu QC nháp của phiếu nhập đã hủy (SC-QI-2026-01925 / 01932 / 01939, cùng 18 phiếu từ các vòng trước) vẫn “Chờ KCS” trong việc của QC, còn nút Lưu / Đạt tất cả.

**V49-04** — Thủ kho không xem được cảnh báo “Thiếu chứng từ nhận hàng” của phiếu nhập mình lập (SC-ALR-2026-00001926); mua sắm cũng không; chỉ Trưởng phòng VT mở được.

### Vấn đề nhỏ (Thấp)

**V49-05** — Phiếu kiểm kê đã hủy SC-ICS-2026-01595: “-20.000 ₫ ₫” và còn nút “Tạo bản sửa đổi”.

**V49-06** — Hộp thoại hủy phiếu nhập không báo trước sẽ bị chặn vì còn biên bản kiểm nhập (chỉ báo sau khi bấm).

**V49-07** — Hộp thoại Tạm ẩn / Phân công trên cảnh báo vẫn dùng nút “Hủy” để đóng.

**V49-08** — Thông báo đối chiếu cũ không mất sau khi Lưu, chồng với câu mới.

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V48-01 | Chưa đạt khi có từ 2 phiếu nhập (V49-01) |
| V48-02 | Đạt: cảnh báo không có Lưu, 0 ô sửa, không tiếng Anh, còn đủ nút thao tác |
| V48-03 | Đạt: cột Chờ đếm lại; ô chênh lệch ẩn trước khi chốt (chưa thử đợt mới có đếm lại) |
| V48-04 … V48-09 | Đạt: nhãn Hết hạn, cảnh báo khi lưu so sánh, đợt đã hủy chỉ còn In, câu chặn nêu biên bản, hộp thoại hủy biên bản nêu phiếu kho, không lặp số tổng, ngày dd/mm/yyyy, nút Quay lại, mở PO vừa tạo, Đến ngày là hôm nay, tab di động theo vai |

### Đạt

Đề nghị → đơn mua → 3 lần nhận có hội đồng (PO 55/60); chặn hóa đơn trùng; sổ cái 331 khớp tuổi nợ và R-08 (181.500 ₫); Lịch thanh toán nêu lý do không chọn được; Báo cáo tài chính ngày mặc định 18/12/2026; hủy ngược cả chuỗi (trả 60 đơn vị về SC-FC-2026-00807).

### Dữ liệu thử (TEST AUTO v49)

Đã hủy: SC-MR-2026-01920, SC-PO-2026-01921, SC-PR-2026-01923 / 01930 / 01937, BBKN-2026-0008 / 0009 / 0010 (SE-01927 / 01934 / 01941 đã đảo), SC-PI-2026-01944 / 01945 / 01946. Đã xóa: SC-BG-2026-01974, SC-SSBG-2026-1975. Để lại: SC-QI-2026-01925 / 01932 / 01939 (V49-03). Lô thử về 0.

### Chưa kiểm

Đề nghị thanh toán / phiếu chi (vướng V49-01); đợt kiểm kê mới có đếm lại; biên bản đối chiếu công nợ kỳ mới; tab Chi phí vật tư kỳ và Quyết toán BHYT.

## Kết quả vòng 50 (18/12/2026, 04:53–05:21): kiểm thử tự động — thanh toán

### Vấn đề mức cao

**V50-01 — Phiếu chi lập từ đề nghị thanh toán đã duyệt chi được hóa đơn ngoài đề nghị, vượt số tiền đã duyệt, kế toán tự duyệt.** Đề nghị SC-DNTT-2026-02012 (3 hóa đơn, 181.500) đã duyệt; hủy phiếu chi đầu SC-PE-2026-02013; test.accountant lập lại SC-PE-2026-02033, thêm dòng SC-PI-2026-02025 (16.500, ngoài đề nghị, phiếu nhận còn thiếu chứng từ), số tiền 198.000, Trình duyệt → ghi sổ ngay “Không có quy tắc duyệt áp dụng — tự duyệt”; PI-02025 thành Đã thanh toán; đề nghị “Đã chi” 198.000 lớn hơn 181.500 đã duyệt.

### Vấn đề mức trung bình

**V50-02** — Lưu phiếu chi bị lỗi rồi bấm “Trình duyệt” thì trình bản đã lưu trước đó (181.500) trong khi màn hình hiện 192.000, không cảnh báo còn thay đổi chưa lưu.

**V50-03** — Chi phí vật tư kỳ: tiêu đề 63.845.100 ₫ gồm VAT, các dòng nhóm 58.835.000 không VAT, cột % cộng lại 92,2%.

### Vấn đề nhỏ (Thấp)

**V50-04** — Lỗi phân bổ phiếu chi hiện số thô “60000 … > còn phải trả 49500.0”.

**V50-05** — Tệp ủy nhiệm chi CSV ghi “181500.0”.

**V50-06** — Quyết toán BHYT tổng chi phí rút gọn “1.3 tr ₫” trong khi ô bên cạnh ghi đủ.

**V50-07** — Tuổi nợ “0–30 ngày” (Báo cáo tài chính) và “1–30 ngày” (R-08); hộp thoại hủy phiếu chi dặn “Tạo bản sửa đổi” nhưng không có nút; hộp thoại hủy dùng “Không hủy” thay vì “Quay lại”.

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V49-01 | SC-PO-2026-01977 giao 3 lần, hóa đơn SC-PI-2026-02000 / 02004 / 02008 đều Khớp, không giữ thanh toán |
| V49-02 | “Vượt số đã nhận: … hóa đơn 20, phiếu nhập 15 (vượt 5)” |
| V49-03 | Phiếu QC chưa đánh giá tự xóa khi hủy phiếu nhập (phiếu cũ của V49 vẫn còn) |
| V49-04 | Thủ kho thấy và mở cảnh báo thiếu chứng từ của phiếu mình lập |
| V49-05 … 08 | Không lặp ₫, không Tạo bản sửa đổi cho phiếu đếm đã hủy, dòng “Không hủy được” nêu biên bản, nút Quay lại, thông báo cũ mất khi lưu lại |

### Đạt

Lịch thanh toán khóa hóa đơn thiếu chứng từ rồi mở khi bổ sung; đề nghị vượt số còn nợ bị chặn; duyệt 2 bậc (bậc 2 cần người khác); phiếu chi hết nợ, bút toán 152 + 1331 / 331 và 331 / 1121 khớp; hủy phiếu chi đảo đúng; tuổi nợ và R-08 khớp số dư 331; đối chiếu NCC chặn trùng kỳ; hủy ngược toàn chuỗi.

### Dữ liệu thử (TEST AUTO v50)

Đã hủy: SC-MR-2026-01976, SC-PO-2026-01977, SC-PR-2026-01979 / 01986 / 01993 / 02018, BBKN-2026-0011..0014 (SE-01983 / 01990 / 01997 / 02022), SC-PI-2026-02000 / 02004 / 02008 / 02025, SC-DNTT-2026-02012, SC-PE-2026-02013 / 02033. Lô thử về 0.

### Chưa kiểm

Kế toán trưởng thật duyệt; tạm ứng; thanh toán một phần; di động cho thanh toán; đối chiếu từng dòng Quyết toán BHYT.

## Kết quả vòng 51 (18/12/2026, 05:28–05:56): kiểm thử tự động — thanh toán một phần, tạm ứng

### Vấn đề mức cao

Không có.

### Vấn đề mức trung bình

**V51-01 — Ô chọn hóa đơn trên phiếu chi liệt kê cả hóa đơn đã hủy và của NCC khác; chọn vào thì báo “Cannot link cancelled document”.** SC-PE-2026-02083 (Medtronic): gõ “SC-PI-2026” ra 20 hóa đơn gồm SC-PI-2026-02000 / 02025 (đã hủy), SC-PI-2026-01944 (Boston, đã hủy).

**V51-02 — Phương thức “Séc” trên phiếu chi không lưu được**, báo `Phương thức cannot be "Cheque"…` (giao diện gửi Cheque, DocType nhận Check). SC-PE-2026-02115.

### Vấn đề nhỏ (Thấp)

**V51-03** — Chi phí vật tư kỳ: % cộng 99,9% (làm tròn), không có dòng tổng.

**V51-04** — Phiếu chi hiện “Cấp duyệt Manager”.

**V51-05** — “Số dư tài khoản 1121 hiện là -51.288.600, thấp hơn số tiền phiếu chi (25.000)” thiếu ₫; tiến độ thanh toán trên hóa đơn “37.9%”; đề nghị tạm ứng “còn 0,00”.

**V51-06** — Đề nghị tạm ứng với hợp đồng không có điều khoản tạm ứng báo “vượt mức cho phép của hợp đồng (0% giá trị; còn 0,00)” — nên nói rõ hợp đồng không quy định tạm ứng.

**V51-07** — Phiếu chi theo đề nghị vẫn có nút “Lấy hóa đơn chưa thanh toán của NCC”.

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V50-01 | Phân bổ vượt số đề nghị bị chặn (“chi 30.000 ₫ vượt số đề nghị … còn được chi 25.000 ₫”); số tiền khác tổng phân bổ bị chặn; phiếu chi không theo đề nghị cho hóa đơn thiếu chứng từ bị chặn. Câu “không có trong đề nghị” chưa tái hiện được trên giao diện (không còn hóa đơn chưa trả khác) |
| V50-02 | Lưu lỗi rồi Trình duyệt → chặn “Còn thay đổi chưa lưu” |
| V50-03 | Số lớn = tổng các dòng, có dòng VAT (% 99,9: V51-03) |
| V50-04 … 07 | Câu báo có ₫; CSV số nguyên; Quyết toán BHYT đủ số, khớp dòng; tuổi nợ “1–30 ngày” cả hai nơi; hộp thoại hủy “Quay lại”, chỉ dặn sửa đổi khi có nút |

### Đạt

Lịch thanh toán khóa / mở theo chứng từ nhận hàng; đề nghị một phần 25.000 / 66.000 → phiếu chi 1 → đề nghị 2 mặc định 41.000 (41.001 bị chặn) → phiếu chi 2 → còn nợ 0; sổ cái 331 khớp từng bút toán; công nợ, R-08, lịch thanh toán khớp khi hủy PE2; duyệt đề nghị thanh toán trên di động hai bậc, không tràn; hủy ngược đúng.

### Dữ liệu thử (TEST AUTO v51)

Đã hủy: SC-MR-2026-02068, SC-PO-2026-02069, SC-PR-2026-02071, BBKN-2026-0015 (SE-02075), SC-PI-2026-02078, SC-DNTT-2026-02082 / 02086, SC-PE-2026-02083 / 02087; SC-MR-2026-02100, SC-PO-2026-02101, SC-PR-2026-02103, BBKN-2026-0016 (SE-02107), SC-PI-2026-02110, SC-DNTT-2026-02114, SC-PE-2026-02115. Lô thử về 0.

### Chưa kiểm

Câu chặn hóa đơn ngoài đề nghị trên giao diện; tạm ứng và khấu trừ (không hợp đồng nào có tỷ lệ tạm ứng); bậc KTT bằng tài khoản thử.

## Kết quả vòng 52 (18/12/2026, 06:00–06:33): kiểm thử tự động — trả hàng NCC, hủy vật tư

### Vấn đề mức cao

**V52-01 — Ô chọn hóa đơn trên phiếu chi luôn trống (bản sửa V51-01 làm hỏng), không lập được phiếu chi trực tiếp.** SC-PE-2026-02152 và phiếu chi mới với NCC SC-SUP-00676: “Không có kết quả” kể cả gõ đúng SC-PI-2026-02147 (còn nợ 33.000).

**V52-02 — Phiếu chi Séc ghi Có TK 1111 Tiền mặt** (SC-PE-2026-02152: Nợ 331 / Có 1111 66.000), không kiểm số dư.

**V52-03 — Chi phí vật tư kỳ cộng giấy báo nợ trả hàng như hóa đơn mua** (Bơm tiêm 234 cái / 702.000 thay vì 226 / 678.000 khi SC-PI-2026-02157 còn ghi sổ).

**V52-04 — Đổi trạng thái một phần lô làm đổi cả lô; “Lập đề nghị hủy” chuyển ngay 17 cái còn dùng được sang Chờ hủy, không hỏi lại.** Lô VTTH-SYR-5ML-202811-011: SC-DTL-2026-02165 (3 cái → Biệt trữ), SC-DTL-2026-02169 (3 cái → Chờ hủy) → cả lô “Chờ hủy”; /disposal đề xuất 17 cái ở Kho Vật tư tiêu hao; bấm lập đề nghị → SC-SE-2026-02173 chuyển 17 cái, không đường trả về.

### Vấn đề mức trung bình

**V52-05** — Lịch thanh toán không trừ giấy báo nợ (còn đề nghị được 33.000 trong khi tuổi nợ / R-08 ròng 19.800).

**V52-06** — Giấy báo nợ hiện nhãn “Đã thanh toán”.

**V52-07** — Phiếu đổi trạng thái lô báo “Không được chuyển Khả dụng → Chờ hủy” mà không chỉ cách làm; ô Sang trạng thái liệt kê mọi trạng thái.

### Vấn đề nhỏ (Thấp)

**V52-08** — Trang xem phiếu chi ghi “Phương thức TT Check”. **V52-09** — “0.0% tổng” trên hóa đơn. **V52-10** — Phiếu trả NCC: cột “SL TRẢ” nhưng nhãn ô “SL nhận”. **V52-11** — Báo cáo Giá trị hủy theo kỳ có dòng trống cột Kỳ. **V52-12** — Người duyệt hiện email. **V52-13** — Đề nghị hủy: đầu trang “Đã tiêu hủy”, trường Trạng thái “Đã hủy”.

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V51-02 Séc | Lưu và ghi sổ được (sai tài khoản: V52-02) |
| V51-01 | Không đạt (V52-01) |
| V51-03…07 | Đạt: % 100,0 có dòng Tổng; “Trưởng phòng”; số dư có ₫; hợp đồng không có tạm ứng báo rõ; không có nút lấy hóa đơn trên phiếu chi theo đề nghị; lỗi liên kết tiếng Việt |

### Đạt

Mua → nhận 2 lần → kiểm nhập → 2 hóa đơn; bổ sung chứng từ mở lịch thanh toán; đề nghị → phiếu chi (Paid / Partly Paid); trả NCC 4/10 cái giảm tồn lô đúng, tự lập giấy báo nợ; giấy báo nợ Nợ 331 / Có 152 + 1331 13.200; tuổi nợ và R-08 khớp; hủy vật tư BBH-2026-0004 xuất 20, Nợ 642 / Có 152 60.000; chặn PDF hỏng; hủy ngược khôi phục đúng.

### Dữ liệu thử (TEST AUTO v52)

Đã hủy: BBH-2026-0004 (SE-02176), SC-PE-2026-02162 / 02152, SC-DNTT-2026-02161 / 02151, SC-PI-2026-02157 / 02147 / 02143, SC-PR-2026-02155 / 02136, BBKN-2026-0018. Còn lại (bị chặn): SC-DTL-2026-02165 / 02169 (SE-02166 / 02170), SC-SE-2026-02173, BBKN-2026-0017, SC-PR-2026-02129, SC-PO-2026-02127, SC-MR-2026-02126. Lô 202811-011: 20 cái / 60.000 ở Kho Vật tư tiêu hao - Chờ hủy; lô 202811-012: 0.

### Chưa kiểm

Câu chặn hóa đơn ngoài đề nghị (vướng V52-01); /stock-balance đối chiếu sổ (ghi nhận: tổng sổ kho 108.302.200 lệch số dư TK 152 58.615.500, có thể do dữ liệu mẫu); di động.

## Kết quả vòng 53 (18/12/2026, 06:42–07:11): kiểm thử tự động — kiểm lại V52

### Vấn đề mức cao

Không có.

### Vấn đề mức trung bình

**V53-01 — Giấy báo nợ hiện ba trạng thái mâu thuẫn.** SC-PI-2026-02231: đầu trang “Giảm công nợ”, thẻ tóm tắt “Đã thanh toán” với “CÒN PHẢI TRẢ -13.200 ₫”, danh sách Hóa đơn mua ghi “Chờ thanh toán”.

**V53-02 — Trạng thái cấp lô không khớp phần hàng ở từng kho.** Lô VTTH-SYR-5ML-202811-013: 3 cái sang Chờ hủy (SC-DTL-2026-02236 / 02240) → cả lô ghi “Chờ hủy” dù 17 cái ở kho dùng được (vẫn cấp phát được); hủy BBH-2026-0005 → 3 cái về kho Chờ hủy nhưng lô ghi “Khả dụng”.

### Vấn đề nhỏ (Thấp)

**V53-03** — Một số trường người duyệt vẫn hiện email (phiếu chi SC-PE-2026-02226 “Người duyệt”, giấy báo nợ “Đã duyệt”, yêu cầu chuyển kho “Duyệt chuyển kho”). **V53-04** — Hộp xác nhận “Lập đề nghị hủy” ghi “Chuyển … sang kho Chờ hủy” cả khi hàng đã ở kho Chờ hủy. **V53-05** — Ô chọn hóa đơn trên phiếu chi theo đề nghị vẫn gợi ý hóa đơn ngoài đề nghị (chặn khi Lưu); lựa chọn chỉ có số PI. **V53-06** — R-01 tick “Gộp kho tạm” không thấy thay đổi (có thể do kịch bản). **V53-07** — test.ward nhận được hàng vào Kho Khoa Cấp cứu nhưng R-04 trống, ô Kho liệt kê toàn viện.

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V52-01 | Ô chọn hóa đơn phiếu chi trực tiếp: đúng NCC, còn nợ, đã ghi sổ; hóa đơn ngoài đề nghị bị chặn với câu đúng |
| V52-02 | Séc: Nợ 331 / Có 1121, cảnh báo số dư có ₫, “Phương thức TT Séc” |
| V52-03 | Chi phí kỳ Bơm tiêm 230 / 690.000 → 226 / 678.000 sau giấy báo nợ |
| V52-04 | Tách 3 cái sang Chờ hủy, 17 cái vẫn chuyển / cấp phát được; Đề xuất hủy chỉ phần Chờ hủy; có hộp xác nhận; hủy xong lô về Khả dụng |
| V52-05 | Lịch thanh toán “đã trừ giấy báo nợ 13.200”, đề nghị tự điền 19.800, 19.801 bị chặn |
| V52-07 | Câu báo nêu trạng thái được phép và cách làm |
| V52-12 | Lịch sử duyệt hiện họ tên (trường khác: V53-03) |

### Đạt

Chuỗi mua 2 lần nhận có kiểm nhập; cấp phát từ lô vừa tách hai bước qua kho Đang chuyển; khoa nhận trên di động “Đã nhận đủ”; R-01 đủ bút toán; R-04 theo vị trí đúng; hủy ngược có chặn và hướng dẫn rõ.

### Dữ liệu thử (TEST AUTO v53)

Đã hủy: BBH-2026-0005 (SE-02248), SC-PE-2026-02226, SC-DNTT-2026-02225, SC-PI-2026-02231 / 02221 / 02217, SC-PR-2026-02229 / 02210, BBKN-2026-0020. Đã xóa: SC-DNTT-2026-02235. Để lại (chặn / không có nút): SC-NCK-2026-02252, SC-SE-2026-02253 / 02245, SC-TR-2026-02244, SC-DTL-2026-02236 / 02240, BBKN-2026-0019, SC-PR-2026-02203, SC-PO-2026-02201, SC-MR-2026-02200. Lô 202811-013: 15 cái Kho Vật tư tiêu hao, 2 cái Kho Khoa Cấp cứu, 3 cái Kho Vật tư tiêu hao - Chờ hủy.

### Chưa kiểm

Phiếu chi trực tiếp vượt công nợ ròng; số séc; tra cứu lô khi đang Chờ hủy; R-03; in PF-07 / PF-17; khoa nhận có hàng hỏng; Aging / R-08 sau giấy báo nợ; /stock-balance.

## Kết quả vòng 54 (18/12/2026, 07:15–07:41): kiểm thử tự động — đấu thầu → hợp đồng khung

### Vấn đề mức cao

Không có.

### Vấn đề mức trung bình

**V54-01 — Tạo yêu cầu vật tư từ hợp đồng khung điền sẵn kho nhận là kho tạm “Kho Khoa ICU - Đang chuyển”** (SC-FC-2026-02291 → SC-MR-2026-02298; vẫn duyệt và lên được SC-PO-2026-02299).

**V54-02 — Phần lô ở kho Chờ hủy vẫn trông như hàng dùng được; ghi chú “Một phần” không hiện.** Lô VTTH-SYR-5ML-202811-015: 3 cái sang Chờ hủy (SC-DTL-2026-02301 / 02305); R-04 dòng kho Chờ hủy ghi “Khả dụng”; di động không có nhãn Khoá; ghi chú không hiện ở trang lô / danh sách / Truy xuất lô.

**V54-03 — Trang Tình hình thực hiện hợp đồng còn liệt kê hợp đồng đã thanh lý** (SC-FC-2026-01816, “còn 364 ngày”), không có cột trạng thái.

**V54-04 — Kế toán không xóa được phiếu chi nháp do mình lập** (SC-PE-2026-02310 gắn đề nghị đã hủy; Administrator xóa).

**V54-05 — Báo cáo kho test.ward: không có thông báo phạm vi, ô Kho liệt kê toàn viện, R-04 trống** (phạm vi test.ward / test.storekeeper hiện là toàn bộ kho).

### Vấn đề nhỏ (Thấp)

**V54-06** — Phiếu chi SC-PE-2026-02226 vẫn hiện email ở “Người duyệt”; hợp đồng hiện email ở “Người tạo”. **V54-07** — Giám đốc thấy Xóa nháp / Lưu / Thêm gói thầu trên kế hoạch nháp, và “Nhập kết quả trúng thầu” / “Hủy thầu” trên gói chỉ có quyền đọc. **V54-08** — “Tạo hợp đồng” trên kết quả không mở hợp đồng vừa tạo. **V54-09** — Tệp đính kèm hiện tên tệp cũ trùng nội dung. **V54-10** — Giấy báo nợ còn số âm ở danh sách (Tổng, Còn lại) và “CÒN NỢ -13.200 ₫” trên phiếu trả NCC. **V54-11** — Hợp đồng mẫu có “Auto-approved by seed script” (dữ liệu mẫu).

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V53-01 | Giấy báo nợ “Giảm công nợ” ở đầu trang, thẻ, danh sách; lịch thanh toán trừ 13.200 |
| V53-02 | Một phần: trạng thái lưu đúng, ghi chú chưa hiện (V54-02) |
| V53-03 | Đạt với giấy báo nợ, chuyển kho, hợp đồng; phiếu chi chưa (V54-06) |
| V53-04 | Hộp xác nhận ghi “đã ở kho Chờ hủy” |
| V53-05 | Phiếu chi theo đề nghị chỉ gợi ý hóa đơn của đề nghị |
| V53-06 | R-01 gộp kho tạm bỏ dòng chuyển nội bộ, tồn cuối khớp |
| V53-07 | Chưa kiểm được (phạm vi đang là toàn bộ kho) |

### Đạt

Kế hoạch lựa chọn nhà thầu duyệt hai bậc; gói thầu phát hành → đánh giá → kết quả; tạo hợp đồng khung, duyệt, “Đang hiệu lực”; yêu cầu vật tư → đơn mua theo hợp đồng, còn lại 100 → 40; hủy đơn mua hoàn lại 100; quyền theo vai (mua sắm không đọc kế hoạch, tự duyệt bị chặn); tra cứu tồn di động “Khả dụng 13 / Tổng 16”; Truy xuất lô đủ nguồn gốc; trả NCC một phần.

### Dữ liệu thử (TEST AUTO v54)

Đã hủy / xóa: SC-PE-2026-02310, SC-DNTT-2026-02309, SC-PI-2026-02294 / 02286, SC-PR-2026-02292, SC-PO-2026-02299, SC-MR-2026-02298, SC-FC-2026-02291, SC-KQLCNT-2026-2287, SC-KHLCNT-2026-2276. Để lại (chặn theo thiết kế): SC-DTL-2026-02301 / 02305 (SE-02302 / 02306), BBKN-2026-0021, SC-PR-2026-02279, SC-QI-2026-02281, SC-PO-2026-02275, SC-MR-2026-02274, gói SC-GT-2026-2277. Lô 202811-015: 17 ở Kho Vật tư tiêu hao, 3 ở kho Chờ hủy.

### Chưa kiểm

Cảnh báo hợp đồng (scheduler tắt); lệnh gọi hàng; Giám đốc bấm thật Hủy thầu / Nhập kết quả; thông báo chưa gán phạm vi; hợp đồng đã hủy trên trang thực hiện hợp đồng.

## Kết quả vòng 55 (18/12/2026, 07:49–08:12): kiểm thử tự động — BHYT, cấp phát bệnh nhân, hóa chất

### Vấn đề mức cao

**V55-01 — Cấp phát cho bệnh nhân sửa được đơn giá tùy ý, máy chủ vẫn nhận; giá này dùng tính BHYT và ghi giá trị xuất kho.** test.pharmacy lập SC-PD-2026-02324 (TA55-BN-02, DTRC-GLU5, Kho Khoa Dược), đơn giá tự điền 10.000 sửa thành 99.999 → lưu được, thành tiền 199.998 (chỉ lưu nháp rồi xóa).

**V55-02 — Hóa đơn lập từ phiếu nhập cộng thêm VAT 10% lên đơn giá hợp đồng đã gồm VAT 5%.** SC-KQLCNT-2026-2320 (3.500 gồm VAT, 5%) → SC-FC-2026-02321 → SC-PO-2026-02325 → SC-PR-2026-02327 (20 cái) → SC-PI-2026-02334: 70.000 + VAT 10% 7.000 = 77.000; giấy báo nợ SC-PI-2026-02340 cũng 15.400. Mong đợi tổng 70.000.

### Vấn đề mức trung bình

**V55-03** — Phiếu chi SC-PE-2026-02226 vẫn hiện email ở “Người duyệt”. **V55-04** — Cấp phát nhập tay: ô “Tỷ lệ BHYT (%)” sửa được nhưng âm thầm về 0 khi không có thẻ, không có ô số thẻ (SC-PD-2026-02323). **V55-05** — Mức BHYT lấy min(tỷ lệ vật tư, mức hưởng) thay vì nhân hai tỷ lệ (suy luận, cần đối chiếu nghiệp vụ; SC-PD-2026-00774: 40.000 so với 38.000). **V55-06** — Vai An toàn hóa chất chỉ được xem: không lập được sự cố hóa chất, không cập nhật SDS / GHS. **V55-07** — Tồn trên di động lệch sổ kho (lô DTRC-GLU5-202806-001 hiện 93, sổ 94 và −1 không lô); khoa bị chặn báo cáo kho nhưng di động vẫn thấy tồn mọi kho. **V55-08** — Phiếu cấp phát mẫu còn họ tên và số thẻ BHYT (SC-PD-2026-00771 / 00774 / 00777…), trái với cam kết trên trang HIS (dữ liệu mẫu, có thể do chưa chạy patch f31).

### Vấn đề nhỏ (Thấp)

**V55-09** — Phiếu cấp phát đã ghi sổ vẫn hiện “Hướng dẫn lấy hàng (FEFO) ⚠ THIẾU 1”. **V55-10** — Yêu cầu vật tư từ hợp đồng mặc định Kho Dịch truyền cho bơm tiêm (kho đầu bảng chữ cái). **V55-11** — Trang “Không có quyền truy cập” ghi đường dẫn sai. **V55-12** — Hộp thoại hủy đề nghị thanh toán không báo trước sẽ xóa phiếu chi nháp; test.chemical thấy nút thao tác trên cảnh báo tồn không liên quan.

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V54-01 | Kho nhận mặc định là kho chính (xem V55-10) |
| V54-02 | R-04 ghi “Chờ hủy”; di động có nhãn Chờ hủy / Biệt trữ; trang lô hiện trạng thái và ghi chú |
| V54-03 | Không còn hợp đồng đã thanh lý |
| V54-04 | Kế toán xóa được phiếu chi nháp; hủy đề nghị tự xóa phiếu chi nháp |
| V54-05 | test.ward thấy thông báo không được xem sổ kho |
| V54-06 | Người tạo hợp đồng hiện họ tên; phiếu chi chưa (V55-03) |
| V54-07 / 08 / 10 | Giám đốc chỉ còn nút Danh sách; Tạo hợp đồng mở hợp đồng; giấy báo nợ không còn “còn nợ” âm, đề nghị tự trừ |

### Đạt

Quyết toán BHYT khớp từng nhóm × khoa (1.273.400 / 921.600 / 351.800); tổng 14 phiếu cấp phát khớp dòng; quyền cấp phát theo vai; báo cáo hóa chất R-11 / R-12, GHS, sự cố; di động dược / khoa không tràn, không tiếng Anh; chuỗi mua hàng đến phiếu chi.

### Dữ liệu thử (TEST AUTO v55)

Đã hủy: SC-DNTT-2026-02344, SC-PI-2026-02340 / 02334, SC-PR-2026-02338 / 02327, BBKN-2026-0022, SC-PO-2026-02325, SC-MR-2026-02322, SC-FC-2026-02321, SC-KQLCNT-2026-2320, SC-KHLCNT-2026-2318. Đã xóa: SC-PE-2026-02345 / 02346, SC-PD-2026-02323 / 02324. Để lại: gói SC-GT-2026-2319, phiếu QC SC-QI-2026-02329. Lô 202811-016 tồn 0 (trạng thái chưa cập nhật lại sau khi hủy).

### Chưa kiểm

Ghi sổ phiếu cấp phát và vượt trần BHYT; đồng bộ HIS / nhập CSV; xuất nhập hóa chất trong kỳ; Kiểm tra / Xuất Excel danh mục BHYT.

## Kết quả vòng 56 (18/12/2026, 08:19–08:45): kiểm thử tự động — VAT, kiểm kê nhiều kho

### Vấn đề mức cao

Không có.

### Vấn đề mức trung bình

**V56-01** — Hóa đơn lưu số lẻ: SC-PI-2026-02371 tiền trước thuế 66.666,666…, tổng 69.999,999999993; giấy báo nợ SC-PI-2026-02377 −13.999,999…; màn hình làm tròn nên hiện đúng. **V56-02** — Di động tra cứu DTRC-GLU5 còn dòng “Kho Khoa Dược · Lô — · Tồn 0” (sổ là −1 không lô). **V56-03** — Sự cố hóa chất SC-SCHC-2026-02394 lập xong sinh cảnh báo Nghiêm trọng SC-ALR-2026-00002395; không ai xóa được sự cố (bị cảnh báo liên kết chặn). **V56-04** — Phiếu cấp phát người bệnh hiện đơn giá 10.000 trước khi lưu, lưu xong mới thành 38.000 (giá vốn lô).

### Vấn đề nhỏ (Thấp)

**V56-05** — Ô nhập số đếm trên di động nằm ngoài màn hình (x=505 trên 390). **V56-06** — Phiếu đếm ghi “mặc định 5%” trong khi đợt mặc định 2%. **V56-07** — Phiếu đếm ghi email thủ kho. **V56-08** — Phiếu đếm ghi “Dòng phải đếm lại 1” khi đợt ghi “Chờ đếm lại 0”. **V56-09** — Trang Không có quyền ghi “/stock-balance”. **V56-10** — Đợt kiểm kê hiện nút Trình duyệt khi đang lập kế hoạch / đang đếm; đợt đã hủy còn khung phê duyệt. **V56-11** — Hộp thoại Hủy đợt không nói trước phiếu đếm sẽ bị hủy.

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V55-01 | Ô đơn giá chỉ đọc, lưu xong = giá vốn lô 38.000 (trước khi lưu: V56-04) |
| V55-02 | SC-PI-2026-02371 tổng 70.000, VAT 5% tách đúng, Khớp; giấy báo nợ −14.000; đề nghị tự trừ 56.000 |
| V55-03 | Người duyệt phiếu chi hiện họ tên |
| V55-04 | Tỷ lệ BHYT chỉ đọc có giải thích |
| V55-06 | test.chemical lập được sự cố (xóa: V56-03) |
| V55-07 | Dòng 0 thật đã ẩn (dòng âm: V56-02) |
| V55-10 / 11 / 12 | Kho nhận theo nơi giữ vật tư (Kho Trung chuyển); trang Không có quyền ghi tên trang (trừ /stock-balance); hộp thoại hủy đề nghị báo xóa phiếu chi nháp |

### Đạt

Kế hoạch → gói → kết quả → hợp đồng duyệt hai bậc; mua → nhập → kiểm nhập; trả NCC → giấy báo nợ → đề nghị → phiếu chi; đợt kiểm kê hai kho đếm mù (người đếm không thấy tồn sổ), đếm lại phải người khác, chốt, ký, trình, duyệt → điều chỉnh SC-SR-2026-02387 chỉ lô thử (16 → 15); hủy đợt; nhập số đếm trên di động lưu đúng.

### Dữ liệu thử (TEST AUTO v56)

Đã xóa: SC-PD-2026-02393, SC-PE-2026-02382 / 02383. Đã hủy: SC-DNTT-2026-02381, SC-PI-2026-02377 / 02371, đợt SC-DKK-2026-2391 / 2396 (phiếu đếm 02392 / 02397). Để lại: đợt SC-DKK-2026-2384 (Hoàn tất), SC-SR-2026-02387, SC-ICS-2026-02385 / 02386, chuỗi SC-PR-2026-02375 / BBKN-2026-0023 / SC-PR-2026-02364 / SC-PO-2026-02362 / SC-MR-2026-02361 / SC-FC-2026-02360 / SC-KQLCNT-2026-2359 / SC-KHLCNT-2026-2357 / SC-GT-2026-2358, sự cố SC-SCHC-2026-02394 và cảnh báo SC-ALR-2026-00002395. Lô 202811-017: 15 ở Kho Trung chuyển.

### Chưa kiểm

Mẫu in đợt kiểm kê; ký có hội đồng; kiểm kê khóa giao dịch / hàng hỏng / dòng ngoài sổ; thanh toán đủ để xem số lẻ; bấm thử Trình duyệt khi đang đếm.

## Kết quả vòng 57 (18/12/2026, 08:52–09:12): kiểm thử tự động — cấn trừ giấy báo nợ, kiểm kê nâng cao

### Vấn đề mức cao

**V57-01 — Hóa đơn đã trả đủ (sau giấy báo nợ) vẫn còn nợ 10.500 ₫, “Thanh toán một phần”.** SC-PI-2026-02416 (70.000) → trả NCC SC-PR-2026-02420 (3 cái) → giấy báo nợ SC-PI-2026-02422 (−10.500) → đề nghị SC-DNTT-2026-02427 (59.500) → phiếu chi SC-PE-2026-02428 → hóa đơn còn nợ 10.500, tuổi nợ 8–30 ngày 10.500; giấy báo nợ vẫn −10.500.

**V57-02 — Dòng ngoài sổ thêm bằng “+ Thêm dòng” trên phiếu đếm định giá 0 đ, không đánh dấu phát hiện khi đếm.** SC-ICS-2026-02407: DTRC-GLU5 lô 202806-003, SL 1 → ĐVT không tự điền, câu báo thiếu trường chung chung; lưu xong is\_counted 0, added\_in\_count 0, valuation\_rate 0; PF-24 in đơn giá 0 (giá vốn thật 38.000).

### Vấn đề mức trung bình

**V57-03** — Không có ô “SL hỏng / hết hạn” khi đếm (máy chủ đã hỗ trợ damaged\_qty), PF-08 không có cột hàng hỏng. **V57-04** — Ô SL đếm trên di động vẫn ngoài màn hình (x = 381 trên 390). **V57-05** — Hủy đợt sau chốt đếm: đợt “Đã hủy” nhưng phiếu đếm SC-ICS-2026-02407 vẫn “Counted” (hộp thoại hứa “Đã hủy”); trang đợt đổi “Dòng chênh lệch” 1 → 0. **V57-06** — /stock-balance: số theo lô lệch sổ (DTRC-GLU5 lô 001: 93 so với 94; VTTH-GAUZE-5 Kho Trung chuyển lô 001: 50 so với 100; DTRC-RL lô 202703-002: 192 so với 200) do trừ xuất không lô theo FEFO; có dòng 0 cái mang giá trị.

### Vấn đề nhỏ (Thấp)

**V57-07** — Hộp ký biên bản có lựa chọn nguyên nhân rỗng, chọn rồi xác nhận thì đứng im. **V57-08** — “Kho Kho Khoa ICU đang kiểm kê…”. **V57-09** — Ô Hội đồng kiểm kê giữ chữ không hợp lệ rồi âm thầm lưu trống. **V57-10** — Phiếu đếm thuộc đợt còn nút Ghi sổ khi đang đếm. **V57-11** — Banner “Môi trường thử” trên di động bị ép cột hẹp.

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V56-01 | Hóa đơn 66.667 / 3.333 / 70.000, giấy báo nợ 10.000 / 500 / 10.500 — số nguyên |
| V56-02 | Di động DTRC-GLU5 không còn dòng 0 |
| V56-03 | test.chemical xóa được SC-SCHC-2026-02394, cảnh báo xóa theo |
| V56-04 | Đơn giá 38.000 hiện trước khi lưu |
| V56-05 | Chưa đạt (V57-04) |
| V56-06…11 | Ngưỡng 2%, họ tên người đếm, Chờ đếm lại khớp, “Trang cần mở: Tồn kho”, Trình duyệt chỉ khi Chờ duyệt xử lý, đợt hủy không có khung phê duyệt, hộp thoại hủy đợt nêu hậu quả |

### Đạt

Khóa giao dịch chặn ghi sổ phiếu kho vào kho đang kiểm kê; chốt đếm chặn khi còn dòng chưa đếm; đếm lại phải người khác; hội đồng kiểm kê ký; mẫu in PF-08 / PF-24 mở được; mua theo hợp đồng và trả lại số lượng khi hủy; đề nghị tự trừ giấy báo nợ; hộp thoại hủy nêu hậu quả.

### Dữ liệu thử (TEST AUTO v57)

Đã hủy: SC-PE-2026-02428, SC-DNTT-2026-02427, SC-PI-2026-02422 / 02416, SC-PR-2026-02420, BBKN-2026-0024 (SE-02413), SC-PR-2026-02409, SC-PO-2026-02406, SC-MR-2026-02404, đợt SC-DKK-2026-2405. Đã xóa: SC-SE-2026-02426, SC-PD-2026-02443, SC-SCHC-2026-02394 / SC-ALR-2026-00002395. Để lại: SC-ICS-2026-02407 (Counted), cảnh báo SC-ALR-2026-00002408 / 2412. Lô 202811-018 = 0.

### Chưa kiểm

Duyệt đợt có dòng ngoài sổ / hàng hỏng tới ghi sổ; bấm Ghi sổ trên phiếu đếm thuộc đợt; tải PDF mẫu in; đếm mù trên di động.

## Kết quả vòng 58 (18/12/2026, 09:20–09:50): kiểm thử tự động — cấn trừ, hủy đợt kiểm kê, rà màn hình

### Vấn đề mức cao

**V58-01 — “Hủy đợt” kiểm kê sau “Chốt đếm” lỗi CancelledLinkError, đợt kẹt ở “Chờ ký biên bản”.** SC-DKK-2026-2480 (Kho Khoa ICU) → phiếu SC-ICS-2026-02481 → đếm, thêm dòng ngoài sổ, đếm lại → Chốt đếm → Hủy đợt: API 417 “Cannot link cancelled document: Row #1: Phiếu đếm: SC-ICS-2026-02481”, giao diện báo khó hiểu; hủy riêng phiếu đếm rồi hủy đợt vẫn lỗi. Đợt không dọn được nếu không ký / duyệt.

### Vấn đề mức trung bình

**V58-02** — Bảng chi tiết Công nợ NCC (Aging) hiện hóa đơn đã thanh toán còn nợ 10.500 và giấy báo nợ −10.500 (cơ sở dữ liệu là 0; tổng theo NCC đúng). **V58-03** — Danh sách Phiếu nhập / Phiếu kho không phân biệt chứng từ đã hủy (SC-PR-2026-02447 vẫn “Chờ KCS / Đủ chứng từ”); Excel không có cột trạng thái. **V58-04** — Di động /supplycore/m không có dải “Môi trường thử”. **V58-05** — Phiếu đếm thuộc đợt còn nút Hủy riêng khi đợt còn hiệu lực.

### Vấn đề nhỏ (Thấp)

**V58-06** — “+ Thêm dòng” trên phiếu đếm: ĐVT chỉ điền khi Lưu. **V58-07** — PF-01 in “SL chứng từ” là SL đặt cả đơn (60) thay vì lần giao. **V58-08** — Chữ tiếng Anh: CSV Hóa đơn mua (Purchase Receipt, Status, Trạng thái 3-way, Cancelled, Match, Not Applicable), Excel phiếu nhập (Pending, UOM), /printview (Print, Get PDF). **V58-09** — Hóa đơn đã hủy vẫn hiện Còn lại; giấy báo nợ trong CSV Tổng dương / Còn phải trả âm. **V58-10** — /stock-balance có dòng SL 0 giá trị −24.000 không nhãn.

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V57-01 | SC-PI-2026-02454 Paid / 0, giấy báo nợ SC-PI-2026-02460 về 0; chặn hủy giấy báo nợ nêu SC-PE-2026-02465; hủy phiếu chi hoàn 70.000 / −10.500 |
| V57-02 | Dòng ngoài sổ: ĐVT Chai, đơn giá 38.000, đã đếm, có cờ (ĐVT chậm: V58-06) |
| V57-03 / 04 | SL hỏng lưu được; ô đếm trên 390 px không tràn |
| V57-05 | Chưa đạt (V58-01) |
| V57-06 | Tồn kho theo lô khớp sổ; có dòng “Xuất không ghi lô (chờ gán lô)” |
| V57-09 / 10 | Báo ô chọn không khớp; phiếu đếm thuộc đợt không còn Ghi sổ |

### Đạt

Hợp đồng → đơn mua (trả số lượng khi hủy); hủy ngược toàn chuỗi; Dashboard 12 vai không tiếng Anh / NaN, công nợ KPI khớp R-08; danh sách sắp xếp / xuất xlsx, csv; PF-01 / PF-02 số khớp; dải môi trường thử trên máy tính.

### Dữ liệu thử (TEST AUTO v58)

Đã hủy: SC-MR-2026-02444, SC-PO-2026-02445, SC-PR-2026-02447 (SE-02451), BBKN-2026-0025, SC-PI-2026-02454, SC-PR-2026-02458, SC-PI-2026-02460, SC-DNTT-2026-02464, SC-PE-2026-02465. Để lại: đợt SC-DKK-2026-2480 (Chờ ký biên bản, V58-01), phiếu SC-ICS-2026-02481 (đã hủy). Lô 202811-019 = 0.

### Chưa kiểm

Ký / duyệt đợt (đổi tồn bệnh viện); hủy giấy báo nợ bằng vai kế toán; PF-03; lọc theo cột; tìm theo ghi chú.

## Kết quả vòng 59 (18/12/2026, 09:56–10:22): kiểm thử tự động — các phân hệ ít được kiểm

### Vấn đề mức cao

Không có.

### Vấn đề mức trung bình

**V59-01 — Ô nhiệt độ ở trang Nhiệt độ, độ ẩm bỏ dấu phẩy: “5,2” thành 52;** vượt ngưỡng thì mở sự cố và cảnh báo, sự cố nháp không xóa được vì cảnh báo liên kết (SC-SCMT-2026-02511 / SC-ALR-2026-00002512).

**V59-02 — Tệp xuất danh sách không phân biệt phiếu đã hủy, phiếu trả NCC, giấy báo nợ;** giấy báo nợ SC-PI-2026-02502 grand\_total dương 10500, phiếu trả SC-PR-2026-02500 dương — cộng cột ra tổng sai.

### Vấn đề nhỏ (Thấp)

**V59-03** — Giá trị tiếng Anh trong tệp xuất (Material Transfer, Pass / Pending, Approved / Paid / Cancelled, Match / Not Applicable; tiêu đề “UOM”). **V59-04** — Chi tiết phiếu chi hiện “sc credit offsets \[object Object\]”. **V59-05** — Lệnh thu hồi: “Vị trí ảnh hưởng (auto populate)”. **V59-06** — Phiếu đếm sau chốt đếm ghi “Đã ghi sổ” (nên “Đã chốt đếm”); “Thủ kho đếm —” dù có người đếm; phiếu hủy khi đang đếm vẫn “Đang đếm”. **V59-07** — Nút Ghi lần đo hiện cho Kiểm toán / QC (bị chặn với câu “không có quyền xem”); nút tạo phiếu đánh giá hàng loạt hiện cho Mua sắm. **V59-08** — Người lập không xóa được nháp của mình (QC với phiếu đánh giá NCC; Trưởng phòng với lệnh thu hồi). **V59-09** — Điểm đo để trống ngưỡng độ ẩm lưu 0 / 0. **V59-10** — Dòng chênh lệch giá trị ở Tồn kho hiện vị trí “KD-B-01-01 (50)”. **V59-11** — Lập được phiếu bù tủ trực trùng khi đã có phiếu nháp cùng tủ (SC-BUTU-2026-02516 / 01198). **V59-12** — Đợt đã hủy “Trạng thái duyệt” vẫn “Nháp”; diễn giải bị thay bằng “Hủy: …”.

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V58-01 | Hủy đợt SC-DKK-2026-2480 đạt, tổng kết giữ; đợt mới SC-DKK-2026-2491 chốt rồi hủy đi trọn, tồn không đổi |
| V58-02 | Aging chi tiết không còn dòng của chuỗi đã trả |
| V58-03 / 04 | Cột Chứng từ, phiếu hủy “Đã hủy”; dải thử trên /m |
| V58-05 | Một phần: không còn nút Hủy, lý do chỉ trong tooltip |
| V58-06 / 07 | ĐVT điền ngay; PF-01 SL chứng từ 20 |
| V58-08 | Một phần: tiêu đề tiếng Việt, giá trị còn tiếng Anh |
| V58-10 | Có nhãn chênh lệch giá trị (vị trí: V59-10) |

### Đạt

Mua → nhận → hóa đơn → trả → giấy báo nợ → đề nghị → phiếu chi đúng số, hủy ngược trả hợp đồng về cũ; lần đo trong / vượt ngưỡng; ABC-VEN SC-ABC-2026-02515 khớp tổng; thu hồi lô thử tìm đúng vị trí; phiếu bù tủ trực tự điền theo cơ số; đánh giá NCC sinh tiêu chí; máy chủ chặn quyền đúng; các màn hình không còn tiếng Anh.

### Dữ liệu thử (TEST AUTO v59)

Đã hủy: SC-PE-2026-02507, SC-DNTT-2026-02506, SC-PI-2026-02502 / 02496, SC-PR-2026-02500 / 02487, BBKN-2026-0026, SC-PO-2026-02483, SC-MR-2026-02482, đợt SC-DKK-2026-2480 / 2484 / 2491. Đã xóa: ENV-20261218-02510 / 02513, SC-DGNCC-2026-02514, SC-ABC-2026-02515, SC-BUTU-2026-02516, SC-RCL-2026-02517. Để lại: sự cố SC-SCMT-2026-02511 và cảnh báo SC-ALR-2026-00002512 (chặn xóa), điểm đo “TEST AUTO v59 — tủ lạnh thử” (đã tắt theo dõi). Lô 202811-020 = 0.

### Chưa kiểm

Phát hành / hủy / in lệnh thu hồi; ghi sổ sự cố nhiệt độ; ghi sổ phiếu bù tủ trực; chốt kỳ ABC; trình / duyệt đánh giá NCC.

## Kết quả vòng 60 (18/12/2026, 10:29–10:53): kiểm thử tự động — hồi quy tổng thể

### Vấn đề mức cao

Không có.

### Vấn đề mức trung bình

**V60-01 — Xuất Excel Phiếu nhập và Phiếu kho chưa có cột Chứng từ, phiếu trả NCC vẫn số dương** (bản sửa V59-02 mới có ở Hóa đơn mua; hai danh sách này xuất qua đường khác). SC-PR-2026-02487 / SC-SE-2026-02492 (đã hủy) lẫn với phiếu hiệu lực; SC-PR-2026-02500 (trả NCC) 3 / 10500 dương; còn “Pending”, “Material Transfer”.

### Vấn đề nhỏ (Thấp)

**V60-02** — CSV Hóa đơn mua còn trạng thái tiếng Anh (Cancelled, Match, Not Applicable). **V60-03** — /env-monitoring: Kiểm toán / QC không còn nút Ghi nhưng ô Nhiệt độ, Độ ẩm, Hành động vẫn gõ được. **V60-04** — Cảnh báo phiếu bù tủ trực trùng chỉ hiện lúc lưu (không hiện khi chọn tủ, mất khi tải lại). **V60-05** — Lô của phiếu nhập đã hủy vẫn “Chờ kiểm nhập” (VTTH-SYR-5ML-202811-021).

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V59-01 | Gõ “5,2” lưu 5.2 (ENV-20261218-02540); xóa SC-SCMT-2026-02511 gỡ luôn cảnh báo |
| V59-02 | Một phần: CSV Hóa đơn mua có cột Chứng từ, giấy báo nợ −10500; Excel Phiếu nhập / Phiếu kho chưa (V60-01) |
| V59-07 / 08 | Nút Ghi lần đo và tạo đánh giá hàng loạt ẩn đúng vai; QC xóa nháp đánh giá, Trưởng phòng xóa nháp thu hồi |
| V59-06 / 11 | Phiếu đếm “Đã chốt đếm”; cảnh báo phiếu bù trùng (lúc lưu) |

### Đạt

Yêu cầu vật tư → đơn mua theo hợp đồng (hợp đồng tăng / hoàn đúng); nhập + kiểm nhập; hóa đơn 70.000 Khớp, trả NCC, giấy báo nợ; đề nghị 59.500 → phiếu chi, hóa đơn Paid; công nợ / R-08 khớp ở từng bước hủy; cấp phát cho khoa hai bước, khoa nhận trên di động; kiểm kê chốt rồi hủy; hủy ngược toàn chuỗi, tồn lô khớp từng bước.

### Dữ liệu thử (TEST AUTO v60)

Đã hủy: SC-PE-2026-02567, SC-DNTT-2026-02566, SC-PI-2026-02562 / 02554, SC-PR-2026-02560 / 02547, BBKN-2026-0028 (SE-02551), SC-PO-2026-02545, SC-MR-2026-02544, đợt SC-DKK-2026-2558 / SC-ICS-2026-02559. Đã xóa: SC-DGNCC-2026-02541, SC-RCL-2026-02543, SC-BUTU-2026-02542, SC-SCMT-2026-02511 / SC-ALR-2026-00002512. Để lại (chặn theo thiết kế): SC-NCK-2026-02585, SC-TR-2026-02568, SC-SE-2026-02571 / 02586, phiếu chuyển trả SC-SE-2026-02594; điểm đo v59 / v60 đã tắt (không vai nào có quyền xóa điểm đo). Lô 202811-021 = 0.

### Chưa kiểm

PF-23 và biểu đồ nhiệt độ trên màn hình; Công nợ NCC theo từng hóa đơn lúc còn nợ; hủy bằng các vai khác; các màn di động khác.

## Kết quả vòng 61 (18/12/2026, 14:12–14:30): kiểm thử tự động — danh mục

### Vấn đề mức cao

Không có.

### Vấn đề mức trung bình

**V61-01** — Đề nghị mã SC-DNM-2026-02615 ở “Chờ chuẩn hóa”: test.ward (người lập), test.storekeeper, test.purchaser đều thấy nút “Chuẩn hóa xong, trình hội đồng” (máy chủ chỉ cho chuyên viên danh mục / Trưởng phòng / quản trị). **V61-02** — Thẩm định NCC SC-TDNCC-2026-02617: hồ sơ giấy tờ tự tính “Thiếu” nhưng checklist mục 1 chọn “Đạt” vẫn trình và duyệt được, NCC SC-SUP-02616 thành “Đã duyệt”; khi chờ duyệt NCC vẫn “Đề nghị”, không “Đang thẩm định”. **V61-03** — /bhyt-catalog 04/DM, 06/DM: “Không có vật tư BHYT nào gán mẫu này”, Xuất Excel tắt, trang không liệt kê vật tư có BHYT chưa gán mẫu.

### Vấn đề nhỏ (Thấp)

**V61-04** — Đề nghị mã đã quyết định vẫn có nút Hủy (máy chủ chặn). **V61-05** — Form đề nghị mã không có ô “Mã đề xuất”. **V61-06** — Excel xuất còn “Pending”, “Material Transfer”, Yêu cầu QC 0/1; Phiếu kho thiếu cột Tổng SL. **V61-07** — Sau hủy phiếu nhập: lô đã tắt nhưng trạng thái vẫn “Chờ kiểm nhập”, trang lô không báo đã tắt; PO vẫn liệt kê phiếu nhập đã hủy là “Chờ KCS”. **V61-08** — /item-requests cột TRÙNG “0.00”; test.ward / test.storekeeper vào được /bhyt-catalog (bấm Kiểm tra mới báo không có quyền).

### Đã thấy sửa

| Mã | Kết quả |
| --- | --- |
| V60-01 | Excel Phiếu nhập / Phiếu kho có cột Chứng từ; phiếu trả NCC −3 / −10.500 |
| V60-03 | Kiểm toán / QC không còn ô nhập lần đo |
| V60-04 | Lưu lại lần hai vẫn cảnh báo phiếu bù trùng |
| V60-05 | Lô VTTH-SYR-5ML-202811-022 tắt, có ghi chú (lô cũ của v60 chưa áp ngược) |

### Đạt

Đề nghị mã từ lập → chuẩn hóa → hội đồng quyết định → tạo mã VT-2026-00001, ToDo cho người lập; trang hội đồng; thẩm định NCC chặn trình khi chưa đủ, duyệt hai bậc, hủy thì NCC về “Đang thẩm định”; quyền danh mục BHYT chặn đúng ở máy chủ; hợp đồng thử SC-FC-2026-02360 trả số lượng đúng; chặn xóa NCC còn liên kết có câu tiếng Việt.

### Dữ liệu thử (TEST AUTO v61)

Đã xóa: SC-BUTU-2026-02606. Đã hủy: SC-PR-2026-02610, SC-PO-2026-02608, SC-MR-2026-02607, SC-TDNCC-2026-02617. Để lại: SC-DNM-2026-02615 (Đã duyệt), vật tư VT-2026-00001 và NCC SC-SUP-02616 (đã vô hiệu hóa). Lô 202811-022 tắt, tồn 0.

### Chưa kiểm

Nhập danh mục bằng Excel (không có ở mức danh mục); xuất 04/06 BHYT; đề nghị mã loại Sửa thông tin / Ngừng sử dụng, khẩn cấp, Bổ sung / Không đồng ý; thẩm định NCC Từ chối / Rút lại.

## Mục BA đã đạt và phần nên giữ

Bảy mục BA sau đã chạy đúng trên app; khi sửa các lỗi ở trên cần chạy lại để chắc không bị phá.

| Mục BA | Cách thử | Kết quả |
| --- | --- | --- |
| F01-AC03 | Cấu hình → Mua sắm, nhập 35 vào Trần mua thêm, bấm Lưu | Bị từ chối: “Trần mua thêm phải từ 0 đến 30% (Luật Đấu thầu 2023, Điều 39 khoản 8)” |
| F17-AC04 | Hủy đơn mua SC-PO-2026-01361 đã duyệt, mở lại hợp đồng SC-FC-2026-00804 | Đã đặt giảm tương ứng, còn lại về 40,4% |
| F17 luồng chính bước 6 | Duyệt đơn mua 100 và 50 đơn vị | Hợp đồng ghi Đã đặt 200/200 và 150/150 |
| F20-AC01 | Tạo phiếu nhập cho Cồn 70 độ và Povidine | Có dòng “Phiếu an toàn hóa chất (MSDS/SDS)” đánh dấu Bắt buộc; sau khi nhập lô có thêm dòng COA theo từng lô |
| F23-AC01 | Gửi phiếu nhập, mở Tồn kho | Lô mới có trạng thái Chờ kiểm nhập, không tính vào Tồn khả dụng |
| F37-E1 | Nhập 100 chai Cồn 70 độ vào Kho Khoa Dược | Sinh cảnh báo “47 + 100 vượt tồn trữ tối đa 60” |
| F03 trang Chờ tôi duyệt | Mở `/supplycore/approvals` | Có danh sách, bậc hiện tại, hạn SLA, lọc quá hạn, nút Ủy quyền duyệt |

Phần giao diện đang làm tốt, nên giữ nguyên khi chỉnh sửa:

- Ô tìm kiếm chung tìm không dấu: gõ “bom tiem” ra đúng “Bơm tiêm 5ml + kim”; gõ số chứng từ ra đúng chứng từ.
- Dải “Luồng nghiệp vụ” 4 bước ở đầu mỗi phân hệ giúp người mới hiểu thứ tự công việc.
- Khối “Chứng từ nhận hàng” trên phiếu nhập: danh sách rõ, có hạn bổ sung, ô số chứng từ và nút tải tệp ngay trên dòng.
- Màn hình Chờ kiểm nhập: có số ngày chờ, tự khóa các phiếu khác nhà cung cấp khi đã chọn một phiếu.
- Trang Cấu hình hệ thống: chia tab theo nhóm, mỗi công tắc có một câu giải thích và căn cứ luật, nút Lưu đếm số thay đổi.
- Khối Phê duyệt trên chứng từ: thấy ngay bậc đang chờ, SLA và lịch sử duyệt.

## Chưa kiểm được và vòng thử tiếp

Vòng này chỉ phủ luồng mua hàng → nhận hàng → kiểm nhập bằng một tài khoản quản trị, nên các phần sau chưa có kết luận.

| Phần chưa kiểm | Mục BA | Cần gì để kiểm |
| --- | --- | --- |
| Phân quyền theo kho, khoa, nhóm hàng | F02-AC01, F02-AC03 | Tài khoản thủ kho chỉ có một kho; tài khoản điều dưỡng một khoa |
| Duyệt nhiều bậc theo ngưỡng tiền, sửa sau duyệt, quá hạn SLA | F03-AC01 đến AC03 | Tài khoản MH, QL, GĐ riêng; một đơn trên 50 triệu |
| Mua thêm theo tùy chọn, đơn khẩn cấp | F17-AC02, AC05 | Hợp đồng có option\_pct > 0; tài khoản GĐ |
| Biên bản kiểm nhập đạt một phần, chuyển kho chính | F21-AC01 đến AC04, F23-AC02 | Hội đồng kiểm nhập do tài khoản GĐ duyệt (xem B-03) |
| Nhận hàng sau khi đơn được duyệt | F20, F22 | Tài khoản QL để duyệt đơn do MH lập |
| Tủ trực, kiểm kê, hủy | F24, F26, F29 | Chưa đi luồng |
| Hóa đơn, đề nghị thanh toán, đối chiếu công nợ | F33, F34, F35 | Chưa đi luồng |
| Đấu thầu, kết quả trúng thầu, phụ lục | F14, F15, F16 | Chưa đi luồng |
| 23 mẫu in còn lại | F04 | Mới xem PF-05 |
| Quá hạn xác nhận nhận chuyển kho | F28-AC03 | Chờ 24 giờ hoặc chỉnh ngưỡng |

Đề xuất thứ tự cho vòng tiếp:

1. Sửa B-01, U-01, U-02 rồi thử lại đúng các bước trong tài liệu này.
2. Tạo sẵn 4 tài khoản thử (mua hàng, thủ kho một kho, điều dưỡng một khoa, quản lý) và một hội đồng kiểm nhập, rồi đi lại luồng với từng vai trò.
3. Cho 2–3 nhân viên thật làm 5 tác vụ chính và ghi lại chỗ họ dừng; kết quả từ người thật có thể khác kết quả trong tài liệu này.
