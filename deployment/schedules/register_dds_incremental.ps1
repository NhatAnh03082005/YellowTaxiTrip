[CmdletBinding()]
param(
    [Parameter(Mandatory)] [long]$ExpectedPeakBytes,
    [datetime]$FirstRun = (Get-Date -Day 1 -Hour 7 -Minute 0 -Second 0).AddMonths(1)
)

$ErrorActionPreference = 'Stop'
if ($ExpectedPeakBytes -le 0) { throw 'A positive per-month disk forecast is required.' }
if ($FirstRun.Day -ne 1 -or $FirstRun -le (Get-Date)) {
    throw 'FirstRun must be in the future on the first day of a month.'
}

$taskName = 'NYC Yellow Taxi - DDS Incremental'
$entry = Join-Path $PSScriptRoot 'run_dds_incremental.py'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$python = (Resolve-Path -LiteralPath (Join-Path $root '.venv\Scripts\pythonw.exe')).Path
$arguments = '"{0}" --expected-peak-bytes {1}' -f $entry, $ExpectedPeakBytes

$xmlUser = [Security.SecurityElement]::Escape($user)
$xmlPython = [Security.SecurityElement]::Escape($python)
$xmlArguments = [Security.SecurityElement]::Escape($arguments)
$xmlRoot = [Security.SecurityElement]::Escape($root)
$start = $FirstRun.ToString('yyyy-MM-ddTHH:mm:ss')
$xml = @"
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Load newly validated NYC Yellow Taxi catalog months into DDS.</Description></RegistrationInfo>
  <Triggers><CalendarTrigger>
    <StartBoundary>$start</StartBoundary>
    <ScheduleByMonth><DaysOfMonth><Day>1</Day></DaysOfMonth><Months>
      <January/><February/><March/><April/><May/><June/><July/><August/><September/><October/><November/><December/>
    </Months></ScheduleByMonth>
  </CalendarTrigger></Triggers>
  <Principals><Principal id="TaxiUser"><UserId>$xmlUser</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <ExecutionTimeLimit>PT8H</ExecutionTimeLimit>
  </Settings>
  <Actions Context="TaxiUser"><Exec><Command>$xmlPython</Command><Arguments>$xmlArguments</Arguments><WorkingDirectory>$xmlRoot</WorkingDirectory></Exec></Actions>
</Task>
"@

Register-ScheduledTask -TaskName $taskName -Xml $xml -Force | Out-Null
Get-ScheduledTaskInfo -TaskName $taskName
