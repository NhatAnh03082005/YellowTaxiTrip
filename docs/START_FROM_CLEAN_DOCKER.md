# Khởi tạo project từ Docker sạch

Tài liệu này dành cho máy mới hoặc sau khi đã xóa volume PostgreSQL của riêng project. Không chạy bootstrap clean lên database đang chứa batch hoặc dữ liệu DDS.

## 1. Điều kiện trước khi bắt đầu

- Docker Desktop đang chạy.
- PowerShell mở tại root repository.
- Các file Parquet 2024–2025 tồn tại dưới `data/yellow_taxi/by_year_month/`.
- Catalog `data/catalog/yellow_taxi_2024_2025.csv` và schema registry còn nguyên.
- Ổ chứa Docker còn đủ dung lượng. Forecast 24 tháng hiện dùng tối thiểu 50 GiB và controller vẫn giữ thêm 25% tổng dung lượng ổ làm vùng an toàn.

## 2. Cấu hình cục bộ

```powershell
Copy-Item .env.example .env
New-Item -ItemType Directory -Force .dbt | Out-Null
Copy-Item dbt_project/profiles.yml.example .dbt/profiles.yml
```

Mở `.env`, thay `POSTGRES_PASSWORD=replace_with_local_password` bằng mật khẩu cục bộ. Không commit `.env`, `.dbt/profiles.yml` hoặc `mage_project/io_config.yaml`.

Nếu máy chưa có môi trường Python:

```powershell
py -3.11 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r .\deployment\requirements-controller.txt

py -3.11 -m venv .venv-dbt
& .\.venv-dbt\Scripts\python.exe -m pip install --upgrade pip
& .\.venv-dbt\Scripts\python.exe -m pip install dbt-core==1.8.7 dbt-postgres==1.8.2
```

## 3. Khởi động Docker và tạo database bằng một lệnh

```powershell
& .\deployment\scripts\initialize_clean_database.ps1
```

Script sẽ build/start Compose, chờ PostgreSQL healthy, tạo bundle SQL từ các file nguồn, áp toàn bộ schema/control/staging/index/function/migration và kiểm tra trạng thái cuối. Kết quả bắt buộc:

```text
slim-v2 | watermark 0 | batches 0 | staging rows 0
```

File SQL độc lập nằm tại `sql/bootstrap/000_full_database_bootstrap.sql`. Có thể áp thủ công trên database Compose sạch:

```powershell
Get-Content -Raw .\sql\bootstrap\000_full_database_bootstrap.sql |
  docker compose exec -T postgres sh -lc `
  'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

Các bảng Fact/Dimension do dbt quản lý và được tạo trong lượt batch đầu; không tạo chúng thủ công trong bootstrap.

## 4. Nạp reference một lần trong Mage

Mở `http://127.0.0.1:6789`, chạy lần lượt:

1. `pl_database_connection_test`.
2. `pl_reference_taxi_zone`.

Reference đạt khi có 265 dòng lookup và 263 dòng geometry. `pl_yellow_taxi_ingestion` hiện sở hữu trọn một tháng: Mage ingestion → dbt build → 15 tests → reconciliation → batch SUCCESS/watermark → cleanup. OLAP không nằm trong pipeline này.

## 5. Chạy một tháng hoàn chỉnh bằng Mage

Trong Mage UI, đặt `source_year_month_from` và `source_year_month_to` bằng cùng một tháng, dùng catalog 24 tháng, rồi chạy `pl_yellow_taxi_ingestion`. Cấu hình khuyến nghị:

```yaml
prepare_mode: streaming
stage_load_mode: direct
stage_storage_mode: slim
source_batch_size: 100000
canonical_batch_size: 100000
catalog_path: /home/src/data/catalog/yellow_taxi_2024_2025.csv
run_type: BACKFILL
source_year_month_from: 2024-01
source_year_month_to: 2024-01
```

Block cuối `run_dbt_and_cleanup` trả `SUCCESS` khi DDS, 15 tests, reconciliation, watermark và cleanup cùng đạt. Lượt lặp đã được xác minh trả `SKIPPED` và giữ watermark. Nếu một block lỗi, xử lý batch theo metadata trước khi chuyển sang tháng sau.

Catalog mặc định chứa các file 2024–2025, còn phạm vi mặc định của DAG là 05/2024. Với demo4, đặt hai cận bằng nhau rồi chạy lần lượt `2024-05`, `2024-06`, `2025-05` và `2025-06`. DAG kiểm file trong từng tháng; bộ điều khiển chạy nhiều tháng theo thứ tự. [Hướng dẫn chạy lại và phục hồi batch](etl_design/PIPELINE_REPAIR_HANDOVER.md)

## 6. Cấu hình PowerShell cho controller

```powershell
$env:POSTGRES_HOST = '127.0.0.1'
$env:POSTGRES_HOST_PORT = '5433'
$env:POSTGRES_PORT = '5433'
$env:DBT_HOST = '127.0.0.1'
$env:DBT_PORT = '5433'

$env:ALLOW_STAGING_CLEANUP = '1'
$env:ALLOW_24_MONTH_BACKFILL = '1'
$env:MAGE_STAGE_STORAGE = 'slim'
$env:MAGE_STAGE_LOAD_MODE = 'direct'
$env:MAGE_PREPARE_MODE = 'streaming'
$env:MAGE_BATCH_SIZE = '100000'
$env:DBT_WORK_MEM_MB = '64'
$env:DBT_THREADS = '2'
```

`MAGE_STAGE_STORAGE=slim` là biến người chạy sử dụng. `slim-v2` chỉ là marker nội bộ để cleanup phân biệt đúng kiến trúc unified staging.

## 7. Approval và dung lượng cho 24 tháng

Sao chép template:

```powershell
Copy-Item .\docs\templates\24_MONTH_BACKFILL_APPROVAL.md `
  .\docs\24_MONTH_BACKFILL_APPROVAL.local.md
```

Hai owner phải đổi trạng thái thành `APPROVED` sau khi kiểm tra reference, database sạch và dung lượng. Không ghi APPROVED giả để vượt gate.

Forecast hiện dùng 50 GiB:

```powershell
$env:DDS_EXPECTED_PEAK_BYTES = '53687091200'
```

Nếu disk gate từ chối thì phải giải phóng/chuyển ổ Docker; không giảm forecast chỉ để cho lệnh chạy.

## 8. Chạy tuần tự đủ 24 tháng bằng controller

```powershell
& .\.venv\Scripts\python.exe `
  .\deployment\scripts\run_24_month_backfill.py `
  --run-type BACKFILL `
  --from-month 2024-01 `
  --to-month 2025-12 `
  --enable-cleanup `
  --expected-peak-bytes $env:DDS_EXPECTED_PEAK_BYTES `
  --v2-approval-file .\docs\24_MONTH_BACKFILL_APPROVAL.local.md
```

Runner xử lý tuần tự từng file bằng cùng các hàm production mà block Mage sử dụng. Trong một chiến dịch chỉ chọn một owner: hoặc controller, hoặc các Mage runs tuần tự; không chạy cả hai cùng lúc.

Nếu bị lỗi, giữ nguyên database và đọc batch/run ID trong log. Dùng đúng recovery (`--resume-batch`, `--retry-cleanup` hoặc `--continue-run`); không reset hay chạy lại từ đầu khi chưa xác định trạng thái.

## 9. Kết thúc chiến dịch

Parent BACKFILL vẫn chờ validation tổng thể sau khi 24 child batch hoàn tất. Thực hiện full audit, lưu evidence DDS, cập nhật trạng thái validation rồi mới `--finalize-run`. Không finalize giả để bỏ qua gate; OLAP/reporting vẫn là job riêng sau khi DDS được nghiệm thu.

