# Chạy và bàn giao OLAP T07

Job OLAP lấy dữ liệu từ DDS đã đối soát, dựng một schema reporting riêng, kiểm định rồi công bố bản tổng hợp. Có hai phạm vi. `full24` dùng cho bản nhóm sau khi xác nhận đủ 24 file trên máy đã chạy ETL. `demo4` chọn đúng bốn file 05–06/2024 và 05–06/2025, kể cả khi chạy trên DDS đầy đủ.

## 1. Chuẩn bị

- Mở PowerShell tại root repo. Dùng Python của controller có `psycopg2` và dbt 1.8 theo cấu hình dự án. Chọn đường dẫn `--dbt` nếu máy có nhiều môi trường. [Chuẩn bị môi trường](../START_FROM_CLEAN_DOCKER.md)
- Cấu hình `POSTGRES_HOST`, `POSTGRES_HOST_PORT`, `POSTGRES_DB`, `POSTGRES_USER` và mật khẩu cục bộ trong môi trường hoặc `.env`. Host mặc định của script là `127.0.0.1`. Runner tạo profile dbt cùng endpoint và database, sử dụng biến môi trường cho mật khẩu.
- Chạy trong khoảng ETL không ghi. Runner thử lấy các khóa của DDS và giữ snapshot nguồn trong suốt lúc dbt build/test. Chạy khi phía DDS đã xử lý xong batch và không có replacement dở. Nếu đang tranh khóa, job báo lỗi để xử lý lịch chạy.
- Trên máy nhóm trưởng, mở đúng DDS đã có full audit. Dùng tên DB thực tế đã kiểm trong `--expect-database`. Với các lệnh dưới đây, thay `nyc_taxi` nếu database của nhóm dùng tên khác.

## 2. Đối soát và công bố

~~~powershell
$controller = '.\.venv\Scripts\python.exe'
$reportingDbt = '.\.venv-dbt\Scripts\dbt.exe'
$job = '.\deployment\scripts\run_olap_reporting.py'
$database = 'nyc_taxi'
$scope = 'full24'

& $controller $job --scope $scope --expect-database $database --check-only
if ($LASTEXITCODE -ne 0) { throw 'Kiểm tra DDS chưa đạt' }

& $controller $job --scope $scope --expect-database $database --dbt $reportingDbt
if ($LASTEXITCODE -ne 0) { throw 'OLAP chưa được công bố. Xem log và run_results.json' }
~~~

Mỗi lượt job kiểm danh sách tên file, tháng, SHA-256, schema và độ dài từ catalog, chọn version từ batch DDS thành công và kiểm history reconciliation. Fact được kiểm lại số dòng, fare, tip, total và revenue theo version. Bảng nghiệp vụ dùng tháng lịch pickup/dropoff. Hai bảng coverage giữ chênh lệch giữa phạm vi file và phạm vi sự kiện để kiểm số liệu.

Job gọi selector `olap_reporting_build` rồi `olap_reporting_tests`. Hai test `olap_reporting_scope` và `olap_reporting_parity` phải PASS, và các bảng cần có mặt đầy đủ. `olap.reporting_publication` cập nhật một lần theo scope sau các bước đó. Bản trước vẫn dùng được nếu lượt mới dừng giữa chừng. Log, dbt artifacts và manifest bản công bố nằm dưới `data/work/olap_reporting/<run-id>`. Mỗi generation có schema riêng; khi rà dung lượng, phân biệt schema đang được tham chiếu với schema ứng viên hoặc bản cũ.

### 2.1. Máy ít dung lượng: chạy và tiếp tục từng tháng

Với `full24`, thay lệnh build thông thường bằng `--checkpoint` và dùng lại **đúng một tên** khi chạy tiếp:

~~~powershell
$checkpoint = 'full24-local'
$env:DBT_WORK_MEM_MB = '64'
# Tùy chọn: hạn chế file tạm cho từng tiến trình PostgreSQL của job, không giới hạn WAL.
# Yêu cầu role có quyền SET temp_file_limit. Chỉ đặt trong cửa sổ dành cho OLAP.
# $env:PGOPTIONS = '-c temp_file_limit=3GB -c max_parallel_workers_per_gather=0'

& $controller $job --scope full24 --expect-database $database --checkpoint-status $checkpoint
& $controller $job --scope full24 --expect-database $database --checkpoint $checkpoint --dbt $reportingDbt
if ($LASTEXITCODE -ne 0) { throw 'Tháng chưa được ghi checkpoint. Giữ nguyên tên để thử lại.' }
~~~

Mỗi lần gọi `--checkpoint` hoàn tất tối đa **một tháng** rồi thoát. JSON cuối lượt gồm `completed`, `total`, `last_completed`, `next_month`, `snapshot_schema` và `published`. `--checkpoint-status` chỉ đọc tiến độ. Lượt đầu chưa có dòng checkpoint sẽ hiện `completed=0`. Gọi lại tên đã hoàn tất chỉ trả về trạng thái. Tên khác tạo một ứng viên riêng và dùng thêm dung lượng.

Runner chốt danh sách 24 phiên bản DDS và chữ ký định nghĩa OLAP. Nếu đổi phiên bản dữ liệu hoặc code SQL/Python liên quan trong lúc tạm dừng, runner từ chối tiếp tục trên cùng ứng viên. Trong từng lượt, job đối soát file của tháng đó với Fact, dùng dbt để biên dịch các model và hai test hiện có, rồi nạp và kiểm thử trực tiếp trong một giao dịch PostgreSQL. Các KPI chia theo **tháng sự kiện** trên tập 24 phiên bản đã chốt, riêng hai bảng audit chia theo **file nguồn**. Các dimension được tạo một lần và kiểm tra ở mỗi tháng. Tháng cuối đối soát lại toàn bộ Fact theo file trước khi chạy test cuối và công bố.

Tiến độ ở `olap.reporting_checkpoint` được commit cùng các bảng OLAP của tháng. Khi mất điện hoặc lỗi trước commit, chạy lại cùng tên sẽ xử lý tháng đó; nếu commit đã xong dù PowerShell chưa kịp in kết quả, `--checkpoint-status` sẽ hiện tháng kế tiếp. Job chỉ ghi trong schema ứng viên và schema `olap`; không nạp lại DDS. Sau tháng 24, schema ứng viên trở thành bản công bố `full24`. Nếu truyền `--reader-role` cho tài khoản Power BI riêng, cần có cờ này ở lần công bố.

Chỉ dừng Docker hoặc compact sau khi lệnh đã kết thúc. Giữ nguyên volume PostgreSQL, schema `olap_run_...` của checkpoint và `olap.reporting_checkpoint`. Có thể chuyển log và dbt artifacts ra ổ khác để giữ bằng chứng. Lần chạy tiếp lấy tiến độ từ database. Compact tùy theo dung lượng thật còn trên Windows; job theo tháng giảm phần tạm phải xử lý cùng lúc, nhưng OLAP đã hoàn thành vẫn tích lũy và WAL vẫn cần chỗ.

## 3. Xuất gói dữ liệu OLAP

~~~powershell
$destination = Join-Path (Get-Location) 'output\olap_full24'
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $destination) | Out-Null
& $controller $job --scope $scope --expect-database $database --export-to $destination
if ($LASTEXITCODE -ne 0) { throw 'Chưa xuất được bản công bố' }
~~~

Thư mục đích cần mới và thư mục cha đã tồn tại. Lệnh lấy đúng một schema đã công bố, ghi CSV UTF-8 và `manifest.json` đính kèm version từng file, dung lượng và SHA-256 của từng CSV. Gửi cả thư mục, giữ nguyên tên bảng và file manifest. Dùng manifest để xác nhận nguồn, kiểm checksum và dùng đúng các bảng thuộc cùng lượt công bố. Bản demo cá nhân thực hiện cùng cách với `$scope = 'demo4'` và thư mục khác.

Trường hợp dùng PostgreSQL trực tiếp, có thể truyền `--reader-role` là role đọc hiện có khi build. Khi truy vấn nhiều bảng, giữ cố định tên schema từ manifest trong cả lượt đọc.

## 4. SQL minh chứng và bàn giao

Chọn schema đã công bố và dùng `psql -X -v snapshot=... -v sample_month=202406 -v top_n=10 -f olap/queries/analysis.sql` trên cùng database. File có truy vấn cho 13 yêu cầu, phép `ROLLUP`, `CUBE`, `GROUPING SETS`, phân rã doanh thu và so kỳ theo lịch. Tham số `stable_share` mặc định 0,02 dùng để kiểm điều kiện “số chuyến gần ổn định”. Nhóm có thể chốt mức khác trước khi đọc kết quả. Báo cáo dùng các số quan sát được, kèm kỳ và bộ lọc.

Khi giao bản cuối, đính kèm manifest, kết quả kiểm thử phạm vi và đối chiếu với DDS, cùng SQL theo bộ lọc kỳ phân tích. Dùng [bộ truy vấn OLAP](../../olap/queries/analysis.sql) để đối chiếu 13 yêu cầu phân tích.

## 5. Kiểm thử trên dữ liệu giả lập

Trên PostgreSQL 18.6 cô lập và dbt 1.8.7, job đã dựng **16 bảng**, chạy đạt **2 kiểm thử dbt**, xuất **16 CSV** và kiểm lại SHA-256 cùng kích thước từng tệp. Bộ kiểm thử độc lập đối chiếu 21 kết quả với dữ liệu giả lập, gồm trường hợp một lượt nạp thất bại ghi Fact có cùng tổng tiền và trường hợp lỗi trước khi công bố snapshot. Bản xuất thử mang nhãn `synthetic_fixture`. Bộ fixture, kết quả kỳ vọng và hướng dẫn tái hiện được lưu trong patch kèm gói bàn giao `OLAP_demo4_du_lieu_that_20261206.zip`.

## 6. Nghiệm thu `demo4` trên dữ liệu thật

Lượt chạy ngày 06/12/2026 dùng PostgreSQL 16.9 và dbt 1.8.7. Bốn file nguồn khớp SHA-256, kích thước và fingerprint schema trong catalog. Mỗi batch chạy đủ 15 kiểm thử, đối soát và dọn Staging trước khi nạp file kế tiếp.

| File tháng | Dòng nguồn | Dòng Fact | Dòng cách ly nghiệp vụ |
| --- | ---: | ---: | ---: |
| 05/2024 | 3.723.833 | 3.661.046 | 62.787 |
| 06/2024 | 3.539.193 | 3.474.751 | 64.442 |
| 05/2025 | 4.591.845 | 4.199.902 | 391.943 |
| 06/2025 | 4.322.960 | 3.976.012 | 346.948 |
| **Tổng** | **16.177.831** | **15.311.711** | **866.120** |

Audit toàn DDS đạt với watermark 4, cả bốn batch và các bước cleanup đều thành công. Số dòng cách ly kỹ thuật và cách ly trùng đều bằng 0. Audit cũng xác nhận 263 vùng hình học hợp lệ. Job OLAP dựng đủ 16 bảng và công bố một snapshot `demo4` sau khi `olap_reporting_scope` và `olap_reporting_parity` đều đạt. Số dòng trong bảng trên tính theo file nguồn. Dùng hai bảng coverage và audit để đối chiếu các chuyến theo tháng lịch đón hoặc trả khách.

Bản xuất gồm 16 CSV có kích thước và SHA-256 khớp manifest. Trong bốn tháng lịch đã chọn có 15.311.662 lượt đón và 15.310.225 lượt trả. Các lượt ngoài kỳ lần lượt là 49 và 1.486. Kiểm tra độc lập đối chiếu 32 nhóm tháng và biểu phí với Fact, cho kết quả khớp về số chuyến, doanh thu, tiền boa ghi nhận, tốc độ và phí CBD. Bộ truy vấn phân tích chạy thành công với tháng mẫu 06/2024 và 06/2025. Gói bàn giao kèm hướng dẫn về grain, khóa, chỉ số và dữ liệu tham chiếu bản đồ.
