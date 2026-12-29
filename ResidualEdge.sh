#!/usr/bin/env bash
# =============================================================================
# ResidualEdge.sh — Stack lifecycle manager  (Git Bash / WSL / macOS)
# =============================================================================
# Usage:  ./ResidualEdge.sh <dev|prod> <start|stop|restart|status>
#
# Services
#   sse        Python/uvicorn SSE pub-sub          :8765
#   frontend   Vite dev server                     :5178  (dev)
#              Vite preview (after prod build)      :4178  (prod)
#   postgres   Docker container                     :5438  (skipped if Docker absent)
#
# PID files : .pids/<service>_<env>.pid
# Log files : .logs/<service>_<env>.log
# =============================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$SCRIPT_DIR/backend"
FRONTEND_DIR="$SCRIPT_DIR/frontend"
PIDS_DIR="$SCRIPT_DIR/.pids"
LOGS_DIR="$SCRIPT_DIR/.logs"

SSE_PORT=8765
VITE_DEV_PORT=5178
VITE_PREVIEW_PORT=4178
POSTGRES_PORT=5438
PG_CONTAINER="residualedge-postgres"
PG_IMAGE="postgres:16"
PG_DB="residualedge"
PG_USER="residualedge"
PG_PASS="residualedge"

# ── Colours ───────────────────────────────────────────────────────────────────
if [ -t 1 ]; then
  RED='\033[0;31m' GRN='\033[0;32m' YLW='\033[1;33m'
  CYN='\033[0;36m' BLD='\033[1m'    DIM='\033[2m'    NC='\033[0m'
else
  RED='' GRN='' YLW='' CYN='' BLD='' DIM='' NC=''
fi

banner() { printf "\n${BLD}  ══ ResidualEdge · %s ══${NC}\n\n" "$(echo "$1" | tr '[:lower:]' '[:upper:]')"; }
step()   { printf "  ${CYN}→${NC} %s\n" "$*"; }
ok()     { printf "  ${GRN}✓${NC} %s\n" "$*"; }
fail()   { printf "  ${RED}✗${NC} %s\n" "$*"; }
warn()   { printf "  ${YLW}⚠${NC} %s\n" "$*"; }

mkdir -p "$PIDS_DIR" "$LOGS_DIR"

# ── Usage ─────────────────────────────────────────────────────────────────────
usage() {
  echo "Usage: $(basename "$0") <dev|prod> <start|stop|restart|status>"
  echo ""
  echo "  dev  start     Start all services in dev mode (hot-reload)"
  echo "  prod start     Build frontend then start in production mode"
  echo "  dev  stop      Stop dev services"
  echo "  dev  restart   Stop then start dev services"
  echo "  dev  status    Show running state, PIDs, and ports"
  echo ""
  exit 1
}

# ── PID helpers ───────────────────────────────────────────────────────────────
pid_file()  { echo "$PIDS_DIR/${1}.pid"; }
save_pid()  { echo "$2" > "$(pid_file "$1")"; }
read_pid()  { local f; f="$(pid_file "$1")"; [ -f "$f" ] && cat "$f" || echo ""; }

is_running() {
  local pid; pid="$(read_pid "$1")"
  [ -n "$pid" ] || return 1
  kill -0 "$pid" 2>/dev/null || return 1
  # Guard against PID reuse: confirm the process is one of our expected services.
  local name; name="$(ps -o comm= -p "$pid" 2>/dev/null || true)"
  case "$name" in
    cmd|node|python|python3|uvicorn|npm) return 0 ;;
    *) return 1 ;;
  esac
}

kill_service() {
  local name=$1
  local pid; pid="$(read_pid "$name")"
  if [ -n "$pid" ]; then
    kill "$pid" 2>/dev/null || true
    sleep 0.5
    # Force kill if still alive after SIGTERM
    kill -0 "$pid" 2>/dev/null && kill -9 "$pid" 2>/dev/null || true
    rm -f "$(pid_file "$name")"
  fi
}

get_uptime() {
  # Works on Linux and macOS/Git Bash
  ps -o etime= -p "$1" 2>/dev/null | tr -d ' ' || echo "?"
}

# ── Python / venv ─────────────────────────────────────────────────────────────
find_python() {
  local win_venv="$BACKEND_DIR/.venv/Scripts/python"
  local win_exe="$BACKEND_DIR/.venv/Scripts/python.exe"
  local unix_venv="$BACKEND_DIR/.venv/bin/python"
  if   [ -f "$win_venv" ];  then echo "$win_venv"
  elif [ -f "$win_exe" ];   then echo "$win_exe"
  elif [ -f "$unix_venv" ]; then echo "$unix_venv"
  else command -v python3 2>/dev/null || command -v python
  fi
}

# ── SSE server ────────────────────────────────────────────────────────────────
sse_start() {
  local env=$1 key="sse_${1}"

  if is_running "$key"; then
    warn "SSE server already running (pid=$(read_pid "$key"))"; return
  fi
  rm -f "$(pid_file "$key")"   # clear any stale PID

  local py; py="$(find_python)"
  local log="$LOGS_DIR/sse_${env}.log"
  local extra_args=""
  if [ "$env" = "dev" ]; then
    extra_args="--reload --log-level debug"
  else
    extra_args="--workers 2 --log-level info"
  fi

  step "Starting SSE server [$env] → :$SSE_PORT"
  # shellcheck disable=SC2086
  (cd "$BACKEND_DIR" && nohup "$py" -m uvicorn sse_server:app \
    --host 127.0.0.1 --port "$SSE_PORT" $extra_args \
    >> "$log" 2>&1 &
   echo $! > "$(pid_file "$key")")

  sleep 0.8
  if is_running "$key"; then
    ok "SSE server started  pid=$(read_pid "$key")  log=$(basename "$log")"
  else
    fail "SSE server failed to start — check $log"
  fi
}

sse_stop() {
  local key="sse_${1}"
  if is_running "$key"; then
    step "Stopping SSE server [$1]"
    kill_service "$key"
    ok "SSE server stopped"
  else
    warn "SSE server [$1] not running"
  fi
}

# ── Frontend ──────────────────────────────────────────────────────────────────
frontend_start() {
  local env=$1 key="frontend_${1}"

  if is_running "$key"; then
    warn "Frontend already running (pid=$(read_pid "$key"))"; return
  fi
  rm -f "$(pid_file "$key")"

  local log="$LOGS_DIR/frontend_${env}.log"
  local pid

  if [ "$env" = "prod" ]; then
    step "Building frontend for production…"
    if ! (cd "$FRONTEND_DIR" && npm run build >> "$log" 2>&1); then
      fail "npm run build failed — check $log"; return 1
    fi
    ok "Build complete"
    step "Starting Vite preview [prod] → :$VITE_PREVIEW_PORT"
    (cd "$FRONTEND_DIR" && nohup npm run preview >> "$log" 2>&1 &
     echo $! > "$(pid_file "$key")")
  else
    step "Starting Vite dev server [dev] → :$VITE_DEV_PORT"
    (cd "$FRONTEND_DIR" && nohup npm run dev >> "$log" 2>&1 &
     echo $! > "$(pid_file "$key")")
  fi

  sleep 1.5
  if is_running "$key"; then
    ok "Frontend started  pid=$(read_pid "$key")  log=$(basename "$log")"
  else
    fail "Frontend failed — check $log"
  fi
}

frontend_stop() {
  local key="frontend_${1}"
  if is_running "$key"; then
    step "Stopping frontend [$1]"
    kill_service "$key"
    ok "Frontend stopped"
  else
    warn "Frontend [$1] not running"
  fi
}

# ── PostgreSQL (Docker) ───────────────────────────────────────────────────────
docker_available()    { command -v docker &>/dev/null && docker info &>/dev/null 2>&1; }
postgres_running()    { docker ps   --format '{{.Names}}' 2>/dev/null | grep -qx "$PG_CONTAINER"; }
postgres_exists()     { docker ps -a --format '{{.Names}}' 2>/dev/null | grep -qx "$PG_CONTAINER"; }

postgres_start() {
  if ! docker_available; then warn "Docker unavailable — skipping PostgreSQL"; return; fi
  if postgres_running;   then warn "PostgreSQL already running (container=$PG_CONTAINER)"; return; fi

  step "Starting PostgreSQL → :$POSTGRES_PORT"
  if postgres_exists; then
    docker start "$PG_CONTAINER" > /dev/null
  else
    docker run -d \
      --name "$PG_CONTAINER" \
      -p "${POSTGRES_PORT}:5432" \
      -e POSTGRES_DB="$PG_DB" \
      -e POSTGRES_USER="$PG_USER" \
      -e POSTGRES_PASSWORD="$PG_PASS" \
      "$PG_IMAGE" > /dev/null
  fi
  sleep 2
  postgres_running && ok "PostgreSQL started  container=$PG_CONTAINER" \
                   || fail "PostgreSQL failed to start"
}

postgres_stop() {
  if ! docker_available;  then warn "Docker unavailable — skipping PostgreSQL"; return; fi
  if postgres_running; then
    step "Stopping PostgreSQL"
    docker stop "$PG_CONTAINER" > /dev/null
    ok "PostgreSQL stopped"
  else
    warn "PostgreSQL not running"
  fi
}

# ── Status ────────────────────────────────────────────────────────────────────
svc_line() {
  local label=$1 key=$2 port=$3
  if is_running "$key"; then
    local pid; pid="$(read_pid "$key")"
    printf "  ${GRN}●${NC} %-24s pid=%-7s :%-6s uptime=%s\n" \
      "$label" "$pid" "$port" "$(get_uptime "$pid")"
  else
    printf "  ${RED}○${NC} %-24s ${DIM}not running${NC}\n" "$label"
  fi
}

show_status() {
  local env=$1
  banner "status · $env"

  svc_line "SSE Server" "sse_${env}" "$SSE_PORT"

  if [ "$env" = "dev" ]; then
    svc_line "Frontend (dev)"     "frontend_${env}" "$VITE_DEV_PORT"
  else
    svc_line "Frontend (preview)" "frontend_${env}" "$VITE_PREVIEW_PORT"
  fi

  if docker_available; then
    if postgres_running; then
      printf "  ${GRN}●${NC} %-24s container=%s  :%s\n" "PostgreSQL" "$PG_CONTAINER" "$POSTGRES_PORT"
    else
      printf "  ${RED}○${NC} %-24s ${DIM}not running${NC}\n" "PostgreSQL"
    fi
  else
    printf "  ${YLW}—${NC} %-24s ${DIM}Docker unavailable${NC}\n" "PostgreSQL"
  fi

  printf "\n  ${DIM}Logs → .logs/sse_%s.log   .logs/frontend_%s.log${NC}\n\n" "$env" "$env"
}

# ── Commands ──────────────────────────────────────────────────────────────────
cmd_start() {
  banner "start · $1"
  postgres_start
  sse_start     "$1"
  frontend_start "$1"
  show_status   "$1"
}

cmd_stop() {
  banner "stop · $1"
  sse_stop      "$1"
  frontend_stop "$1"
  postgres_stop
  echo ""
}

cmd_restart() {
  banner "restart · $1"
  sse_stop      "$1"
  frontend_stop "$1"
  sleep 0.5
  postgres_start
  sse_start      "$1"
  frontend_start "$1"
  show_status    "$1"
}

cmd_status() { show_status "$1"; }

# ── Entry point ───────────────────────────────────────────────────────────────
ENV="${1:-}"
CMD="${2:-}"

case "$ENV" in dev|prod)              ;; *) usage ;; esac
case "$CMD"  in start|stop|restart|status) ;; *) usage ;; esac

"cmd_${CMD}" "$ENV"
