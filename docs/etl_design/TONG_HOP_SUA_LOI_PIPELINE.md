# Tổng hợp vấn đề và các phần đã sửa trong pipeline ETL

**Ngày tổng hợp:** 12/12/2026  
**Nhánh thực hiện:** `Tphuonggggg/fix-incremental-discovery`  
**Phạm vi:** phát hiện file incremental, quản lý batch, khôi phục staging và xử lý chạy lại trên Mage/controller.

## 1. Tổng quan

Các thay đổi được thực hiện qua bốn commit:

| Commit | Nội dung chính |
|---|---|
| `ca79cb1` | Mở rộng discovery từ tháng mới nhất sang toàn bộ khoảng tháng cấu hình trong catalog VALIDATED. |
| `952dbaa` | Sửa thứ tự đọc `.env`; bổ sung kiểm thử phạm vi và truy vấn chặn các attempt chưa xử lý xong. |
| `057eb4a` | Sửa ownership bền vững của batch, khôi phục đúng file gốc và no-op thực sự trong native Mage. |
| `cc3584c` | Sửa xung đột tham số `context` trên Mage thật; bổ sung kiểm chứng recovery đầu cuối, graph Mage, host repeat và migration. |

Pipeline trước đây **đã có khả năng xử lý một tháng cũ được chỉ định rõ**, cùng các cơ chế backfill, recovery và replacement có phê duyệt. Lỗi discovery nằm ở trigger định kỳ chỉ chọn tháng lớn nhất; các sửa đổi không được hiểu là xây lại toàn bộ những cơ chế vốn đã tồn tại.

## 2. Các vấn đề, phương pháp sửa và vị trí thay đổi

### 2.1. Trigger định kỳ chỉ chọn tháng VALIDATED mới nhất

**Vấn đề:** trigger lấy `max(source_year_month)`. Nếu tháng mới nhất đã thành công nhưng một tháng cũ chưa được nạp, tháng cũ không được đưa vào lượt chạy định kỳ.

**Cách sửa:**

- Đọc các file VALIDATED trong khoảng tháng cấu hình, thay vì chỉ chọn một tháng lớn nhất.
- Kiểm tra giá trị bắt buộc, định dạng tháng/checksum, tên file và các trường hợp trùng tháng hoặc filename trước khi dispatch.
- Sắp xếp công việc còn thiếu theo thứ tự thời gian.
- Dùng catalog snapshot riêng khi thực thi để chỉnh sửa catalog giữa lượt chạy không làm thay đổi danh sách đã lập kế hoạch.
- Giữ controller hiện có làm nơi thực hiện checksum/schema verification, DDS, reconciliation, commit và cleanup.

**Sửa ở:** [run_dds_incremental.py](../../deployment/scripts/run_dds_incremental.py), chủ yếu các hàm `read_catalog()`, `plan()` và `trigger()`.

**Cấu hình:** `DDS_FROM_MONTH`, `DDS_TO_MONTH`, `--from-month`, `--to-month`, `--plan`. Vẫn hỗ trợ `DDS_CATALOG_PATH` và `DDS_EXPECTED_PEAK_BYTES`.

### 2.2. So sánh lịch sử phải dùng lần thành công mới nhất, đúng pipeline/source

**Vấn đề:** tìm bất kỳ checksum từng thành công trong lịch sử có thể làm một bản A cũ bị coi là đã xử lý, dù bản thành công hiện tại của cùng filename là B. Lịch sử của pipeline/source khác cũng không được dùng để quyết định skip.

**Cách sửa:**

- Discovery lấy attempt STAGED thuộc batch SUCCESS mới nhất cho từng filename trong scope `pl_taxi_master` / `yellow_taxi_tripdata`.
- Cùng checksum và metadata phù hợp: bỏ qua.
- Chưa từng thành công: đưa vào danh sách cần nạp.
- Checksum khác bản thành công mới nhất: trả thông tin chờ quy trình replacement có phê duyệt; không dispatch như file mới thông thường.
- SQL validation cũng dùng bản thành công mới nhất; metadata bất biến của cùng identity không được ghi đè bằng thông tin mâu thuẫn.

**Sửa ở:**

- [run_dds_incremental.py](../../deployment/scripts/run_dds_incremental.py): `history()`, `plan()`.
- [003_control_functions.sql](../../sql/control/003_control_functions.sql): `control.validate_file()`.
- [011_durable_ingestion_ownership.sql](../../sql/migrations/011_durable_ingestion_ownership.sql): bản nâng cấp tương ứng của `control.validate_file()`.

### 2.3. Attempt lỗi, staging chưa hoàn tất hoặc cleanup pending cần được báo rõ

**Vấn đề:** tạo batch mới khi batch cũ chưa xử lý xong có thể gây chồng lấn ownership/staging. Coi những trường hợp này là skip thành công sẽ che mất nhu cầu recovery.

**Cách sửa:**

- Discovery kiểm tra các attempt chưa giải quyết trong đúng pipeline/source.
- Failure chỉ được coi là đã được thay thế khi các filename liên quan đều có lần nạp thành công sau đó theo điều kiện truy vấn.
- Giữ các gate cleanup pending và replacement pending của controller.
- Trả batch ID và hướng xử lý; không tự đoán batch để resume, không tự xóa staging.
- Kế hoạch bị chặn trả **exit code 2** để scheduler/operator nhận biết cần can thiệp.

**Sửa ở:** [run_dds_incremental.py](../../deployment/scripts/run_dds_incremental.py): `blockers()`, `trigger()`; [011_durable_ingestion_ownership.sql](../../sql/migrations/011_durable_ingestion_ownership.sql): gate khi tạo owned batch.

### 2.4. Khoảng tháng trong `.env` bị bỏ qua

**Vấn đề:** trigger tạo giá trị mặc định cho parser trước khi gọi `load_dotenv()`, nên `DDS_FROM_MONTH` / `DDS_TO_MONTH` chỉ có trong `.env` không được áp dụng.

**Cách sửa:** tải `.env` trước khi đọc environment defaults. Thứ tự ưu tiên là:

1. Giá trị CLI được truyền rõ.
2. Biến môi trường đã có trong process.
3. Giá trị trong `.env`.
4. Giá trị mặc định trong mã nguồn.

**Sửa ở:** [run_dds_incremental.py](../../deployment/scripts/run_dds_incremental.py): `trigger()`.

### 2.5. Batch được tạo nhưng chưa kịp gắn vào tracking child

**Vấn đề:** `run_files()` chỉ gắn `batch_id` sau khi `run_ingestion()` trả về. Nếu lỗi hoặc bị ngắt ở giữa, batch đã tồn tại nhưng tracking chưa lưu được quan hệ sở hữu để recovery xác định chính xác.

**Cách sửa:**

- Truyền parent run ID và source month tới bước tạo batch.
- Thêm `control.start_owned_batch()` để tạo batch và gắn đúng monthly child trong **cùng một transaction PostgreSQL**.
- Khóa và kiểm tra pipeline/source, khoảng tháng, trạng thái parent/child, ownership hiện có và quan hệ RETRY với batch gốc.
- Lưu `backfill_run_id`, `source_year_month` trên batch để giữ dấu vết ngay cả khi child được liên kết sang retry.
- Thêm trigger lưu `file_version_id` vào child ngay khi xác minh identity, trước staging publication.
- Khi ingestion lỗi trước lúc trả kết quả, controller truy xuất batch qua đúng run/month đã lưu; không đoán batch mới nhất toàn hệ thống.
- Chặn progress updater ghi đè child đã SUCCESS hoặc đổi ownership sang batch khác.

**Sửa ở:**

- [011_durable_ingestion_ownership.sql](../../sql/migrations/011_durable_ingestion_ownership.sql): bổ sung cột; `start_owned_batch()`, `persist_owned_version()` và trigger.
- [get_extraction_window.py](../../mage_project/data_loaders/get_extraction_window.py): gọi API tạo batch có ownership.
- [run_24_month_backfill.py](../../deployment/scripts/run_24_month_backfill.py): `run_ingestion()`, `run_files()`, `update_backfill_file()`.

**Hành vi native Mage:** yêu cầu hai bounds tháng được truyền rõ và bằng nhau; nhiều tháng đi qua controller tuần tự.

### 2.6. Lost-staging recovery có thể đọc bản B từ catalog thay vì bản A ban đầu

**Vấn đề:** recovery trước đây lấy lại tháng từ batch lỗi rồi ingest theo catalog hiện tại. Nếu catalog đã trỏ sang B, retry có nguy cơ xử lý sai immutable identity của batch gốc A.

**Cách sửa:**

- Đọc filename, version ID, SHA-256, schema và kích thước từ metadata của attempt gốc.
- Xác minh byte của A **trước khi reset trạng thái recovery hoặc ghi staging**.
- Thêm `--recovery-file` để chỉ rõ vị trí bản A được giữ lại.
- Tạo snapshot catalog phục hồi chỉ chứa identity A và ràng buộc expected identity xuyên suốt ingestion.
- Nếu chỉ còn B hoặc metadata/byte không khớp: dừng trước mutation. Chuyển sang B phải dùng quy trình replacement đã được duyệt.
- Giữ các gate chống staging/classification/DQ/reconciliation còn dữ liệu hoặc marker không an toàn.
- Cho phép xử lý idempotent phần Fact cùng version A đã tồn tại; chặn trường hợp Fact của filename đó đang có version khác.

**Sửa ở:**

- [run_24_month_backfill.py](../../deployment/scripts/run_24_month_backfill.py): `recovery_identity()`, `prepare_lost_staging_retry()`, `recover_lost_staging()`, expected identity trong `run_ingestion()` và tùy chọn CLI.
- [verify_checksum.py](../../mage_project/transformers/verify_checksum.py): xác minh byte/schema/size, schema registry và identity khi recovery hoặc rerun validation.

### 2.7. Native Mage cần no-op thật sự khi file hiện tại đã thành công

**Vấn đề:** chỉ lọc hết file cần xử lý chưa đủ để ngăn graph tiếp tục chạy các block staging, dbt hoặc cleanup. Đồng thời, scope rỗng/lỗi không được đánh đồng với một lượt lặp hợp lệ.

**Cách sửa:**

- Discovery và verification xác minh scope được yêu cầu; không dùng watermark làm lý do loại tháng cũ.
- Khi tất cả file được xác nhận là bản hiện tại đã thành công, gọi `control.close_verified_noop()`.
- Hàm SQL kiểm tra latest scoped SUCCESS, reconciliation, cleanup evidence và các attempt mới hơn chưa hoàn tất.
- Đóng attempt mới thành `CANCELLED / ALREADY_PROCESSED`; các bước downstream chưa chạy được đánh dấu SKIPPED.
- Không tạo watermark mới và không giả lập downstream SUCCESS cho attempt này.
- Thêm guard bền vững cho từng block downstream: dù Mage gọi độc lập hoặc rerun block, guard vẫn kiểm tra no-op đã đóng trước khi bỏ qua phần xử lý dữ liệu.
- Tracking parent hoàn toàn tái sử dụng evidence được đóng với lý do SKIPPED; validation flags vẫn PENDING để phản ánh attempt này không chạy lại DDS tests.

**Sửa ở:**

- [discover_source_files.py](../../mage_project/transformers/discover_source_files.py).
- [verify_checksum.py](../../mage_project/transformers/verify_checksum.py).
- [filter_incremental.py](../../mage_project/transformers/filter_incremental.py).
- [lifecycle.py](../../mage_project/utils/lifecycle.py): decorator `bypass_verified_noop()`.
- [011_durable_ingestion_ownership.sql](../../sql/migrations/011_durable_ingestion_ownership.sql): `control.close_verified_noop()`.

**Các block đã gắn guard:**

| Nhóm | File |
|---|---|
| Đọc và chuẩn hóa | `mage_project/transformers/load_source_files.py`, `canonicalize_schema.py`, `standardize_and_validate.py` |
| Quarantine và staging | `mage_project/data_exporters/write_technical_quarantine.py`, `load_stage.py` |
| Xác nhận staging | `mage_project/transformers/verify_stage.py` |
| Điều phối DDS/cleanup | `mage_project/data_exporters/run_dbt_and_cleanup.py` |

### 2.8. Guard no-op xung đột với tham số `context` của Mage thật

**Vấn đề:** kiểm thử graph thực tế phát hiện lỗi `got multiple values for argument 'context'`: Mage truyền thêm keyword `context`, trong khi wrapper cũng dùng tên đó cho đối số upstream đầu tiên.

**Cách sửa:** wrapper nhận `*args, **kwargs`, đọc upstream context từ phần positional, rồi truyền nguyên các đối số cho block. Cách này tránh chiếm tên keyword mà runtime tự đưa vào.

**Sửa ở:** [lifecycle.py](../../mage_project/utils/lifecycle.py). Regression test tại [test_pipeline_repairs.py](../../tests/test_pipeline_repairs.py) truyền thêm keyword `context` giống runtime.

## 3. Migration và bootstrap đã đồng bộ ở đâu?

| File | Vai trò |
|---|---|
| [011_durable_ingestion_ownership.sql](../../sql/migrations/011_durable_ingestion_ownership.sql) | Upgrade bổ sung ownership, trigger version, no-op lifecycle và cập nhật validation. Backfill quan hệ ownership cũ nếu liên kết không mơ hồ. |
| [003_control_functions.sql](../../sql/control/003_control_functions.sql) | Đồng bộ định nghĩa gốc của `validate_file()` cho cài đặt từ nguồn SQL. |
| [build_database_bootstrap.ps1](../../deployment/scripts/build_database_bootstrap.ps1) | Bổ sung migration011 vào danh sách nguồn tạo bootstrap. |
| [000_full_database_bootstrap.sql](../../sql/bootstrap/000_full_database_bootstrap.sql) | File sinh lại từ các nguồn SQL, có migration011. Không chỉnh tay file generated. |

**Trạng thái triển khai:** migration/bootstrap đã được kiểm tra trên database fixture cô lập; **chưa áp dụng lên database demo dùng chung**. Cần triển khai migration011 lên target được duyệt trước khi dùng các block Python mới.

## 4. Kiểm thử và bằng chứng đã có

### 4.1. Regression tests

Đã chạy đạt, theo từng nhóm:

- **89** kiểm thử offline, bao gồm các case discovery/controller trước đó.
- **8** kiểm thử PostgreSQL thật trên database fixture riêng.
- **11** kiểm thử utilities Mage.

Tổng cộng **108 kiểm thử regression/utilities đạt**. Ngoài ra có harness đầu cuối thực tế bên dưới; không cộng các assertion của harness thành một số lượng unittest mới.

| File kiểm thử | Nội dung |
|---|---|
| [test_incremental_discovery.py](../../tests/test_incremental_discovery.py) | Tháng cũ còn thiếu, thứ tự tháng, revision, latest/scoped history, no-op, `.env` precedence, catalog lỗi và blocker query. |
| [test_pipeline_repairs.py](../../tests/test_pipeline_repairs.py) | Lỗi trước lúc ingestion trả về, interruption, xác minh A trước recovery mutation, bypass lặp và keyword `context`. |
| [test_pipeline_repairs_postgres.py](../../tests/test_pipeline_repairs_postgres.py) | Rollback/conflict ownership, version persistence, latest identity, metadata conflict, recovery và no-op trên PostgreSQL thật. |
| [test_backfill_safety_gates.py](../../tests/test_backfill_safety_gates.py) | Duy trì các gate controller; điều chỉnh kiểm thử theo expected identity và liên kết parent mới. |
| [test_mage_full_orchestration.py](../../tests/test_mage_full_orchestration.py) | Duy trì contract của block điều phối native Mage và cách nạp utility mới trong test. |
| [run_pipeline_repair_e2e.py](../../tests/run_pipeline_repair_e2e.py) | Harness tổng hợp chạy staging, DDS/dbt, recovery, host repeat, upgrade và graph Mage thật trên Docker cô lập. |

### 4.2. Recovery đầu cuối và native Mage graph thật

Môi trường: PostgreSQL16/PostGIS, Mage **0.9.76**, dbt-core **1.8.7**, postgres adapter **1.8.2**, trong các container riêng. Dữ liệu được sinh tổng hợp: ba chuyến cho mỗi tháng `2024-05` và `2024-06`; metadata nâng cấp có nhãn `2025-06`.

Các kết quả đã quan sát:

1. Upgrade từ metadata trước011: batch lỗi được gắn đúng parent/month, child metadata giữ nguyên.
2. Tạo staging và DDS thật, chủ động gây exception trước dbt tests; sau đó giữ lại hai trong ba Fact rows của A và mô phỏng mất staging/classification trong fixture.
3. Catalog chuyển sang B: recovery không có A bị từ chối; cung cấp A thì recovery đi hết staging → **16 DDS models** → **15 dbt tests** → reconciliation → SUCCESS/watermark → gated cleanup.
4. Sau recovery có đúng ba source keys của A; giữ nguyên trip keys của hai dòng đã giữ lại, không phát sinh Fact trùng và không đăng ký/publish B.
5. Parent hỗn hợp: tháng05 skip và tháng06 nạp mới hoàn tất đúng. Host repeat đi qua `record_verified_skip()` và finalization vẫn giữ nguyên Fact/watermark.
6. Chạy **hai lần graph Mage thật** bằng `Pipeline.execute_sync`, dùng bounds một tháng rõ ràng, bật block tests và đọc lại serialized output bằng variable manager.
7. Kết quả native là SKIPPED, batch `CANCELLED / ALREADY_PROCESSED`, Fact giữ ở sáu dòng, watermark không đổi; counters tại staging publication/dbt/cleanup đều **0 / 0 / 0**.

Harness kết thúc với `REPAIR_E2E_PASS`. Các container và network fixture đã được gỡ sau kiểm thử.

## 5. Các tài liệu vận hành liên quan

- [INCREMENTAL_DISCOVERY.md](INCREMENTAL_DISCOVERY.md): cấu hình range/plan, discovery và recovery policy.
- [PIPELINE_REPAIR_HANDOVER.md](PIPELINE_REPAIR_HANDOVER.md): hợp đồng ownership/recovery/no-op, migration và ví dụ demo bốn tháng.
- [PIPELINE_REPAIR_ACCEPTANCE.md](PIPELINE_REPAIR_ACCEPTANCE.md): môi trường, lệnh tái hiện và kết quả kiểm chứng đầu cuối mới nhất.
- [README.md](../../README.md) và [dbt_project/README.md](../../dbt_project/README.md): đã bổ sung liên kết/hướng dẫn tương ứng.

## 6. Phạm vi chưa thực hiện và giới hạn còn lại

- Không sửa Power BI, không mở rộng OLAP/reporting scope.
- Không thay đổi database demo dùng chung, không nạp tháng thật, không chạy full24; chưa push/PR/merge.
- Discovery phụ thuộc catalog đã được cập nhật và VALIDATED theo nguồn. Không có upstream crawler mới; source revision chưa có trong catalog thì chưa thể được phát hiện qua so sánh này.
- File checksum thay đổi vẫn cần quy trình replacement có phê duyệt. Discovery/recovery không tự phê duyệt hoặc tự thay dữ liệu cũ bằng B.
- Kiểm thử dùng exception có kiểm soát và mô phỏng mất transient storage trong fixture; chưa chứng minh recovery sau mất điện hoặc kill process thật.
- Chưa nghiệm thu chạy đồng thời trên lịch live, full24 hoặc hiệu năng dữ liệu lớn.
- Retry chưa kịp xác minh immutable identity vẫn cần operator điều tra theo batch/run/month và retry-parent đã lưu; hệ thống không tự suy đoán version hay tạo attempt chồng lấn.

**Kết luận:** các sửa đổi đã mở rộng discovery đúng khoảng tháng, lưu ownership đủ sớm để phục hồi, giữ recovery bám đúng file gốc và làm no-op thực sự trên cả controller lẫn graph Mage. Phần triển khai lên môi trường demo/chính thức và các nghiệm thu ngoài phạm vi trên cần thực hiện riêng.
