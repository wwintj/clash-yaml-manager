#!/usr/bin/env bash
# Sourced only by the root-run deployment scripts. Never source .env.
SERVICE_USER="clashyaml"
SERVICE_GROUP="clashyaml"
ACCOUNT_MARKER="${INSTALL_DIR}/.service-account"
REFRESH_SERVICE_NAME="${SERVICE_NAME}-refresh"
REFRESH_SERVICE_FILE="${SERVICE_FILE%.service}-refresh.service"
REFRESH_TIMER_FILE="${SERVICE_FILE%.service}-refresh.timer"
HEALTH_SERVICE_NAME="${SERVICE_NAME}-health"
HEALTH_SERVICE_FILE="${SERVICE_FILE%.service}-health.service"
HEALTH_TIMER_FILE="${SERVICE_FILE%.service}-health.timer"
CLI_BIN_DIR="${CLASH_CLI_BIN_DIR:-/usr/local/bin}"
CLI_SHORTCUT_PATH="${CLI_BIN_DIR}/cym"

install_cli_shortcut() {
  # Only touch /usr/local/bin when running as real root (or an explicit test bin dir).
  if [[ "${CLI_BIN_DIR}" == "/usr/local/bin" && "${EUID}" -ne 0 ]]; then
    return 0
  fi
  if [[ -f "${INSTALL_DIR}/remote-manage.sh" && -d "${CLI_BIN_DIR}" && -w "${CLI_BIN_DIR}" ]]; then
    cat > "${CLI_SHORTCUT_PATH}" <<EOF
#!/usr/bin/env bash
exec bash "${INSTALL_DIR}/remote-manage.sh" "\$@"
EOF
    chmod 755 "${CLI_SHORTCUT_PATH}"
  fi
}

remove_cli_shortcut() {
  if [[ "${CLI_BIN_DIR}" == "/usr/local/bin" && "${EUID}" -ne 0 ]]; then
    return 0
  fi
  if [[ -f "${CLI_SHORTCUT_PATH}" && ! -L "${CLI_SHORTCUT_PATH}" ]] && grep -Fq "remote-manage.sh" "${CLI_SHORTCUT_PATH}" 2>/dev/null; then
    rm -f "${CLI_SHORTCUT_PATH}"
  fi
}

python_is_supported() {
  local bin="$1"
  "${bin}" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1
}

python_version_string() {
  local bin="$1"
  "${bin}" -c 'import sys; print(".".join(map(str, sys.version_info[:3])))' 2>/dev/null || echo "unknown"
}

select_venv_python() {
  local candidate resolved current_ver opt_py
  if [[ -n "${CLASH_PYTHON:-}" ]]; then
    if [[ ! -x "${CLASH_PYTHON}" ]] && ! command -v "${CLASH_PYTHON}" >/dev/null 2>&1; then
      echo "错误：CLASH_PYTHON 指向的解释器不存在或不可执行：${CLASH_PYTHON}" >&2
      return 1
    fi
    if ! python_is_supported "${CLASH_PYTHON}"; then
      current_ver="$(python_version_string "${CLASH_PYTHON}")"
      echo "错误：CLASH_PYTHON 版本为 Python ${current_ver}，本项目需要 Python >= 3.10。" >&2
      return 1
    fi
    resolved="$(readlink -f "$(command -v "${CLASH_PYTHON}" 2>/dev/null || printf '%s' "${CLASH_PYTHON}")" 2>/dev/null || printf '%s' "${CLASH_PYTHON}")"
    case "${resolved}" in
      /root|/root/*)
        echo "错误：${resolved} 位于 /root 目录下，服务用户 ${SERVICE_USER} 无法访问；请安装到公共可读目录（如 /opt/python）后再重试。" >&2
        return 1
        ;;
    esac
    printf '%s\n' "${CLASH_PYTHON}"
    return 0
  fi

  local -a candidates=(python3 python3.13 python3.12 python3.11 python3.10)
  shopt -s nullglob
  for opt_py in /opt/python/cpython-3.13*/bin/python3 /opt/python/cpython-3.12*/bin/python3 /opt/python/cpython-3.11*/bin/python3 /opt/python/cpython-3.10*/bin/python3 /opt/python/*/bin/python3; do
    candidates+=("${opt_py}")
  done
  shopt -u nullglob

  for candidate in "${candidates[@]}"; do
    if command -v "${candidate}" >/dev/null 2>&1 && python_is_supported "${candidate}"; then
      resolved="$(readlink -f "$(command -v "${candidate}")" 2>/dev/null || printf '%s' "${candidate}")"
      case "${resolved}" in
        /root|/root/*) continue ;;
      esac
      printf '%s\n' "${candidate}"
      return 0
    fi
  done

  current_ver="$(python_version_string python3)"
  echo "错误：当前系统默认 Python 为 ${current_ver}，未找到可用的 Python >= 3.10（新版 gunicorn 与 maxminddb 要求 Python >= 3.10）。" >&2
  echo "解决方法（二选一）：" >&2
  echo "  1. 留在当前系统：用 uv 将独立 Python 3.12 安装到公共可读目录 /opt/python，再重新运行本脚本：" >&2
  echo "       curl -LsSf https://astral.sh/uv/install.sh | sh && export PATH=\"\$HOME/.local/bin:\$HOME/.cargo/bin:\$PATH\"" >&2
  echo "       mkdir -p /opt/python && chmod 755 /opt/python && UV_PYTHON_INSTALL_DIR=/opt/python uv python install 3.12" >&2
  echo "       chown -R root:root /opt/python && chmod -R a+rX /opt/python" >&2
  echo "     或通过环境变量指定已有 Python >= 3.10：sudo CLASH_PYTHON=/path/to/python3.12 bash ..." >&2
  echo "  2. 升级系统至 Debian 12+ 或 Ubuntu 22.04+。" >&2
  return 1
}

service_account_matches() {
  local account account_name _account_pass account_uid account_gid account_comment account_home account_shell
  [[ -f "${ACCOUNT_MARKER}" && ! -L "${ACCOUNT_MARKER}" ]] || return 1
  account="$(getent passwd "${SERVICE_USER}")" || return 1
  IFS=: read -r account_name _account_pass account_uid account_gid account_comment account_home account_shell <<< "${account}"
  [[ "${account_name}" == "${SERVICE_USER}" && "${account_uid}" =~ ^[0-9]+$ && "${account_uid}" -ne 0 &&
     "${account_comment}" == "Clash YAML Manager service" && "${account_home}" == /nonexistent &&
     "${account_shell}" == /usr/sbin/nologin &&
     "$(cat "${ACCOUNT_MARKER}")" == "${SERVICE_USER}:${account_uid}:${account_gid}" ]]
}

ensure_service_user() {
  if getent passwd "${SERVICE_USER}" >/dev/null; then
    if ! service_account_matches; then
      echo "错误：clashyaml 已存在但无法确认属于本项目，停止迁移；不会修改其他账户。" >&2
      return 1
    fi
    return
  fi
  if getent group "${SERVICE_GROUP}" >/dev/null || [[ -e "${ACCOUNT_MARKER}" || -L "${ACCOUNT_MARKER}" ]]; then
    echo "错误：服务用户/组或所有权标记不一致，请管理员核查。" >&2
    return 1
  fi
  useradd --system --user-group --home-dir /nonexistent --no-create-home \
    --shell /usr/sbin/nologin --comment "Clash YAML Manager service" "${SERVICE_USER}"
  printf '%s:%s:%s\n' "${SERVICE_USER}" "$(id -u "${SERVICE_USER}")" "$(id -g "${SERVICE_USER}")" > "${ACCOUNT_MARKER}"
  chown root:root "${ACCOUNT_MARKER}"
  chmod 600 "${ACCOUNT_MARKER}"
}

repair_permissions() {
  local entry name directory
  [[ ! -L "${INSTALL_DIR}" && ! -L "${INSTALL_DIR}/.env" ]] || return 1
  chown root:root "${INSTALL_DIR}"
  chmod 755 "${INSTALL_DIR}"
  shopt -s dotglob nullglob
  for entry in "${INSTALL_DIR}"/*; do
    name="$(basename "${entry}")"
    case "${name}" in
      bin|uploads|outputs|backups|logs|state|.env|HTTPS_DEPLOYMENT.json|.httpsctl.lock|.service-account|.git) continue ;;
    esac
    # Do not follow symlinks into another application or the system Python.
    chown -hR root:root "${entry}"
    find "${entry}" -type d -exec chmod 755 {} +
    find "${entry}" -type f -exec chmod u=rwX,go=rX {} +
  done
  shopt -u dotglob nullglob
  for directory in uploads outputs backups logs state; do
    [[ ! -L "${INSTALL_DIR}/${directory}" ]] || { echo "拒绝迁移符号链接运行目录。" >&2; return 1; }
    mkdir -p "${INSTALL_DIR}/${directory}"
    find "${INSTALL_DIR}/${directory}" -exec chown -h "${SERVICE_USER}:${SERVICE_GROUP}" {} +
    find "${INSTALL_DIR}/${directory}" -type d -exec chmod 700 {} +
    find "${INSTALL_DIR}/${directory}" -type f -exec chmod 600 {} +
  done
  chown root:root "${INSTALL_DIR}/.env" "${ACCOUNT_MARKER}"
  chmod 600 "${INSTALL_DIR}/.env" "${ACCOUNT_MARKER}"
}

backup_private_state() {
  local source_dir="$1" destination_dir="$2" item name
  mkdir -p "${destination_dir}"
  chmod 700 "${destination_dir}"
  shopt -s dotglob nullglob
  for item in "${source_dir}"/*; do
    name="$(basename "${item}")"
    # A hard-killed Web worker can leave a sensitive ephemeral Mihomo config.
    # It is runtime scratch data, not backup material.
    [[ "${name}" == .proxy-probe-* ]] && continue
    cp -a "${item}" "${destination_dir}/"
  done
  shopt -u dotglob nullglob
}

write_service_unit() {
  python3 - "${INSTALL_DIR}" "${SERVICE_FILE}" <<'PYUNIT'
import pathlib
import sys
sys.path.insert(0, sys.argv[1])
from core.envfile import values
from core.deployment_config import service_unit
root = pathlib.Path(sys.argv[1])
config = values((root / '.env').read_text())
unit = service_unit(root, int(config.get('APP_PORT', '8899')), config.get('APP_BIND_HOST', '0.0.0.0'))
pathlib.Path(sys.argv[2]).write_text(unit)
PYUNIT
  chmod 644 "${SERVICE_FILE}"
}

write_refresh_units() {
  cat > "${REFRESH_SERVICE_FILE}" <<EOF
[Unit]
Description=Refresh due Clash YAML fixed subscription sources
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
User=clashyaml
Group=clashyaml
UMask=0077
NoNewPrivileges=true
PrivateTmp=true
Environment=PYTHONDONTWRITEBYTECODE=1
WorkingDirectory=${INSTALL_DIR}
EnvironmentFile=${INSTALL_DIR}/.env
ExecStart=${INSTALL_DIR}/venv/bin/python -m core.auto_refresh --once
TimeoutStartSec=20min
EOF
  cat > "${REFRESH_TIMER_FILE}" <<EOF
[Unit]
Description=Schedule Clash YAML fixed subscription refreshes

[Timer]
OnBootSec=2min
OnUnitActiveSec=5min
AccuracySec=30s
RandomizedDelaySec=30s
Persistent=true
Unit=${REFRESH_SERVICE_NAME}.service

[Install]
WantedBy=timers.target
EOF
  chmod 644 "${REFRESH_SERVICE_FILE}" "${REFRESH_TIMER_FILE}"
}

stop_refresh_units() {
  # Stop the timer first, then wait for the oneshot to stop before state/code changes.
  if [[ -f "${REFRESH_TIMER_FILE}" ]] || systemctl is-active --quiet "${REFRESH_SERVICE_NAME}.timer"; then
    systemctl stop "${REFRESH_SERVICE_NAME}.timer"
    if [[ "${1:-}" == disable ]]; then
      systemctl disable "${REFRESH_SERVICE_NAME}.timer"
    fi
  fi
  if [[ -f "${REFRESH_SERVICE_FILE}" ]] || systemctl is-active --quiet "${REFRESH_SERVICE_NAME}.service"; then
    systemctl stop "${REFRESH_SERVICE_NAME}.service"
  fi
}

remember_health_timer() {
  HEALTH_TIMER_WAS_ENABLED=false
  HEALTH_TIMER_WAS_ACTIVE=false
  if [[ -f "${HEALTH_TIMER_FILE}" ]]; then
    if systemctl is-enabled --quiet "${HEALTH_SERVICE_NAME}.timer"; then HEALTH_TIMER_WAS_ENABLED=true; fi
    if systemctl is-active --quiet "${HEALTH_SERVICE_NAME}.timer"; then HEALTH_TIMER_WAS_ACTIVE=true; fi
  fi
}

stop_health_units() {
  remember_health_timer
  if [[ -f "${HEALTH_TIMER_FILE}" ]] || systemctl is-active --quiet "${HEALTH_SERVICE_NAME}.timer"; then
    systemctl stop "${HEALTH_SERVICE_NAME}.timer"
    if [[ "${1:-}" == disable ]]; then systemctl disable "${HEALTH_SERVICE_NAME}.timer"; fi
  fi
  if [[ -f "${HEALTH_SERVICE_FILE}" ]] || systemctl is-active --quiet "${HEALTH_SERVICE_NAME}.service"; then
    systemctl stop "${HEALTH_SERVICE_NAME}.service"
  fi
}

write_health_units() {
  cat > "${HEALTH_SERVICE_FILE}" <<EOF || return 1
[Unit]
Description=Check due Clash YAML fixed subscription health
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
User=clashyaml
Group=clashyaml
UMask=0077
NoNewPrivileges=true
PrivateTmp=true
Environment=PYTHONDONTWRITEBYTECODE=1
WorkingDirectory=${INSTALL_DIR}
EnvironmentFile=${INSTALL_DIR}/.env
ExecStart=${INSTALL_DIR}/venv/bin/python -m core.auto_health --once
TimeoutStartSec=15min
TimeoutStopSec=10s
KillMode=control-group
EOF
  cat > "${HEALTH_TIMER_FILE}" <<EOF || return 1
[Unit]
Description=Schedule Clash YAML Endpoint and Proxy health checks

[Timer]
OnBootSec=2min
OnUnitActiveSec=5min
AccuracySec=30s
RandomizedDelaySec=30s
Persistent=true
Unit=${HEALTH_SERVICE_NAME}.service

[Install]
WantedBy=timers.target
EOF
  chmod 644 "${HEALTH_SERVICE_FILE}" "${HEALTH_TIMER_FILE}"
}

setup_health_units() {
  # Publish a complete pair from private staging. Recover the previous pair and
  # timer flags if either replacement, daemon reload, activation or verification fails.
  local health_service_target="${HEALTH_SERVICE_FILE}" health_timer_target="${HEALTH_TIMER_FILE}"
  local unit_work had_health_service=false had_health_timer=false
  unit_work="$(mktemp -d "${health_service_target%/*}/.health-units.XXXXXX")" || return 1
  chmod 700 "${unit_work}" || { rm -rf "${unit_work}"; return 1; }
  if [[ -z "${HEALTH_TIMER_WAS_ENABLED:-}" ]]; then remember_health_timer; fi
  if [[ -f "${health_service_target}" ]]; then
    cp -a "${health_service_target}" "${unit_work}/old.service" || { rm -rf "${unit_work}"; return 1; }
    had_health_service=true
  fi
  if [[ -f "${health_timer_target}" ]]; then
    cp -a "${health_timer_target}" "${unit_work}/old.timer" || { rm -rf "${unit_work}"; return 1; }
    had_health_timer=true
  fi
  local HEALTH_SERVICE_FILE="${unit_work}/new.service" HEALTH_TIMER_FILE="${unit_work}/new.timer"
  if write_health_units && mv -f "${HEALTH_SERVICE_FILE}" "${health_service_target}" &&
      mv -f "${HEALTH_TIMER_FILE}" "${health_timer_target}" && systemctl daemon-reload &&
      systemctl enable --now "${HEALTH_SERVICE_NAME}.timer" &&
      systemctl is-enabled --quiet "${HEALTH_SERVICE_NAME}.timer" &&
      systemctl is-active --quiet "${HEALTH_SERVICE_NAME}.timer"; then
    rm -rf "${unit_work}"
    return 0
  fi
  local rollback_failed=false
  systemctl stop "${HEALTH_SERVICE_NAME}.timer" || rollback_failed=true
  systemctl stop "${HEALTH_SERVICE_NAME}.service" || rollback_failed=true
  if [[ "${had_health_service}" == true ]]; then
    cp -a "${unit_work}/old.service" "${health_service_target}" || rollback_failed=true
  else
    rm -f "${health_service_target}" || rollback_failed=true
  fi
  if [[ "${had_health_timer}" == true ]]; then
    cp -a "${unit_work}/old.timer" "${health_timer_target}" || rollback_failed=true
  else
    rm -f "${health_timer_target}" || rollback_failed=true
  fi
  systemctl daemon-reload || rollback_failed=true
  if [[ "${HEALTH_TIMER_WAS_ENABLED}" == true ]]; then
    systemctl enable "${HEALTH_SERVICE_NAME}.timer" || rollback_failed=true
  else
    systemctl disable "${HEALTH_SERVICE_NAME}.timer" || rollback_failed=true
  fi
  if [[ "${HEALTH_TIMER_WAS_ACTIVE}" == true ]]; then
    systemctl start "${HEALTH_SERVICE_NAME}.timer" || rollback_failed=true
  fi
  if [[ "${rollback_failed}" == true ]]; then
    echo "Health timer setup failed; rollback also failed. Unit recovery files retained at ${unit_work}; inspect the deployment backup." >&2
  else
    rm -rf "${unit_work}"
    echo "Health timer setup failed; previous health unit pair restored. Inspect the deployment backup before retrying." >&2
  fi
  return 1
}

wait_for_application() {
  # SECONDS is Bash's elapsed clock: slow HTTP attempts consume the same budget.
  # The attempt cap also bounds retries when commands return immediately.
  local max_wait="${1:-30}" attempt remaining request_timeout http_status
  local deadline=$((SECONDS + max_wait))
  echo "Waiting for application health check (up to ${max_wait}s)..."
  for ((attempt=1; attempt<=max_wait; attempt++)); do
    remaining=$((deadline - SECONDS))
    (( remaining > 0 )) || break
    request_timeout=2
    (( remaining >= request_timeout )) || request_timeout="${remaining}"
    # Do not follow redirects or use an operator's outbound HTTP proxy.
    # Silence expected connection refusals while workers are still loading.
    if http_status="$(curl --silent --fail --noproxy '*' --output /dev/null \
        --write-out '%{http_code}' --connect-timeout "${request_timeout}" \
        --max-time "${request_timeout}" "http://127.0.0.1:${APP_PORT}/healthz" 2>/dev/null)" &&
        [[ "${http_status}" == 200 ]] &&
        systemctl is-active --quiet "${SERVICE_NAME}" && (( SECONDS < deadline )); then
      echo "Health check attempt ${attempt}/${max_wait}: PASS"
      echo "Service is healthy."
      return 0
    fi
    echo "Health check attempt ${attempt}/${max_wait}: not ready"
    (( SECONDS < deadline && attempt < max_wait )) || break
    sleep 1
  done
  echo "Health check FAILED" >&2
  echo "systemctl status ${SERVICE_NAME} --no-pager -l" >&2
  systemctl status "${SERVICE_NAME}" --no-pager -l >&2 || true
  echo "journalctl -u ${SERVICE_NAME} -n 50 --no-pager" >&2
  journalctl -u "${SERVICE_NAME}" -n 50 --no-pager >&2 || true
  return 1
}
