#!/usr/bin/env bash
set -euo pipefail
# Run the ERR trap for failures inside shared deploy-common.sh functions too;
# without errtrace, set -e exits there silently without the rollback guidance.
set -o errtrace

SERVICE_NAME="clash-yaml-manager"
INSTALL_DIR="/opt/clash-yaml-manager"
SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}.service"

if [[ "${EUID}" -ne 0 ]]; then
  echo "错误：请使用 root 权限运行此脚本：sudo bash update.sh"
  exit 1
fi

CURRENT_DIR="$(pwd -P)"

if [[ ! -f "${CURRENT_DIR}/app.py" || ! -f "${CURRENT_DIR}/requirements.txt" ]]; then
  echo "错误：请在新版 clash-yaml-manager 项目根目录下运行 update.sh。"
  exit 1
fi

if [[ ! -d "${INSTALL_DIR}" ]]; then
  echo "错误：未找到安装目录 ${INSTALL_DIR}。请先运行 install.sh 完成安装。"
  exit 1
fi

if [[ "${CURRENT_DIR}" == "$(cd "${INSTALL_DIR}" && pwd -P)" ]]; then
  echo "错误：不能在安装目录内原地升级。请将新版源码放在独立目录，再运行 update.sh。"
  exit 1
fi

if [[ ! -f "${INSTALL_DIR}/.env" ]]; then
  echo "错误：缺少现有 .env，升级已停止，服务未改动。"
  exit 1
fi

# Admission precedes the legacy backup, dependency changes and service stops.
# Inherited descriptors are verified against the fixed private lock objects;
# the environment value alone never grants admission.
command -v python3 >/dev/null || { echo "缺少必要命令：python3"; exit 1; }
if [[ -z "${CLASH_DEPLOYMENT_GUARD_FDS:-}" ]]; then
  exec python3 "${CURRENT_DIR}/scripts/deployment_guard.py" --run-update "${BASH_SOURCE[0]}" "$@"
fi
python3 "${CURRENT_DIR}/scripts/deployment_guard.py" --check-inherited

# BEGIN VERIFIED SIDECAR PREFLIGHT
# Check only explicit operator settings, before backup/pip/writer stops. This
# never substitutes for the adapter's later systemd/cgroup quiet checks.
case "${CLASH_BACKUP_SIDECAR_MODE-OFF}" in
  OFF) ;;
  OPTIONAL|STRICT)
    if [[ "${CLASH_BACKUP_EXTERNAL_WRITERS_QUIET-}" != YES ]]; then
      echo "Sidecar preflight refused: EXTERNAL_WRITERS_QUIET_REQUIRED; nothing updated." >&2
      exit 1
    fi
    ;;
  *)
    echo "Sidecar preflight refused: INVALID_MODE; nothing updated." >&2
    exit 1
    ;;
esac
# END VERIFIED SIDECAR PREFLIGHT

source "${CURRENT_DIR}/scripts/deploy-common.sh"

for command in python3 systemctl curl getent useradd chown; do
  command -v "${command}" >/dev/null || { echo "缺少必要命令：${command}"; exit 1; }
done

# Verify runtime Python >= 3.10 before creating backups or touching the service.
VENV_PYTHON=""
REBUILD_VENV=false
if [[ -x "${INSTALL_DIR}/venv/bin/python" ]] && python_is_supported "${INSTALL_DIR}/venv/bin/python"; then
  VENV_PYTHON="${INSTALL_DIR}/venv/bin/python"
else
  VENV_PYTHON="$(select_venv_python)"
  if [[ -d "${INSTALL_DIR}/venv" ]]; then
    REBUILD_VENV=true
  fi
fi

# Validate Python syntax and existing environment before changing deployed files.
APP_PORT="$(python3 - "${CURRENT_DIR}" "${INSTALL_DIR}/.env" <<'PY'
import base64
import pathlib
import sys
try:
    source = pathlib.Path(sys.argv[1])
    sys.path.insert(0, str(source))
    from core.envfile import values as env_values
    from core.state import read_json
    from core.deployment_config import bind_host
    from core.version import read_version
    read_version(source / "VERSION")
    for path in [source / 'app.py', *sorted((source / 'core').glob('*.py'))]:
        compile(path.read_bytes(), str(path), 'exec')
    env_path = pathlib.Path(sys.argv[2])
    if env_path.is_symlink():
        raise ValueError
    values = env_values(env_path.read_bytes().decode('utf-8'))
    port = int(values.get('APP_PORT', '8899'))
    assert 1 <= port <= 65535
    bind_host(values.get('APP_BIND_HOST', '0.0.0.0'))
    assert values.get('SECRET_KEY')
    state_path = env_path.parent / 'state/auth.json'
    assert state_path.is_file() or any(values.get(k) for k in ('APP_PASSWORD_HASH', 'APP_PASSWORD_B64', 'APP_PASSWORD'))
    if state_path.exists() or state_path.is_symlink():
        state = read_json(state_path)
        assert state.get('password_hash') and state.get('auth_version')
    elif not values.get('APP_PASSWORD_HASH') and values.get('APP_PASSWORD_B64'):
        assert base64.b64decode(values['APP_PASSWORD_B64'], validate=True).decode('utf-8')
    for key, default in [('LOGIN_MAX_FAILURES', 5), ('LOGIN_WINDOW_SECONDS', 600), ('LOGIN_LOCKOUT_SECONDS', 900)]:
        assert int(values.get(key, default)) > 0
    assert values.get('DOWNLOAD_URL_SCHEME', '') in ('', 'http', 'https')
    print(port)
except Exception:
    sys.exit('升级预检失败：请检查源码语法、APP_PORT、APP_BIND_HOST、SECRET_KEY、密码及 URL 协议配置；未停止服务。')
PY
)"

umask 077

TIMESTAMP="$(date +"%Y%m%d_%H%M%S")"
BACKUP_DIR="$(mktemp -d "/root/${SERVICE_NAME}-update-backup-${TIMESTAMP}.XXXXXX")"

INSTALL_INFO_UPDATED=false
upgrade_failed() {
  # errtrace also arms the trap inside command substitutions; report only once,
  # from the main shell, which fails right after a failing substitution.
  [[ "${BASHPID}" == "$$" ]] || return 0
  # Revert INSTALLATION.json stamped by this failed run so remote-update.sh does
  # not falsely report "Already up to date." while the service is still broken.
  if [[ "${INSTALL_INFO_UPDATED}" == true ]]; then
    if [[ -f "${BACKUP_DIR}/INSTALLATION.json" ]]; then
      cp -a "${BACKUP_DIR}/INSTALLATION.json" "${INSTALL_DIR}/INSTALLATION.json" || true
    else
      rm -f "${INSTALL_DIR}/INSTALLATION.json" || true
    fi
  fi
  # BEGIN VERIFIED SIDECAR FAILURE REPORT
  if [[ "${CLASH_BACKUP_SIDECAR_MODE:-OFF}" != OFF ]]; then
    if [[ "${SIDECAR_INVOKED:-false}" != true ]]; then
      echo "LEGACY_BACKUP_STATUS=NOT_CONFIRMED SIDECAR_STATUS=NOT_RUN CATALOG_STATUS=NOT_RUN PUBLICATION_STATUS=NOT_RUN CLEANUP_STATUS=NOT_RUN" >&2
    elif [[ -n "${SIDECAR_REPORT:-}" ]]; then
      echo "${SIDECAR_REPORT}" >&2
    else
      echo "LEGACY_BACKUP_STATUS=COMPLETE_BY_UPDATER_HANDOFF SIDECAR_STATUS=UNCONFIRMED CATALOG_STATUS=UNCONFIRMED PUBLICATION_STATUS=UNCERTAIN CLEANUP_STATUS=UNCONFIRMED; preserve this operation for manual review." >&2
    fi
    local sidecar_service_state
    sidecar_service_state="$(systemctl is-active "${SERVICE_NAME}" 2>/dev/null || true)"
    case "${sidecar_service_state}" in
      active|inactive|failed|activating|deactivating) ;;
      *) sidecar_service_state=CHECK_ERROR ;;
    esac
    echo "UPGRADE_STATUS=FAILED SERVICE_STATE=${sidecar_service_state}; no automatic restore; inspect retained legacy backup and sidecar evidence." >&2
  fi
  # END VERIFIED SIDECAR FAILURE REPORT
  echo "升级失败。备份保留于 ${BACKUP_DIR}，请勿再次运行 install.sh。" >&2
  echo "回滚：先停止 refresh 和 health timer/oneshot 和 ${SERVICE_NAME}；恢复备份代码、venv、.env、defaults 和五个原 unit（旧版本没有 refresh/health unit 时移除新增 unit）；若回到旧 root 版本，恢复备份 .env 中的旧凭据。保留运行数据；state 回滚须核对密码和订阅版本，详见 docs/PHASE2.md、docs/AUTO_REFRESH.md、docs/AUTOMATIC_HEALTH.md。daemon-reload 后重启。" >&2
}
trap upgrade_failed ERR

echo "=========================================================="
echo "开始升级 ${SERVICE_NAME}"
echo "=========================================================="
echo "安装目录: ${INSTALL_DIR}"
echo "新版目录: ${CURRENT_DIR}"
echo "备份目录: ${BACKUP_DIR}"

echo "正在备份当前安装目录..."
mkdir -p "${BACKUP_DIR}"

for item in VERSION INSTALLATION.json HTTPS_DEPLOYMENT.json mihomo-manifest.json app.py requirements.txt install.sh uninstall.sh update.sh remote-install.sh remote-update.sh remote-uninstall.sh remote-manage.sh httpsctl.sh mihomoctl.sh core templates static scripts venv .service-account; do
  if [[ -e "${INSTALL_DIR}/${item}" ]]; then
    cp -a "${INSTALL_DIR}/${item}" "${BACKUP_DIR}/"
  fi
done

if [[ -f "${SERVICE_FILE}" ]]; then
  cp -a "${SERVICE_FILE}" "${BACKUP_DIR}/${SERVICE_NAME}.service"
fi
for refresh_unit in "${REFRESH_SERVICE_FILE}" "${REFRESH_TIMER_FILE}" "${HEALTH_SERVICE_FILE}" "${HEALTH_TIMER_FILE}"; do
  if [[ -f "${refresh_unit}" ]]; then
    cp -a "${refresh_unit}" "${BACKUP_DIR}/$(basename "${refresh_unit}")"
  fi
done

if [[ -f "${INSTALL_DIR}/.env" ]]; then
  cp -a "${INSTALL_DIR}/.env" "${BACKUP_DIR}/.env"
fi

if [[ -f "${INSTALL_DIR}/defaults/default.yaml" ]]; then
  mkdir -p "${BACKUP_DIR}/defaults"
  cp -a "${INSTALL_DIR}/defaults/default.yaml" "${BACKUP_DIR}/defaults/default.yaml"
fi

# Download/install dependencies before stopping the working service. The backed-up
# venv is available for manual rollback if dependency installation fails.
if [[ "${REBUILD_VENV}" == true ]]; then
  echo "检测到现有虚拟环境 Python 版本低于 3.10，正在使用 ${VENV_PYTHON} 重建虚拟环境..."
  rm -rf "${INSTALL_DIR}/venv"
fi
if [[ ! -d "${INSTALL_DIR}/venv" ]]; then
  "${VENV_PYTHON}" -m venv "${INSTALL_DIR}/venv"
fi
"${INSTALL_DIR}/venv/bin/pip" install -r "${CURRENT_DIR}/requirements.txt"
"${INSTALL_DIR}/venv/bin/pip" check
ensure_service_user
stop_refresh_units keep-enabled
stop_health_units keep-enabled

if [[ -f "${SERVICE_FILE}" ]]; then
  echo "正在停止服务..."
  systemctl stop "${SERVICE_NAME}"
fi

# Stop writers before backing up/migrating shared auth state. Legacy .env was
# backed up above; the runtime never edits it after this migration.
if [[ -d "${INSTALL_DIR}/state" ]]; then
  backup_private_state "${INSTALL_DIR}/state" "${BACKUP_DIR}/state"
fi
# BEGIN VERIFIED SIDECAR HOOK
# OFF does not invoke any sidecar tool or create sidecar objects. The opt-in
# adapter receives the completed legacy backup, never the live payload tree.
if [[ "${CLASH_BACKUP_SIDECAR_MODE:-OFF}" != OFF ]]; then
  SIDECAR_INVOKED=true
  SIDECAR_REPORT="$(python3 -B "${CURRENT_DIR}/scripts/backup_sidecar_update.py" \
    --legacy-backup "${BACKUP_DIR}" --installed "${INSTALL_DIR}" --target-source "${CURRENT_DIR}")"
  echo "${SIDECAR_REPORT}"
fi
# END VERIFIED SIDECAR HOOK
"${INSTALL_DIR}/venv/bin/python" -m core.migrate --env-file "${INSTALL_DIR}/.env" --state-dir "${INSTALL_DIR}/state"

echo "正在复制新版应用代码..."
shopt -s dotglob nullglob
for item in "${CURRENT_DIR}"/*; do
  name="$(basename "${item}")"
  case "${name}" in
    .env|INSTALLATION.json|HTTPS_DEPLOYMENT.json|.httpsctl.lock|.git|.venv|venv|bin|uploads|outputs|backups|logs|state|.service-account|.last_cleanup|.pytest_cache|__pycache__)
      continue
      ;;
    defaults)
      mkdir -p "${INSTALL_DIR}/defaults"
      for default_item in "${item}"/*; do
        default_name="$(basename "${default_item}")"
        if [[ "${default_name}" == "default.yaml" && -f "${INSTALL_DIR}/defaults/default.yaml" ]]; then
          echo "保留现有默认 YAML: ${INSTALL_DIR}/defaults/default.yaml"
          continue
        fi
        rm -rf "${INSTALL_DIR}/defaults/${default_name}"
        cp -a "${default_item}" "${INSTALL_DIR}/defaults/"
      done
      ;;
    *)
      rm -rf "${INSTALL_DIR:?}/${name}"
      cp -a "${item}" "${INSTALL_DIR}/"
      ;;
  esac
done
shopt -u dotglob nullglob

echo "正在确保运行目录存在..."
mkdir -p "${INSTALL_DIR}/uploads" "${INSTALL_DIR}/outputs" "${INSTALL_DIR}/backups" "${INSTALL_DIR}/logs" "${INSTALL_DIR}/defaults"
chmod 700 "${INSTALL_DIR}/uploads" "${INSTALL_DIR}/outputs" "${INSTALL_DIR}/backups" "${INSTALL_DIR}/logs"

if [[ ! -f "${INSTALL_DIR}/defaults/default.yaml" && -f "${CURRENT_DIR}/defaults/default.yaml" ]]; then
  cp -a "${CURRENT_DIR}/defaults/default.yaml" "${INSTALL_DIR}/defaults/default.yaml"
fi

if [[ ! -f "${INSTALL_DIR}/.env" ]]; then
  echo "错误：未找到 ${INSTALL_DIR}/.env，无法保留现有配置。请检查备份目录 ${BACKUP_DIR}。"
  exit 1
fi

echo "正在刷新 systemd 服务文件..."
INSTALL_INFO_UPDATED=true
"${INSTALL_DIR}/venv/bin/python" -c 'import sys; from core.install_info import finalize_install; finalize_install(sys.argv[1])' "${INSTALL_DIR}"
repair_permissions
write_service_unit
write_refresh_units

systemctl daemon-reload
systemctl enable "${SERVICE_NAME}"
systemctl enable --now "${REFRESH_SERVICE_NAME}.timer"
setup_health_units
systemctl restart "${SERVICE_NAME}"

if ! wait_for_application 30; then
  upgrade_failed
  exit 1
fi

install_cli_shortcut

echo "=========================================================="
echo "升级完成。"
# BEGIN VERIFIED SIDECAR COMPLETION REPORT
if [[ "${CLASH_BACKUP_SIDECAR_MODE:-OFF}" != OFF ]]; then
  echo "UPGRADE_STATUS=APP_STEP_COMPLETED; remote metadata finalization (if applicable) remains protected by the parent guard."
fi
# END VERIFIED SIDECAR COMPLETION REPORT
echo "已保留: 非认证 .env 配置、defaults/default.yaml、uploads、outputs、backups、logs、state"
echo "旧凭据已迁入 state/auth.json；服务用户为 clashyaml。"
echo "备份目录: ${BACKUP_DIR}"
echo "查看状态: systemctl status ${SERVICE_NAME}"
echo "=========================================================="
