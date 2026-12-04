# Cụm 3 Mage: streaming và staging gọn

Ngày triển khai ban đầu: 2026-11-26. Cập nhật orchestration: 2026-11-29.

Trạng thái hiện tại: **đã áp dụng `direct + streaming + slim-v2` trên database Docker**. Cụm này không thay đổi DDS/OLAP, công thức nghiệp vụ, source key, technical/business DQ, LSET/CET hoặc điều kiện commit watermark.

## Kiến trúc đang chạy

```text
Parquet bất biến + catalog/checksum/schema registry
  → đọc Arrow theo 50.000 dòng
  → source identity + canonicalize + technical flags
  → một COPY liên tục vào stage.yellow_taxi_trip_data
  → derive technical quarantine server-side
  → một scan count/key/scope/partition
  → dựng lại PK + unique index
  → commit data + receipt + trạng thái STAGED cùng transaction
```

- Mỗi source row chỉ có một physical row.
- `stage.yellow_taxi_raw` là compatibility view của toàn bộ physical rows.
- `stage.yellow_taxi_canonical` là compatibility view với `technical_valid=true`.
- `dq.technical_quarantine` lưu đúng phần bù `technical_valid=false`, error flags và original payload.
- Metadata file bất biến nằm một lần trong `control.source_file_version`; quan hệ file/version với batch nằm trong `stage.stage_file_batch`.
- dbt vẫn đọc hai relation logic cũ, vì vậy grain và giao diện bàn giao không đổi.
- Source Parquet được kiểm footer, size, mtime và SHA-256 trước commit.

## Cấu hình Mage

```yaml
prepare_mode: streaming
stage_load_mode: direct
stage_storage_mode: slim
source_batch_size: 50000
canonical_batch_size: 50000
run_type: BACKFILL
```

`slim-v2` là version contract trong PostgreSQL, không phải giá trị biến Mage. UI và runner vẫn truyền `stage_storage_mode=slim`.

`run_pipeline_in_one_process` vẫn để `false` trong metadata UI. Benchmark QA `execute_sync` không được dùng để khẳng định scheduler UI không có process gap; SLA `load_stage` và tổng pipeline phải báo riêng.

## Migration

1. `008_mage_raw_cast_payload.sql`: giữ original value của lỗi cast.
2. `009_slim_stage_optin.sql`: chuẩn hóa metadata và tạo contract `slim-v1` trung gian.
3. `010_slim_v2_unified_stage.sql`: tạo unified physical table và thay nội dung hai compatibility view bằng `CREATE OR REPLACE VIEW`.

Rollback `010_slim_v2_rollback.sql` chỉ chạy khi staging rỗng và không có batch active. Guard fail-closed; không dùng `CASCADE` mù và không xóa volume để rollback.

## Transaction và recovery

Direct mode chỉ nhận đúng một file/version và target sạch. Loader lấy advisory lock và table lock `NOWAIT`; batch STAGED hoặc dirty target bị từ chối. COPY, technical quarantine, validation, index build, counters, receipt và chuyển STAGED cùng nằm trong một transaction.

Lỗi trước commit rollback cả dữ liệu và DDL index. Mất phản hồi sau commit được nhận diện bằng receipt + actual counts, không COPY lần hai. UNLOGGED loss sau crash làm actual-count verification fail; receipt một mình không đủ chứng minh staging còn dữ liệu.

Sau `verify_stage`, pipeline chạy block `run_dbt_and_cleanup`. Block này dùng lại `deployment/scripts/run_24_month_backfill.py` để tạo parent checkpoint một file, chạy dbt build DDS, 15 batch tests, reconciliation, commit batch/watermark, cleanup và đóng parent SUCCESS. Nếu dbt lỗi, staging được giữ để retry downstream; nếu cleanup lỗi sau commit, retry block chỉ thực hiện cleanup và không nạp Fact lần hai. Batch mới bị chặn khi batch SUCCESS trước còn pending cleanup. OLAP không nằm trong đường này.

Container Mage cài đúng dbt-core 1.8.7 và dbt-postgres 1.8.2. Source dbt/deployment/profiles được mount read-only; log, target và work artifacts ghi dưới `data/work/task_4_4/<batch_id>` và được xóa sau SUCCESS.

## Benchmark và kiểm chứng

QA full-month ban đầu, nguồn local, chunk 50.000, không gồm scheduler wait, DDS hoặc reference initialization:

| Tháng | Dòng | `load_stage` | Source → STAGED |
|---|---:|---:|---:|
| 2024-05 | 3.723.833 | 107,110 giây | 110,551 giây |
| 2025-05 | 4.591.845 | 125,800 giây | 131,577 giây |

Kiểm chứng bổ sung:

- migration/rollback và fault injection PASS;
- Raw = Canonical + Technical và source identity PASS;
- dbt fixture slim-v1/slim-v2 parity về Fact, totals và disposition;
- `dbt run` staging/intermediate 2/2 PASS;
- `dbt test --select source:stage` 17/17 PASS;
- người dùng chạy UI 2024-05 khoảng 2 phút và chạy thành công 2025-05.

Kiểm chứng integration ngày 29/11/2026 trên database Docker sạch, tháng 2024-04, chunk 100.000: Mage nạp 3.514.289 dòng; dbt build 16/16; batch tests 15/15; Fact 3.453.950; business quarantine 60.339; duplicate 0; reconciliation row/amount delta bằng 0; batch/parent/watermark/cleanup SUCCESS; staging và classification còn 0 dòng sau cleanup. Đây là một lượt kiểm chứng tích hợp, không thay benchmark lặp ba lần và không thay bằng chứng 24 tháng.
