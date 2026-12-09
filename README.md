# Tròn Bakery · phiên bản 1.1.0

Phần mềm quản lý tiệm bánh theo đơn đặt trước. F01 quản lý khách/bánh, F02 tiếp nhận và xác nhận đơn, F03 sửa/hủy/lịch sử, F04 lịch làm/giao, F05 tra cứu và báo cáo. Sử dụng Python 3.12.x, Flask 3.1.x, Jinja2, Bootstrap 5 và SQLite. Các tài nguyên giao diện được lưu cục bộ.

## Chạy trên máy cá nhân

### Windows (PowerShell)

1. Cài Python 3.12 và mở thư mục dự án trong VS Code.
2. Mở Terminal tại thư mục dự án, chạy:

    py -3.12 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -r requirements.txt
    flask --app app init-db
    python app.py

3. Mở http://127.0.0.1:5000. Nếu PowerShell chặn kích hoạt môi trường, có thể chạy trực tiếp `.venv\Scripts\python.exe app.py` sau khi cài thư viện bằng `.venv\Scripts\python.exe -m pip install -r requirements.txt`.

### macOS

1. Giải nén HTTT_TiemBanh.zip.
2. Trong VS Code chọn File → Open Folder → HTTT_TiemBanh.
3. Chọn Terminal → New Terminal. Kiểm tra python3 --version là Python 3.12.x.
4. Chạy lần lượt các lệnh.

    python3 -m venv .venv
    source .venv/bin/activate
    python3 -m pip install -r requirements.txt
    flask --app app init-db
    python3 app.py

Mở Chrome tại http://127.0.0.1:5000. Mỗi lần chạy sau, mở terminal tại folder, kích hoạt .venv rồi chạy python3 app.py. Dừng bằng Ctrl+C.

Database không được đưa lên GitHub. Chạy `flask --app app init-db` một lần sau khi cài thư viện để tạo database demo. Lệnh giữ nguyên database nếu đã có; không chạy lại bằng dữ liệu đang sử dụng nếu chưa sao lưu.

## Tài khoản demo

| Tên đăng nhập | Mật khẩu | Vai trò |
|---|---|---|
| chutiem | 123456 | Chủ tiệm |
| nhanvien1 | 123456 | Tiếp nhận đơn |
| thobanh1 | 123456 | Làm bánh |
| giaohang1 | 123456 | Giao bánh |

Các mật khẩu demo đã băm trong DB. Chủ tiệm có Danh mục bánh, Báo cáo và Tài khoản. Nhân viên tiếp nhận có Khách hàng, Bánh, Tiếp nhận, Sửa/hủy và Báo cáo. Thợ bánh và người giao chỉ cập nhật tiến độ tương ứng. Tất cả có Đổi mật khẩu và Đăng xuất.

## Thao tác chính

- F01 tìm khách theo tên/điện thoại, thêm/sửa khách, quản lý bánh và ngừng bán. Điện thoại chuẩn hóa, không trùng. Bánh ngừng bán vẫn hiện trong đơn cũ.
- F02 tìm và chọn khách, chọn bánh đang bán, nhập số lượng, ngày giờ giao UTC+7, ghi chú. Thêm dòng khi cần. Lưu tạo Chờ xác nhận. Mở chi tiết và bấm Xác nhận đơn sau khi đã đối chiếu với khách.
- F03 mở danh sách và chọn một đơn còn Chờ xác nhận/Đã xác nhận. Lưu thay đổi bánh, số lượng hoặc giờ giao sẽ yêu cầu xác nhận lại. Hủy cần xác nhận và giữ lịch sử.
- F04 chọn ngày hoặc chế độ lịch. Thợ bánh chuyển Đã xác nhận → Đang làm → Hoàn thành. Nhân viên giao chỉ chuyển Hoàn thành → Đã giao. Nếu giao thất bại, giữ nguyên đơn.
- F05 nhập mã, khoảng ngày giờ giao và trạng thái. Bảng và năm chỉ số cùng dùng bộ lọc. Bấm mã để xem chi tiết chỉ đọc. Sắp giao có thể trùng với Hoàn thành.
- Quên tên đăng nhập/mật khẩu, liên hệ chủ tiệm đối chiếu danh sách Tài khoản. Chủ tiệm nhập mật khẩu tạm khi đặt lại, bàn giao trực tiếp. Nhân viên phải đổi mật khẩu mới khác mật khẩu tạm trước khi sử dụng.

## Kiểm thử và demo

    python3 -m pytest tests/ -v

Tests tạo DB riêng trong thư mục tạm. Bộ 48 kịch bản và kết quả nằm trong docs/testing/KichBan_KiemThu_BTLMIS.xlsx. Lần chạy trước đạt 75 bài pytest, 3 bài bỏ qua; bốn kịch bản cần kiểm tra bằng trình duyệt được ghi trong docs/testing/Test_Report.md.

Kịch bản thuyết trình 10–12 phút ở docs/Demo_Guide.md. Script python3 scripts/demo_flow.py chạy luồng thật qua localhost khi app.py đang mở. Script ghi thêm hai đơn demo có chủ đích, giữ cùng mã đơn xuyên suốt và tạo log demo_http.json. Chỉ dùng trên DB demo.

Để chạy lại bước ghi Excel bằng công cụ riêng cần môi trường đã cài openpyxl. scripts/recalculate_testing_workbook.py chỉ tính tập công thức của workbook kiểm thử. Cài thêm requirements-dev.txt nếu cần công cụ này, không cần cho việc sử dụng phần mềm.

## Sao lưu và khôi phục

    flask --app app backup-db backup_20261208.db

Lệnh dùng SQLite backup API, kiểm integrity_check và khóa ngoại. Tệp đích phải chưa tồn tại. Bản sao có thể tạo khi Flask đang chạy. Nên sao lưu sau mỗi buổi nhập liệu và giữ thêm bản sao ở thiết bị khác.

Để khôi phục, dừng Flask bằng Ctrl+C ở terminal đang chạy, mở terminal thứ hai trong folder và chạy

    flask --app app restore-db backup_20261208.db

Xác nhận khi được hỏi. Lệnh kiểm bản sao trước khi thay DB, giữ file trước khôi phục với đuôi .before-restore-... ở data. File maintenance.log ghi thao tác bảo trì, không ghi mật khẩu. Khởi động lại app.py và kiểm tra danh sách đơn.

Nếu chủ tiệm quên mật khẩu, người có quyền quản trị máy dừng Flask, chạy

    flask --app app recover-owner chutiem

Lệnh yêu cầu xác nhận, tạo mật khẩu tạm ngẫu nhiên, in một lần ở terminal và buộc đổi khi đăng nhập. Chỉ người có quyền truy cập máy và file DB được thực hiện.

## Xử lý lỗi thường gặp

- Thiếu Flask/pytest, kiểm tra đã kích hoạt .venv và cài requirements.txt.
- Sai phiên bản Python, dùng lệnh python3.12 -m venv .venv ở bước tạo môi trường.
- Cổng 5000 đang dùng, dừng bản app.py cũ trước khi mở bản mới. Không chạy nhiều máy chủ dùng cùng folder demo.
- Mất/hỏng DB, dừng Flask và khôi phục bản sao. Trang lỗi dữ liệu hướng dẫn kiểm tra tệp. init-db chỉ dùng để khởi tạo demo mới.
- DB đang bị khóa, chờ thao tác ghi khác kết thúc hoặc đóng chương trình đang giữ giao dịch. Thử lại sau, không bấm lưu liên tục.
- Đăng nhập sai/khóa, kiểm tra tên và liên hệ chủ tiệm. Đổi/đặt lại mật khẩu làm phiên cũ mất hiệu lực. Phiên hết hạn sau 30 phút không hoạt động.
- Chuyển máy, sao lưu DB, chép toàn bộ folder sản phẩm và DB sang máy mới, tạo .venv và cài lại dependency. Không mang .venv hoặc data/.secret từ máy cũ. Máy đích tạo khóa phiên riêng và yêu cầu đăng nhập lại.
- Mất Internet sau khi cài xong vẫn truy cập được localhost. Máy chạy Flask phải đang bật.

## Hồ sơ bàn giao

docs/UI_Evaluation.md đánh giá heuristic. docs/Q_and_A.md có 50 câu phản biện. docs/Report_Updates.md ghi thay đổi cần ghép vào báo cáo. docs/screenshots/README.md liệt kê ảnh còn thiếu do công cụ trình duyệt/Excel không khả dụng. Không dùng mockup để thay ảnh minh chứng thật.

## Đưa web lên Render

Ứng dụng dùng Flask và SQLite nên không thể chạy trên GitHub Pages. Có thể tạo repo GitHub rồi chọn **New + → Blueprint** trong Render và kết nối repo này. Tệp `render.yaml` cấu hình máy chủ Gunicorn, database SQLite ở ổ đĩa bền vững và kiểm tra sức khỏe tại `/login`. Ổ đĩa bền vững yêu cầu gói dịch vụ Render trả phí; gói miễn phí có hệ thống tệp tạm thời, có thể làm mất database khi khởi động lại.

Khi Render hỏi các biến bí mật, nhập `OWNER_USERNAME` và `OWNER_INITIAL_PASSWORD` (ít nhất 12 ký tự). Không dùng mật khẩu demo. `SECRET_KEY` được Render tạo tự động. Lần khởi tạo đầu tạo database trống và một tài khoản chủ tiệm; lần đăng nhập đầu tiên bắt buộc đổi mật khẩu. Không đưa database thật, số điện thoại khách, mật khẩu hay khóa bí mật lên GitHub. Hãy dùng dữ liệu giả khi trình diễn trên web công khai.

GitHub Actions tự chạy bộ pytest sau mỗi lần push hoặc tạo pull request. Bốn ca cần trình duyệt vẫn phải kiểm tra thủ công theo `docs/testing/Test_Report.md`.

warning: in the working copy of 'README.md', LF will be replaced by CRLF the next time Git touches it
