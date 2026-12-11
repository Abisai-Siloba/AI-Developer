$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$scriptPath = Join-Path $PSScriptRoot "wk5_day5_project_automation_tool.py"
$messagesPath = Join-Path $PSScriptRoot "sms_messages.json"
$venvPython = Join-Path $projectRoot ".venv\Scripts\python.exe"


if (Test-Path $venvPython) {
    $pythonPath = $venvPython
} else {
    $pythonPath = (Get-Command python -ErrorAction Stop).Source
}

& $pythonPath $scriptPath --check
if ($LASTEXITCODE -ne 0) {
    throw "SMS configuration check failed; scheduled tasks were not created."
}

$configuration = Get-Content -LiteralPath $messagesPath -Raw | ConvertFrom-Json -ErrorAction Stop
if ($configuration.timezone -ne "Africa/Nairobi") {
    throw "Timezone in $messagesPath must be Africa/Nairobi."
}
if ([TimeZoneInfo]::Local.Id -ne "E. Africa Standard Time") {
    throw "Set the Windows time zone to East Africa Time before installing local SMS tasks."
}

$tasks = @(
    @{
        Name = "Chama Weekly Meeting SMS"
        Argument = "--meeting"
        Schedule = $configuration.meeting
    },
    @{
        Name = "Chama Monthly Contribution SMS"
        Argument = "--contribution"
        Schedule = $configuration.contribution
    }
)

foreach ($task in $tasks) {
    try {
        $at = [DateTime]::ParseExact(
            [string]$task.Schedule.time,
            "HH:mm",
            [Globalization.CultureInfo]::InvariantCulture
        )
    } catch {
        throw "Invalid time for $($task.Name) in $messagesPath; use 24-hour HH:mm format."
    }

    switch ([string]$task.Schedule.frequency) {
        "weekly" {
            $daysOfWeek = @($task.Schedule.daysOfWeek)
            if ($daysOfWeek.Count -eq 0) {
                throw "Schedule for $($task.Name) must include at least one dayOfWeek."
            }
            $parsedDays = @()
            foreach ($day in $daysOfWeek) {
                try {
                    $parsedDay = [System.Enum]::Parse(
                        [System.DayOfWeek],
                        [string]$day,
                        $true
                    )
                } catch {
                    throw "Invalid day '$day' for $($task.Name) in $messagesPath."
                }
                if (-not [System.Enum]::IsDefined([System.DayOfWeek], $parsedDay)) {
                    throw "Invalid day '$day' for $($task.Name) in $messagesPath."
                }
                $parsedDays += $parsedDay
            }
            $dayElements = (
                $parsedDays | ForEach-Object { "<$($_.ToString()) />" }
            ) -join ""
            $triggerXml = @"
<CalendarTrigger>
  <StartBoundary>$((Get-Date).Date.Add($at.TimeOfDay).ToString("yyyy-MM-ddTHH:mm:ss"))</StartBoundary>
  <Enabled>true</Enabled>
  <ScheduleByWeek>
    <DaysOfWeek>$dayElements</DaysOfWeek>
    <WeeksInterval>1</WeeksInterval>
  </ScheduleByWeek>
</CalendarTrigger>
"@
        }
        "monthly" {
            $daysOfMonth = @($task.Schedule.daysOfMonth)
            if ($daysOfMonth.Count -eq 0) {
                throw "Schedule for $($task.Name) must include at least one dayOfMonth."
            }
            foreach ($day in $daysOfMonth) {
                if ($day -notmatch '^\d+$' -or [int]$day -lt 1 -or [int]$day -gt 31) {
                    throw "Invalid dayOfMonth '$day' for $($task.Name) in $messagesPath; use a value from 1 to 31."
                }
            }
            $dayElements = (
                $daysOfMonth | ForEach-Object { "<Day>$([int]$_)</Day>" }
            ) -join ""
            $monthElements = @(
                "January", "February", "March", "April", "May", "June",
                "July", "August", "September", "October", "November", "December"
            ) | ForEach-Object { "<$_ />" }
            $triggerXml = @"
<CalendarTrigger>
  <StartBoundary>$((Get-Date).Date.Add($at.TimeOfDay).ToString("yyyy-MM-ddTHH:mm:ss"))</StartBoundary>
  <Enabled>true</Enabled>
  <ScheduleByMonth>
    <DaysOfMonth>$dayElements</DaysOfMonth>
    <Months>$($monthElements -join "")</Months>
  </ScheduleByMonth>
</CalendarTrigger>
"@
        }
        default {
            throw "Unsupported frequency '$($task.Schedule.frequency)' for $($task.Name) in $messagesPath; use weekly or monthly."
        }
    }
    $task.TriggerXml = $triggerXml
}

$userId = [Security.SecurityElement]::Escape(
    [Security.Principal.WindowsIdentity]::GetCurrent().Name
)
$escapedPythonPath = [Security.SecurityElement]::Escape($pythonPath)
$escapedScriptPath = [Security.SecurityElement]::Escape($scriptPath)
$escapedProjectRoot = [Security.SecurityElement]::Escape($projectRoot)

foreach ($task in $tasks) {
    $arguments = [Security.SecurityElement]::Escape(
        ('"{0}" {1}' -f $scriptPath, $task.Argument)
    )
    $taskXml = @"
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>Sends chama member reminders using Africa's Talking.</Description>
  </RegistrationInfo>
  <Triggers>
    $($task.TriggerXml)
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>$userId</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <StartWhenAvailable>true</StartWhenAvailable>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>$escapedPythonPath</Command>
      <Arguments>$arguments</Arguments>
      <WorkingDirectory>$escapedProjectRoot</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"@
    Register-ScheduledTask `
        -TaskName $task.Name `
        -Xml $taskXml `
        -Force | Out-Null
}

Write-Host "Created or updated both chama SMS reminder tasks."
