\set ON_ERROR_STOP on

-- Additive upgrade: apply in a maintenance window, never to a live writer.
ALTER TABLE control.etl_batch
    ADD COLUMN IF NOT EXISTS backfill_run_id bigint REFERENCES control.etl_backfill_run(backfill_run_id),
    ADD COLUMN IF NOT EXISTS source_year_month char(7);

-- Preserve unambiguous pre-upgrade ownership; ambiguous legacy rows require review.
UPDATE control.etl_batch b SET backfill_run_id=f.backfill_run_id,source_year_month=f.source_year_month
FROM control.etl_backfill_file f
WHERE b.batch_id=f.batch_id AND b.backfill_run_id IS NULL
  AND (SELECT count(*) FROM control.etl_backfill_file other WHERE other.batch_id=b.batch_id)=1;

CREATE OR REPLACE FUNCTION control.start_owned_batch(
    p_run bigint, p_month text, p_run_type varchar, p_parent bigint DEFAULT NULL,
    p_actor varchar DEFAULT 'mage', p_worker varchar DEFAULT NULL
) RETURNS TABLE(batch_id bigint, lset timestamptz, cet timestamptz, backfill_run_id bigint)
LANGUAGE plpgsql AS $$
DECLARE
    r control.etl_backfill_run%ROWTYPE;
    f control.etl_backfill_file%ROWTYPE;
    b record;
BEGIN
    IF (p_run_type='RETRY' AND (p_run IS NULL OR p_parent IS NULL))
       OR (p_run_type<>'RETRY' AND p_parent IS NOT NULL) THEN
        RAISE EXCEPTION 'Retry requires explicit original run and failed parent';
    END IF;
    IF p_month IS NULL OR p_month !~ '^[0-9]{4}-(0[1-9]|1[0-2])$' THEN
        RAISE EXCEPTION 'Owned ingestion requires one explicit source month';
    END IF;
    PERFORM pg_advisory_xact_lock(hashtext('yellow_taxi_staging_writer'));
    IF EXISTS (SELECT 1 FROM control.etl_batch unfinished
               WHERE unfinished.pipeline_name='pl_taxi_master' AND unfinished.source_name='yellow_taxi_tripdata'
                 AND unfinished.status='FAILED' AND unfinished.batch_id IS DISTINCT FROM p_parent
                 AND NOT EXISTS (SELECT 1 FROM control.etl_file a WHERE a.batch_id=unfinished.batch_id)) THEN
        RAISE EXCEPTION 'Unresolved failed ingestion without file evidence; recover its durable batch before starting another';
    END IF;
    IF p_run IS NULL THEN
        INSERT INTO control.etl_backfill_run(pipeline_name,source_name,source_month_from,source_month_to,expected_file_count)
        VALUES ('pl_taxi_master','yellow_taxi_tripdata',p_month,p_month,1)
        RETURNING * INTO r;
        INSERT INTO control.etl_backfill_file(backfill_run_id,source_year_month)
        VALUES (r.backfill_run_id,p_month);
    ELSE
        SELECT * INTO r FROM control.etl_backfill_run WHERE control.etl_backfill_run.backfill_run_id=p_run FOR UPDATE;
    END IF;
    IF r.backfill_run_id IS NULL OR r.status <> 'RUNNING'
       OR r.pipeline_name <> 'pl_taxi_master' OR r.source_name <> 'yellow_taxi_tripdata'
       OR p_month NOT BETWEEN r.source_month_from AND r.source_month_to THEN
        RAISE EXCEPTION 'Invalid ingestion parent scope/state';
    END IF;
    SELECT * INTO f FROM control.etl_backfill_file
    WHERE control.etl_backfill_file.backfill_run_id=r.backfill_run_id AND source_year_month=p_month FOR UPDATE;
    IF NOT FOUND OR f.status NOT IN ('PENDING','RUNNING') OR f.cleanup_status <> 'PENDING'
       OR (p_run_type='RETRY' AND f.batch_id IS DISTINCT FROM p_parent)
       OR (f.batch_id IS NOT NULL AND NOT (p_run_type='RETRY' AND f.batch_id=p_parent
           AND EXISTS (SELECT 1 FROM control.etl_batch old WHERE old.batch_id=p_parent
                       AND old.status='FAILED' AND old.pipeline_name=r.pipeline_name
                       AND old.source_name=r.source_name
                       AND old.backfill_run_id=r.backfill_run_id AND old.source_year_month=p_month))) THEN
        RAISE EXCEPTION 'Monthly ingestion ownership conflict';
    END IF;
    SELECT * INTO b FROM control.start_batch(r.pipeline_name,r.source_name,p_run_type,
        '1970-01-01'::timestamptz,p_parent,p_actor,p_worker);
    UPDATE control.etl_batch SET backfill_run_id=r.backfill_run_id, source_year_month=p_month
    WHERE control.etl_batch.batch_id=b.batch_id;
    UPDATE control.etl_backfill_file SET batch_id=b.batch_id,status='RUNNING',file_version_id=NULL
    WHERE control.etl_backfill_file.backfill_run_id=r.backfill_run_id AND source_year_month=p_month;
    RETURN QUERY SELECT b.batch_id,b.lset,b.cet,r.backfill_run_id;
END $$;

CREATE OR REPLACE FUNCTION control.persist_owned_version() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE b control.etl_batch%ROWTYPE;
BEGIN
    SELECT * INTO b FROM control.etl_batch WHERE batch_id=NEW.batch_id;
    IF b.backfill_run_id IS NOT NULL AND NEW.file_version_id IS NOT NULL THEN
        IF NEW.source_year_month <> b.source_year_month THEN RAISE EXCEPTION 'Owned file month mismatch'; END IF;
        UPDATE control.etl_backfill_file SET file_version_id=NEW.file_version_id
        WHERE backfill_run_id=b.backfill_run_id AND source_year_month=b.source_year_month
          AND batch_id=b.batch_id AND status='RUNNING'
          AND (file_version_id IS NULL OR file_version_id=NEW.file_version_id);
        IF NOT FOUND THEN RAISE EXCEPTION 'Verified version ownership conflict'; END IF;
    END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS persist_owned_version ON control.etl_file;
CREATE TRIGGER persist_owned_version AFTER INSERT OR UPDATE OF file_version_id ON control.etl_file
FOR EACH ROW EXECUTE FUNCTION control.persist_owned_version();

CREATE OR REPLACE FUNCTION control.close_verified_noop(p_batch bigint) RETURNS void LANGUAGE plpgsql AS $$
DECLARE b control.etl_batch%ROWTYPE; f control.etl_file%ROWTYPE; prior record;
BEGIN
    PERFORM pg_advisory_xact_lock(hashtext('yellow_taxi_staging_writer'));
    SELECT * INTO b FROM control.etl_batch WHERE batch_id=p_batch FOR UPDATE;
    IF b.status='CANCELLED' AND b.error_code='ALREADY_PROCESSED' THEN RETURN; END IF;
    IF b.status <> 'RUNNING' OR b.discovery_status <> 'SUCCESS'
       OR b.catalog_expected_count=0 OR b.catalog_checked_count<>b.catalog_expected_count
       OR b.files_discovered<>b.catalog_expected_count
       OR b.files_validated<>b.catalog_expected_count
       OR NOT EXISTS (SELECT 1 FROM control.etl_step_run WHERE batch_id=p_batch
                      AND step_name='FILE_VALIDATION' AND status='SUCCESS')
       OR (SELECT count(*) FROM control.etl_file WHERE batch_id=p_batch)<>b.catalog_expected_count THEN
        RAISE EXCEPTION 'Incomplete scope cannot close as no-op';
    END IF;
    FOR f IN SELECT * FROM control.etl_file WHERE batch_id=p_batch LOOP
        IF f.file_status <> 'SKIPPED_ALREADY_PROCESSED' THEN RAISE EXCEPTION 'No-op has pending files'; END IF;
        SELECT pf.*, pb.batch_id AS prior_batch INTO prior
        FROM control.etl_file pf JOIN control.etl_batch pb USING(batch_id)
        WHERE pf.source_file=f.source_file AND pb.pipeline_name=b.pipeline_name AND pb.source_name=b.source_name
          AND pb.status='SUCCESS' AND pf.file_status='STAGED'
        ORDER BY pb.ended_at DESC NULLS LAST,pb.batch_id DESC LIMIT 1;
        IF prior.file_version_id IS DISTINCT FROM f.file_version_id
           OR prior.source_file_sha256 IS DISTINCT FROM f.source_file_sha256
           OR prior.source_year_month IS DISTINCT FROM f.source_year_month
           OR prior.content_length IS DISTINCT FROM f.content_length
           OR prior.schema_fingerprint IS DISTINCT FROM f.schema_fingerprint
           OR prior.schema_version IS DISTINCT FROM f.schema_version
           OR NOT EXISTS (SELECT 1 FROM control.file_reconciliation_history h
                          WHERE h.file_version_id=f.file_version_id AND h.successful_batch_id=prior.prior_batch)
           OR NOT EXISTS (SELECT 1 FROM control.etl_backfill_file c
                          WHERE c.batch_id=prior.prior_batch AND c.status='SUCCESS' AND c.cleanup_status='SUCCESS')
           OR EXISTS (SELECT 1 FROM control.etl_batch unfinished JOIN control.etl_file uf USING(batch_id)
                      WHERE unfinished.batch_id<>p_batch AND unfinished.batch_id>prior.prior_batch
                        AND unfinished.pipeline_name=b.pipeline_name AND unfinished.source_name=b.source_name
                        AND uf.source_file=f.source_file AND unfinished.status NOT IN ('SUCCESS','CANCELLED')) THEN
            RAISE EXCEPTION 'No-op requires latest scoped cleaned reconciliation and no unfinished attempt';
        END IF;
        UPDATE control.etl_backfill_file SET status='SUCCESS', batch_id=prior.prior_batch,
            file_version_id=f.file_version_id, cleanup_status='SUCCESS', cleaned_at=clock_timestamp(),completed_at=clock_timestamp()
        WHERE backfill_run_id=b.backfill_run_id AND source_year_month=f.source_year_month AND batch_id=p_batch;
    END LOOP;
    UPDATE control.etl_step_run SET status='SKIPPED',started_at=clock_timestamp(),ended_at=clock_timestamp(),
        details=jsonb_build_object('reason','ALREADY_PROCESSED')
    WHERE batch_id=p_batch AND status='PENDING';
    UPDATE control.etl_batch SET status='CANCELLED',ended_at=clock_timestamp(),
        error_code='ALREADY_PROCESSED',error_message='Verified current immutable scope; no data path executed'
    WHERE batch_id=p_batch;
    UPDATE control.etl_backfill_run r SET completed_file_count=(SELECT count(*) FROM control.etl_backfill_file c
        WHERE c.backfill_run_id=r.backfill_run_id AND c.status='SUCCESS') WHERE r.backfill_run_id=b.backfill_run_id;
    -- Close a fully reused tracking scope explicitly, retaining PENDING validation
    -- flags: this attempt did not execute DDS tests or create a new watermark.
    UPDATE control.etl_backfill_run SET status='SUCCESS',ended_at=clock_timestamp(),
        validation_evidence=validation_evidence || jsonb_build_object('outcome','SKIPPED',
            'reason','reused latest cleaned reconciliation','cancelled_attempt',p_batch)
    WHERE backfill_run_id=b.backfill_run_id AND status='RUNNING'
      AND completed_file_count=expected_file_count
      AND NOT EXISTS (SELECT 1 FROM control.etl_backfill_file c
                      WHERE c.backfill_run_id=b.backfill_run_id AND c.batch_id=p_batch);
    -- No DDS validation or watermark is manufactured for this cancelled attempt.
    PERFORM control.log_event(b.pipeline_name,'INFO','Verified no-op; downstream bypassed',p_batch,
        p_event_code=>'DDS_VERIFIED_SKIP');
END $$;

CREATE OR REPLACE FUNCTION control.validate_file(
    p_etl_file_id bigint,
    p_content_length bigint,
    p_source_file_sha256 char(64),
    p_schema_fingerprint char(64),
    p_schema_version varchar
)
RETURNS text
LANGUAGE plpgsql
AS $$
DECLARE
    v_file control.etl_file%ROWTYPE;
    v_pipeline_name varchar(100);
    v_source_name varchar(100);
    v_previous_sha256 char(64);
    v_action text;
    v_approved boolean;
    v_failed_staged boolean;
    v_file_version_id bigint;
BEGIN
    SELECT *
    INTO v_file
    FROM control.etl_file f
    WHERE f.etl_file_id = p_etl_file_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'File % does not exist', p_etl_file_id;
    END IF;

    IF v_file.file_status NOT IN ('DISCOVERED', 'DOWNLOADING') THEN
        RAISE EXCEPTION 'File % cannot be validated from status %',
            p_etl_file_id, v_file.file_status;
    END IF;

    SELECT b.pipeline_name, b.source_name
    INTO v_pipeline_name, v_source_name
    FROM control.etl_batch b
    WHERE b.batch_id = v_file.batch_id;

    IF p_content_length <= 0 THEN
        RAISE EXCEPTION 'Content length must be positive';
    END IF;

    IF p_source_file_sha256 !~ '^[0-9a-f]{64}$'
       OR p_schema_fingerprint !~ '^[0-9a-f]{64}$' THEN
        RAISE EXCEPTION 'SHA-256 and schema fingerprint must be lowercase 64-character hex';
    END IF;

    INSERT INTO control.source_file_version (
        source_file, source_url, source_year_month, source_file_sha256,
        schema_fingerprint, schema_version, source_last_modified, content_length
    )
    VALUES (
        v_file.source_file, v_file.source_url, v_file.source_year_month,
        p_source_file_sha256, p_schema_fingerprint, p_schema_version,
        v_file.source_last_modified, p_content_length
    )
    ON CONFLICT (source_file, source_file_sha256) DO UPDATE
    SET verified_at = clock_timestamp()
    WHERE source_file_version.source_year_month=EXCLUDED.source_year_month
      AND source_file_version.schema_fingerprint=EXCLUDED.schema_fingerprint
      AND source_file_version.schema_version=EXCLUDED.schema_version
      AND source_file_version.content_length=EXCLUDED.content_length
    RETURNING file_version_id INTO v_file_version_id;

    IF v_file_version_id IS NULL THEN
        RAISE EXCEPTION 'Immutable source identity metadata conflict';
    END IF;

    IF p_source_file_sha256 = (
        SELECT f.source_file_sha256 FROM control.etl_file f
        JOIN control.etl_batch b USING(batch_id)
        WHERE f.source_file=v_file.source_file AND b.pipeline_name=v_pipeline_name
          AND b.source_name=v_source_name AND f.file_status='STAGED' AND b.status='SUCCESS'
        ORDER BY b.ended_at DESC NULLS LAST,b.batch_id DESC LIMIT 1
    ) THEN
        v_action := 'SKIP_ALREADY_PROCESSED';
    ELSE
        SELECT f.source_file_sha256
        INTO v_previous_sha256
        FROM control.etl_file f
        JOIN control.etl_batch b ON b.batch_id = f.batch_id
        WHERE f.source_file = v_file.source_file
          AND b.pipeline_name = v_pipeline_name
          AND b.source_name = v_source_name
          AND f.source_file_sha256 IS NOT NULL
          AND f.source_file_sha256 <> p_source_file_sha256
          AND f.file_status = 'STAGED'
          AND b.status = 'SUCCESS'
        ORDER BY b.batch_id DESC
        LIMIT 1;

        SELECT EXISTS (
            SELECT 1
            FROM control.etl_file f
            JOIN control.etl_batch b ON b.batch_id = f.batch_id
            WHERE f.source_file = v_file.source_file
              AND b.pipeline_name = v_pipeline_name
              AND b.source_name = v_source_name
              AND f.source_file_sha256 = p_source_file_sha256
              AND f.approval_status = 'APPROVED'
              AND f.file_status = 'APPROVED_SOURCE_VERSION'
        )
        INTO v_approved;

        SELECT EXISTS (
            SELECT 1
            FROM control.etl_file f
            JOIN control.etl_batch b ON b.batch_id = f.batch_id
            WHERE f.source_file = v_file.source_file
              AND b.pipeline_name = v_pipeline_name
              AND b.source_name = v_source_name
              AND f.source_file_sha256 = p_source_file_sha256
              AND f.file_status = 'STAGED'
              AND b.status = 'FAILED'
        )
        INTO v_failed_staged;

        IF v_previous_sha256 IS NOT NULL AND NOT v_approved THEN
            v_action := 'STOP_SOURCE_VERSION_CHANGED';
        ELSIF v_failed_staged THEN
            v_action := 'REPROCESS_IDEMPOTENTLY';
        ELSE
            v_action := 'PROCESS';
        END IF;
    END IF;

    UPDATE control.etl_file f
    SET content_length = p_content_length,
        source_file_sha256 = p_source_file_sha256,
        schema_fingerprint = p_schema_fingerprint,
        schema_version = p_schema_version,
        file_version_id = v_file_version_id,
        validated_at = clock_timestamp(),
        previous_sha256 = CASE
            WHEN v_action = 'STOP_SOURCE_VERSION_CHANGED' THEN v_previous_sha256
            ELSE f.previous_sha256
        END,
        approval_status = CASE
            WHEN v_action = 'STOP_SOURCE_VERSION_CHANGED' THEN 'PENDING'
            ELSE f.approval_status
        END,
        file_status = CASE v_action
            WHEN 'SKIP_ALREADY_PROCESSED' THEN 'SKIPPED_ALREADY_PROCESSED'
            WHEN 'STOP_SOURCE_VERSION_CHANGED' THEN 'SOURCE_VERSION_CHANGED'
            ELSE 'VALIDATED'
        END
    WHERE f.etl_file_id = p_etl_file_id;

    UPDATE control.etl_batch
    SET files_validated = files_validated + 1,
        heartbeat_at = clock_timestamp()
    WHERE batch_id = v_file.batch_id;

    RETURN v_action;
END;
$$;

