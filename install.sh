#!/usr/bin/env bash
set -euo pipefail
# Report interrupted/failed installs from inside shared functions as well.
set -o errtrace

SERVICE_NAME="clash-yaml-manager"
INSTALL_DIR="/opt/clash-yaml-manager"
SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}.service"

if [[ "${EUID}" -ne 0 ]]; then
  echo "错误：请使用 root 权限运行此脚本：sudo bash install.sh"
  exit 1
fi

# Reinstallation used to stop the service and rotate secrets before confirmation.
# A completed install always has .env or hashed auth state. Code alone (app.py)
# is an interrupted first install and may be retried in place.
if [[ -e "${INSTALL_DIR}/.env" || -e "${INSTALL_DIR}/state/auth.json" ]]; then
  echo "错误：检测到已有安装，请从独立的新版源码目录运行 update.sh；不会覆盖现有配置。"
  exit 1
fi

CREATED_AUTH=false
install_failed() {
  # errtrace also arms the trap in command substitutions; report once.
  [[ "${BASHPID}" == "$$" ]] || return 0
  trap - ERR INT TERM
  # Hashed auth written by this run without .env would block every retry.
  if [[ "${CREATED_AUTH}" == true && ! -e "${INSTALL_DIR}/.env" ]]; then
    rm -f "${INSTALL_DIR}/state/auth.json"
  fi
  if [[ -e "${INSTALL_DIR}/.env" ]]; then
    echo "安装失败。排查后如需重新安装：先在本源码目录执行 sudo bash uninstall.sh（会询问并默认备份数据），再执行 sudo bash install.sh。" >&2
  else
    echo "安装未完成，尚未写入配置。修正问题后可直接重新运行 sudo bash install.sh。" >&2
  fi
}
trap install_failed ERR
trap 'install_failed; exit 130' INT TERM

umask 077

echo "=========================================================="
echo "开始安装 clash-yaml-manager"
echo "=========================================================="

echo "正在更新包列表并安装系统依赖..."
apt-get update -y
apt-get install -y python3 python3-venv python3-pip curl iproute2 ca-certificates

CURRENT_DIR="$(pwd)"
source "${CURRENT_DIR}/scripts/deploy-common.sh"
SOURCE_VERSION="$(python3 -c 'from core.version import read_version; print(read_version("VERSION"))')"

if [[ ! -f "${CURRENT_DIR}/app.py" || ! -f "${CURRENT_DIR}/requirements.txt" ]]; then
  echo "错误：请在 clash-yaml-manager 项目根目录下运行 install.sh。"
  echo "当前目录缺少 app.py 或 requirements.txt。"
  exit 1
fi

VENV_PYTHON="$(select_venv_python)"

if systemctl list-unit-files | grep -q "^${SERVICE_NAME}.service"; then
  echo "检测到已有 systemd 服务，正在停止旧服务..."
  systemctl stop "${SERVICE_NAME}" || true
fi

if [[ -d "${INSTALL_DIR}" && "${CURRENT_DIR}" != "${INSTALL_DIR}" ]]; then
  read -r -p "安装目录 ${INSTALL_DIR} 已存在，是否覆盖应用代码？backups/outputs/uploads/logs 默认保留。[y/N]: " overwrite
  if [[ ! "${overwrite}" =~ ^[Yy]$ ]]; then
    echo "安装已取消。"
    exit 0
  fi
fi

# Collect all interactive input before copying code or installing dependencies,
# so Ctrl-C at a prompt leaves nothing behind.
APP_PORT="8899"
while true; do
  read -r -p "请输入运行端口（默认 8899）: " input_port
  APP_PORT="${input_port:-8899}"

  if ! [[ "${APP_PORT}" =~ ^[0-9]+$ ]]; then
    echo "错误：端口必须是纯数字。"
    continue
  fi

  if (( APP_PORT < 1 || APP_PORT > 65535 )); then
    echo "错误：端口范围必须是 1-65535。"
    continue
  fi

  if ss -H -ltnu | awk '{print $5}' | grep -qE "(:|\])${APP_PORT}$"; then
    echo "错误：端口 ${APP_PORT} 已被占用，请更换端口。"
    continue
  fi

  break
done

INSTALL_PASSWORD=""
export -n INSTALL_PASSWORD
while [[ -z "${INSTALL_PASSWORD}" ]]; do
  IFS= read -r -s -p "请输入 Web 管理密码（必填，可包含空格和特殊字符，不显示）: " INSTALL_PASSWORD
  echo
  if [[ -z "${INSTALL_PASSWORD}" ]]; then
    echo "错误：密码不能为空。"
    continue
  fi
done

if [[ "${CURRENT_DIR}" != "${INSTALL_DIR}" ]]; then
  echo "正在复制项目文件到 ${INSTALL_DIR} ..."
  mkdir -p "${INSTALL_DIR}"

  # 保留运行数据目录，只覆盖应用代码。
  shopt -s dotglob nullglob
  for item in "${CURRENT_DIR}"/*; do
    name="$(basename "${item}")"
    case "${name}" in
      .env|INSTALLATION.json|HTTPS_DEPLOYMENT.json|.httpsctl.lock|.venv|venv|bin|uploads|outputs|backups|logs|state|.service-account|.git|.last_cleanup|.pytest_cache|__pycache__)
        continue
        ;;
      *)
        rm -rf "${INSTALL_DIR:?}/${name}"
        cp -a "${item}" "${INSTALL_DIR}/"
        ;;
    esac
  done
  shopt -u dotglob nullglob
fi

echo "正在创建必要目录..."
mkdir -p "${INSTALL_DIR}/uploads" "${INSTALL_DIR}/outputs" "${INSTALL_DIR}/backups" "${INSTALL_DIR}/logs" "${INSTALL_DIR}/static"
chmod 700 "${INSTALL_DIR}/uploads" "${INSTALL_DIR}/outputs" "${INSTALL_DIR}/backups" "${INSTALL_DIR}/logs"

echo "正在生成随机 SECRET_KEY..."
SECRET_KEY="$(python3 - <<'PY'
import secrets
print(secrets.token_urlsafe(32))
PY
)"

echo "正在创建 Python 虚拟环境..."
cd "${INSTALL_DIR}"
"${VENV_PYTHON}" -m venv venv

echo "正在安装 Python 依赖..."
"${INSTALL_DIR}/venv/bin/pip" install --upgrade pip
"${INSTALL_DIR}/venv/bin/pip" install -r "${INSTALL_DIR}/requirements.txt"
"${INSTALL_DIR}/venv/bin/pip" check

# Password travels over stdin, never argv, .env, logs or reversible storage.
CREATED_AUTH=true
printf '%s' "${INSTALL_PASSWORD}" | "${INSTALL_DIR}/venv/bin/python" -c \
  'import sys; from core.security import AuthStore; AuthStore("state").initialize({"APP_PASSWORD": sys.stdin.read()})'
unset INSTALL_PASSWORD

echo "正在写入环境变量配置文件..."
ENV_FILE="${INSTALL_DIR}/.env"
cat > "${ENV_FILE}" <<EOF
APP_PORT=${APP_PORT}
APP_BIND_HOST=0.0.0.0
SECRET_KEY=${SECRET_KEY}
COOKIE_SECURE=false
DOWNLOAD_URL_SCHEME=
TRUST_PROXY_HEADERS=false
DOWNLOAD_BASE_URL=
UPLOAD_RETENTION_HOURS=1
OUTPUT_RETENTION_HOURS=24
CLEANUP_INTERVAL_HOURS=1
BACKUP_RETENTION_DAYS=7
LOGIN_MAX_FAILURES=5
LOGIN_WINDOW_SECONDS=600
LOGIN_LOCKOUT_SECONDS=900
EOF
chmod 600 "${ENV_FILE}"

echo "正在配置 systemd 服务..."
ensure_service_user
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
  trap - ERR INT TERM
  echo "错误：安装后应用未就绪，安装失败，请检查上述服务状态和日志。" >&2
  echo "排查后如需重新安装：先在本源码目录执行 sudo bash uninstall.sh（会询问并默认备份数据），再执行 sudo bash install.sh。" >&2
  exit 1
fi

install_cli_shortcut

SERVER_IP="服务器IP"
if command -v curl >/dev/null 2>&1; then
  SERVER_IP="$(curl -s --max-time 3 https://api.ipify.org || true)"
  SERVER_IP="${SERVER_IP:-服务器IP}"
fi

echo "=========================================================="
echo "clash-yaml-manager v${SOURCE_VERSION} 安装成功！"
echo "=========================================================="
echo "访问地址: http://${SERVER_IP}:${APP_PORT}"
echo ""
echo "安全提示：当前为 HTTP，登录密码会以明文传输。建议尽快用 httpsctl.sh 配置 HTTPS，"
echo "或仅通过 SSH 隧道 / VPN 访问。说明见 docs/HTTPS.md。"
echo ""
echo "服务管理命令:"
echo "  sudo cym                         # 一键管理菜单（安装/升级/卸载/状态）"
echo "  systemctl status ${SERVICE_NAME}"
echo "  systemctl restart ${SERVICE_NAME}"
echo "  systemctl stop ${SERVICE_NAME}"
echo ""
echo "日志查看命令:"
echo "  journalctl -u ${SERVICE_NAME} -f"
echo "  tail -f ${INSTALL_DIR}/logs/app.log"
echo ""
echo "项目目录:"
echo "  ${INSTALL_DIR}"
echo "=========================================================="
