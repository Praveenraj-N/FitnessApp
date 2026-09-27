# Start/stop local development services (portable PostgreSQL + Mailpit).
# Usage: .\scripts\dev-services.ps1 start|stop|status
# Tools live outside the repo; override the location with $env:FITTRACK_TOOLS.
param([ValidateSet('start', 'stop', 'status')][string]$Action = 'status')

$tools = if ($env:FITTRACK_TOOLS) { $env:FITTRACK_TOOLS } else { 'P:\dev-tools' }
$pgCtl = Join-Path $tools 'pgsql\bin\pg_ctl.exe'
$pgData = Join-Path $tools 'pgdata'
$mailpit = Join-Path $tools 'mailpit\mailpit.exe'

switch ($Action) {
    'start' {
        & $pgCtl -D $pgData status *> $null
        if ($LASTEXITCODE -eq 0) { Write-Output 'PostgreSQL already running' }
        else { & $pgCtl -D $pgData -l (Join-Path $pgData 'server.log') start -w }
        if (-not (Get-Process mailpit -ErrorAction SilentlyContinue)) {
            # SMTP on :1025, web inbox on http://localhost:8025
            Start-Process -FilePath $mailpit -WindowStyle Hidden
            Write-Output 'Mailpit started (inbox: http://localhost:8025)'
        }
    }
    'stop' {
        & $pgCtl -D $pgData stop -m fast
        Get-Process mailpit -ErrorAction SilentlyContinue | Stop-Process
        Write-Output 'Mailpit stopped'
    }
    'status' {
        & $pgCtl -D $pgData status
        if (Get-Process mailpit -ErrorAction SilentlyContinue) { 'Mailpit: running' } else { 'Mailpit: stopped' }
    }
}
