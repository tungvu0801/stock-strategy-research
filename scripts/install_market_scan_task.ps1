<#
install_market_scan_task.ps1 - Train 2 (T2_API_CONTRACT r1, section 2.5, T-A).

Registers ONE scheduled task for the current user that runs the scan producer once on each weekday after
the market close:  python -m scan_automation.save --store <StorePath>
The producer writes only scan_<as_of>.json and automation_status.json into data/market_scans/.

This script is never run by a session or by the application. The owner runs it by hand after acceptance.
It needs no elevation and downloads nothing.

-At is the machine's LOCAL time. The default 5:30PM is for a machine in Pacific time, where it is 20:30 New York
time. The run must start after 20:00 New York time, because the day's daily bar is complete only then
(tests/test_market_scan_75.py R06). On a machine in another time zone, pass -At with a local time after 20:00
New York time.
#>
param(
    [Parameter(Mandatory = $true)][string]$RepoRoot,
    [Parameter(Mandatory = $true)][string]$PythonExe,
    [Parameter(Mandatory = $true)][string]$StorePath,
    [string]$TaskName = 'StockAgentMarketScan',
    [string]$At = '5:30PM'
)
$ErrorActionPreference = 'Stop'

$arguments = '-m scan_automation.save --store "' + $StorePath + '" --interval-minutes 1440 --schedule WEEKDAYS_AFTER_CLOSE'
$action = New-ScheduledTaskAction -Execute $PythonExe -Argument $arguments -WorkingDirectory $RepoRoot
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday, Tuesday, Wednesday, Thursday, Friday -At $At
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 30)

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings `
    -Description 'Train 2 market scan producer (research candidates only; no order path).'
