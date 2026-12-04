[CmdletBinding()]
param(
    [switch]$SkipBuild
)

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location $projectRoot

if (-not (Test-Path -LiteralPath '.env' -PathType Leaf)) {
    throw 'Missing .env. Copy .env.example to .env and replace POSTGRES_PASSWORD before initialization.'
}
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw 'Docker CLI is unavailable. Install and start Docker Desktop first.'
}

docker info *> $null
if ($LASTEXITCODE -ne 0) {
    throw 'Docker Desktop is not running.'
}

& (Join-Path $PSScriptRoot 'build_database_bootstrap.ps1')
$bundle = Join-Path $projectRoot 'sql\bootstrap\000_full_database_bootstrap.sql'

$composeArguments = @('compose', 'up', '-d')
if (-not $SkipBuild) {
    $composeArguments += '--build'
}
& docker @composeArguments
if ($LASTEXITCODE -ne 0) {
    throw 'docker compose up failed.'
}

$deadline = (Get-Date).AddMinutes(3)
do {
    $health = docker inspect --format '{{.State.Health.Status}}' nyc_taxi_bi-postgres-1 2>$null
    if ($health -eq 'healthy') { break }
    Start-Sleep -Seconds 3
} while ((Get-Date) -lt $deadline)
if ($health -ne 'healthy') {
    docker compose logs --tail 100 postgres
    throw 'PostgreSQL did not become healthy within 3 minutes.'
}

$probeSql = @'
SELECT
  coalesce(to_regclass('stage.stage_storage_contract')::text, '') || '|' ||
  coalesce(to_regclass('control.etl_batch')::text, '');
'@
$probeOutput = @($probeSql | docker compose exec -T postgres sh -lc 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At')
if ($LASTEXITCODE -ne 0) {
    throw 'Unable to inspect the target database.'
}
$probeParts = (($probeOutput | Select-Object -Last 1).Trim() -split '\|', 2)
$contractRelation = $probeParts[0]
$controlRelation = $probeParts[1]
$databaseState = if ($contractRelation) { 'CONTRACT_PRESENT' } elseif ($controlRelation) { 'PARTIAL' } else { 'EMPTY' }

if ($databaseState -eq 'CONTRACT_PRESENT') {
    $storageSql = "SELECT storage_mode FROM stage.stage_storage_contract WHERE singleton;"
    $storageOutput = @($storageSql | docker compose exec -T postgres sh -lc 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At')
    if ($LASTEXITCODE -ne 0 -or ($storageOutput | Select-Object -Last 1).Trim() -ne 'slim-v2') {
        throw 'Database has a staging contract, but it is not the supported slim-v2 contract.'
    }
    $databaseState = 'READY'
}

if ($databaseState -eq 'PARTIAL') {
    throw 'Database is partially initialized. Do not layer a clean bootstrap over it; reset the project volume first.'
}
if ($databaseState -eq 'EMPTY') {
    Get-Content -Raw -LiteralPath $bundle |
        docker compose exec -T postgres sh -lc 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
    if ($LASTEXITCODE -ne 0) {
        throw 'Database bootstrap failed.'
    }
} else {
    Write-Host 'Database already has the slim-v2 clean-bootstrap marker; SQL bootstrap was not reapplied.'
}

$verifySql = @'
SELECT
  (SELECT storage_mode FROM stage.stage_storage_contract WHERE singleton) || '|' ||
  (SELECT watermark_version::text FROM control.etl_watermark
    WHERE pipeline_name='pl_taxi_master' AND source_name='yellow_taxi_tripdata') || '|' ||
  (SELECT count(*)::text FROM control.etl_batch) || '|' ||
  (SELECT count(*)::text FROM stage.yellow_taxi_trip_data);
'@
$verifyOutput = @($verifySql | docker compose exec -T postgres sh -lc 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At')
if ($LASTEXITCODE -ne 0 -or ($verifyOutput | Select-Object -Last 1).Trim() -ne 'slim-v2|0|0|0') {
    throw "Unexpected post-bootstrap state: $($verifyOutput -join ' ')"
}

docker compose ps
Write-Host ''
Write-Host 'Initialization complete: slim-v2 | watermark 0 | batches 0 | staging rows 0' -ForegroundColor Green
Write-Host 'Next in Mage: run pl_database_connection_test, then pl_reference_taxi_zone.'

