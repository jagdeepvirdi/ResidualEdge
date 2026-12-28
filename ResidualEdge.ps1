<#
.SYNOPSIS
    ResidualEdge stack lifecycle manager

.DESCRIPTION
    Manages SSE server, Vite frontend, and PostgreSQL Docker container.

    Services
      sse        Python/uvicorn SSE pub-sub          :8765
      frontend   Vite dev server                     :5178  (dev)
                 Vite preview (after prod build)      :4178  (prod)
      postgres   Docker container                     :5438  (skipped if Docker absent)

    PID files : .pids\<service>_<env>.pid
    Log files : .logs\<service>_<env>.log

.PARAMETER Env
    dev   Development mode (hot-reload, debug logging)
    prod  Production mode  (optimised build, multi-worker)

.PARAMETER Command
    start    Start all services
    stop     Stop all services
    restart  Stop then start all services
    status   Show running state, PIDs, and ports

.EXAMPLE
    .\ResidualEdge.ps1 dev  start
    .\ResidualEdge.ps1 prod start
    .\ResidualEdge.ps1 dev  status
    .\ResidualEdge.ps1 prod stop
#>

param(
    [Parameter(Mandatory, Position = 0)]
    [ValidateSet('dev', 'prod')]
    [string]$Env,

    [Parameter(Mandatory, Position = 1)]
    [ValidateSet('start', 'stop', 'restart', 'status')]
    [string]$Command
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Continue'

# ── Paths ─────────────────────────────────────────────────────────────────────
$Root        = $PSScriptRoot
$BackendDir  = Join-Path $Root 'backend'
$FrontendDir = Join-Path $Root 'frontend'
$PidsDir     = Join-Path $Root '.pids'
$LogsDir     = Join-Path $Root '.logs'

# ── Config ────────────────────────────────────────────────────────────────────
$SsePort         = 8765
$ViteDevPort     = 5178
$VitePreviewPort = 4178
$PostgresPort    = 5438
$PgContainer     = 'residualedge-postgres'
$PgImage         = 'postgres:16'
$PgDb            = 'residualedge'
$PgUser          = 'residualedge'
$PgPass          = 'residualedge'

# ── Console helpers ───────────────────────────────────────────────────────────
function Write-Banner([string]$Title) {
    Write-Host ""
    Write-Host "  ══ ResidualEdge · $($Title.ToUpper()) ══" -ForegroundColor White
    Write-Host ""
}
function Write-Step([string]$Msg) { Write-Host "  -> $Msg" -ForegroundColor Cyan }
function Write-Ok([string]$Msg)   { Write-Host "  + $Msg"  -ForegroundColor Green }
function Write-Fail([string]$Msg) { Write-Host "  x $Msg"  -ForegroundColor Red }
function Write-Warn([string]$Msg) { Write-Host "  ! $Msg"  -ForegroundColor Yellow }

$null = New-Item -ItemType Directory -Force -Path $PidsDir, $LogsDir

# ── PID helpers ───────────────────────────────────────────────────────────────
function Get-PidFile([string]$Name) { Join-Path $PidsDir "$Name.pid" }

function Save-PidVal([string]$Name, [int]$PidVal) {
    Set-Content -Path (Get-PidFile $Name) -Value $PidVal -NoNewline
}

function Read-PidVal([string]$Name) {
    $f = Get-PidFile $Name
    if (Test-Path $f) {
        $raw = (Get-Content $f -Raw).Trim()
        if ($raw -match '^\d+$') { return [int]$raw }
    }
    return $null
}

function Test-Running([string]$Name) {
    $p = Read-PidVal $Name
    if ($null -eq $p) { return $false }
    try {
        $proc = Get-Process -Id $p -ErrorAction Stop
        # Guard against PID reuse: the process must look like our service.
        # Accept cmd, node, python, uvicorn as valid service process names.
        $validNames = @('cmd', 'node', 'python', 'python3', 'uvicorn')
        if ($validNames -notcontains $proc.ProcessName) { return $false }
        $true
    } catch { $false }
}

function Stop-ProcessTree([int]$ParentPid) {
    try {
        $children = @(Get-CimInstance Win32_Process -Filter "ParentProcessId=$ParentPid" -ErrorAction SilentlyContinue)
        foreach ($c in $children) { Stop-ProcessTree -ParentPid $c.ProcessId }
        Stop-Process -Id $ParentPid -Force -ErrorAction SilentlyContinue
    } catch {}
}

function Remove-Service([string]$Name) {
    $p = Read-PidVal $Name
    if ($null -ne $p) { Stop-ProcessTree -ParentPid $p }
    $f = Get-PidFile $Name
    if (Test-Path $f) { Remove-Item $f -Force }
}

function Get-Uptime([int]$PidVal) {
    try {
        $elapsed = (Get-Date) - (Get-Process -Id $PidVal -ErrorAction Stop).StartTime
        '{0:D2}:{1:D2}:{2:D2}' -f [int]$elapsed.TotalHours, $elapsed.Minutes, $elapsed.Seconds
    } catch { '?' }
}

# ── Python detection ──────────────────────────────────────────────────────────
function Find-Python {
    $candidates = @(
        (Join-Path $BackendDir '.venv\Scripts\python.exe'),
        (Join-Path $BackendDir '.venv\bin\python')
    )
    foreach ($c in $candidates) { if (Test-Path $c) { return $c } }
    $found = Get-Command python -ErrorAction SilentlyContinue
    if ($found) { return $found.Source }
    throw "Python not found. Create a venv at backend\.venv or install Python."
}

# npm on Windows is a .cmd batch file; Start-Process can't run .cmd directly.
# Always launch via cmd.exe /c so Windows resolves the script correctly.
function Start-Npm {
    param(
        [string[]]$NpmArgs,
        [string]$WorkDir,
        [string]$LogOut,
        [string]$LogErr,
        [switch]$Wait
    )
    $cmdArgs = @('/c', 'npm') + $NpmArgs
    $sp = @{
        FilePath               = 'cmd.exe'
        ArgumentList           = $cmdArgs
        WorkingDirectory       = $WorkDir
        RedirectStandardOutput = $LogOut
        RedirectStandardError  = $LogErr
        WindowStyle            = 'Hidden'
        PassThru               = $true
    }
    if ($Wait) { $sp['Wait'] = $true }
    return Start-Process @sp
}

# ── SSE server ────────────────────────────────────────────────────────────────
function Start-SseServer([string]$Env) {
    $key = "sse_$Env"

    if (Test-Running $key) {
        Write-Warn "SSE server already running (pid=$(Read-PidVal $key))"
        return
    }
    # Clear stale PID file
    $f = Get-PidFile $key; if (Test-Path $f) { Remove-Item $f -Force }

    $py     = Find-Python
    $logOut = Join-Path $LogsDir "sse_$Env.log"
    $logErr = Join-Path $LogsDir "sse_${Env}_err.log"

    $uvArgs = @('-m', 'uvicorn', 'sse_server:app', '--host', '127.0.0.1', '--port', $SsePort)
    if ($Env -eq 'dev') {
        $uvArgs += @('--reload', '--log-level', 'debug')
    } else {
        $uvArgs += @('--workers', '2', '--log-level', 'info')
    }

    Write-Step "Starting SSE server [$Env] -> :$SsePort"
    $proc = Start-Process -FilePath $py -ArgumentList $uvArgs `
        -WorkingDirectory $BackendDir `
        -RedirectStandardOutput $logOut `
        -RedirectStandardError  $logErr `
        -WindowStyle Hidden -PassThru

    Save-PidVal $key $proc.Id
    Start-Sleep -Milliseconds 900

    if (Test-Running $key) {
        Write-Ok "SSE server started  pid=$($proc.Id)  log=$(Split-Path $logOut -Leaf)"
    } else {
        Write-Fail "SSE server failed to start -- check $logOut"
    }
}

function Stop-SseServer([string]$Env) {
    $key = "sse_$Env"
    if (Test-Running $key) {
        Write-Step "Stopping SSE server [$Env]"
        Remove-Service $key
        Write-Ok "SSE server stopped"
    } else {
        Write-Warn "SSE server [$Env] not running"
    }
}

# ── Frontend ──────────────────────────────────────────────────────────────────
function Start-Frontend([string]$Env) {
    $key = "frontend_$Env"

    if (Test-Running $key) {
        Write-Warn "Frontend already running (pid=$(Read-PidVal $key))"
        return
    }
    $f = Get-PidFile $key; if (Test-Path $f) { Remove-Item $f -Force }

    $logOut = Join-Path $LogsDir "frontend_$Env.log"
    $logErr = Join-Path $LogsDir "frontend_${Env}_err.log"

    if ($Env -eq 'prod') {
        Write-Step "Building frontend for production..."
        $build = Start-Npm -NpmArgs @('run','build') -WorkDir $FrontendDir `
            -LogOut $logOut -LogErr $logErr -Wait
        if ($build.ExitCode -ne 0) {
            Write-Fail "npm run build failed (exit $($build.ExitCode)) -- check $logOut"
            return
        }
        Write-Ok "Build complete"
        Write-Step "Starting Vite preview [prod] -> :$VitePreviewPort"
        $proc = Start-Npm -NpmArgs @('run','preview') -WorkDir $FrontendDir `
            -LogOut $logOut -LogErr $logErr
    } else {
        Write-Step "Starting Vite dev server [dev] -> :$ViteDevPort"
        $proc = Start-Npm -NpmArgs @('run','dev') -WorkDir $FrontendDir `
            -LogOut $logOut -LogErr $logErr
    }

    Save-PidVal $key $proc.Id
    Start-Sleep -Milliseconds 1500

    if (Test-Running $key) {
        Write-Ok "Frontend started  pid=$($proc.Id)  log=$(Split-Path $logOut -Leaf)"
    } else {
        Write-Fail "Frontend failed to start -- check $logOut"
    }
}

function Stop-Frontend([string]$Env) {
    $key = "frontend_$Env"
    if (Test-Running $key) {
        Write-Step "Stopping frontend [$Env]"
        Remove-Service $key
        Write-Ok "Frontend stopped"
    } else {
        Write-Warn "Frontend [$Env] not running"
    }
}

# ── PostgreSQL (Docker) ───────────────────────────────────────────────────────
function Test-DockerAvailable {
    try { docker info 2>$null | Out-Null; $true } catch { $false }
}

function Test-PostgresRunning {
    try { (docker ps --format '{{.Names}}' 2>$null) -contains $PgContainer } catch { $false }
}

function Test-PostgresExists {
    try { (docker ps -a --format '{{.Names}}' 2>$null) -contains $PgContainer } catch { $false }
}

function Start-Postgres {
    if (-not (Test-DockerAvailable)) { Write-Warn "Docker unavailable -- skipping PostgreSQL"; return }
    if (Test-PostgresRunning)        { Write-Warn "PostgreSQL already running (container=$PgContainer)"; return }

    Write-Step "Starting PostgreSQL -> :$PostgresPort"
    if (Test-PostgresExists) {
        docker start $PgContainer | Out-Null
    } else {
        docker run -d `
            --name $PgContainer `
            -p "${PostgresPort}:5432" `
            -e POSTGRES_DB=$PgDb `
            -e POSTGRES_USER=$PgUser `
            -e POSTGRES_PASSWORD=$PgPass `
            $PgImage | Out-Null
    }
    Start-Sleep -Seconds 2
    if (Test-PostgresRunning) { Write-Ok "PostgreSQL started  container=$PgContainer" }
    else                      { Write-Fail "PostgreSQL failed to start" }
}

function Stop-Postgres {
    if (-not (Test-DockerAvailable)) { Write-Warn "Docker unavailable -- skipping PostgreSQL"; return }
    if (Test-PostgresRunning) {
        Write-Step "Stopping PostgreSQL"
        docker stop $PgContainer | Out-Null
        Write-Ok "PostgreSQL stopped"
    } else {
        Write-Warn "PostgreSQL not running"
    }
}

# ── Status ────────────────────────────────────────────────────────────────────
function Write-SvcLine([string]$Label, [string]$Key, [int]$Port) {
    if (Test-Running $Key) {
        $p  = Read-PidVal $Key
        $up = Get-Uptime  $p
        Write-Host ("  {0} {1,-24} pid={2,-7} :{3,-6} uptime={4}" -f '+', $Label, $p, $Port, $up) -ForegroundColor Green
    } else {
        Write-Host ("  {0} {1,-24} not running" -f 'o', $Label) -ForegroundColor DarkGray
    }
}

function Show-Status([string]$Env) {
    Write-Banner "Status · $Env"

    Write-SvcLine "SSE Server" "sse_$Env" $SsePort

    if ($Env -eq 'dev') {
        Write-SvcLine "Frontend (dev)"     "frontend_$Env" $ViteDevPort
    } else {
        Write-SvcLine "Frontend (preview)" "frontend_$Env" $VitePreviewPort
    }

    if (Test-DockerAvailable) {
        if (Test-PostgresRunning) {
            Write-Host ("  {0} {1,-24} container={2}  :{3}" -f '+', 'PostgreSQL', $PgContainer, $PostgresPort) -ForegroundColor Green
        } else {
            Write-Host ("  {0} {1,-24} not running" -f 'o', 'PostgreSQL') -ForegroundColor DarkGray
        }
    } else {
        Write-Host ("  {0} {1,-24} Docker unavailable" -f '-', 'PostgreSQL') -ForegroundColor Yellow
    }

    Write-Host ""
    Write-Host "  Logs -> .logs\sse_$Env.log   .logs\frontend_$Env.log" -ForegroundColor DarkGray
    Write-Host ""
}

# ── Commands ──────────────────────────────────────────────────────────────────
function Invoke-Start([string]$Env) {
    Write-Banner "Start · $Env"
    Start-Postgres
    Start-SseServer  $Env
    Start-Frontend   $Env
    Show-Status      $Env
}

function Invoke-Stop([string]$Env) {
    Write-Banner "Stop · $Env"
    Stop-SseServer  $Env
    Stop-Frontend   $Env
    Stop-Postgres
    Write-Host ""
}

function Invoke-Restart([string]$Env) {
    Write-Banner "Restart · $Env"
    Stop-SseServer  $Env
    Stop-Frontend   $Env
    Start-Sleep -Milliseconds 600
    Start-Postgres
    Start-SseServer  $Env
    Start-Frontend   $Env
    Show-Status      $Env
}

# ── Dispatch ──────────────────────────────────────────────────────────────────
switch ($Command) {
    'start'   { Invoke-Start   $Env }
    'stop'    { Invoke-Stop    $Env }
    'restart' { Invoke-Restart $Env }
    'status'  { Show-Status    $Env }
}
