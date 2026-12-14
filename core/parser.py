import base64
import hashlib
import ipaddress
import json
import re
import urllib.parse
from typing import Any, Dict, List, Tuple

# ==========================================
# 国家代码与策略组映射字典
# ==========================================
from core.countries import COUNTRY_MAPPING, detect_country


# ==========================================
# 辅助函数
# ==========================================
SUPPORTED_URI_SCHEMES = ('vmess://', 'vless://', 'trojan://', 'ss://', 'hysteria2://', 'hy2://')


def mask_sensitive(value: str) -> str:
    """脱敏敏感信息，避免完整链接、UUID、password 出现在日志或前端错误里。"""
    if not value:
        return ""

    for scheme in ('hysteria2://', 'hy2://'):
        if value.lower().startswith(scheme):
            return scheme + '***'
    if value.lower().startswith("ss://"):
        return "ss://***"

    if value.lower().startswith("trojan://"):
        return "trojan://***"

    if value.startswith("vmess://") or value.startswith("vless://"):
        prefix = value[:8]
        content = value[8:]
        if len(content) > 16:
            return f"{prefix}{content[:6]}***{content[-6:]}"
        return f"{prefix}***"

    if "-" in value and len(value) == 36:
        return f"{value[:4]}***{value[-4:]}"

    if len(value) > 10:
        return f"{value[:4]}***{value[-4:]}"
    return "***"


def get_country_mapping() -> Dict[str, Dict[str, str]]:
    """获取支持的国家/地区映射。"""
    return COUNTRY_MAPPING


def normalize_country_code(country_code: str) -> str:
    """标准化国家/地区代码。"""
    return country_code.strip().upper()


def build_display_name(country_code: str, raw_name: str) -> str:
    """
    根据国家/地区代码自动给节点名添加国旗。
    如果 raw_name 已经包含对应国旗，则不重复添加。
    """
    code = normalize_country_code(country_code)
    raw_name = raw_name.strip()

    mapping = COUNTRY_MAPPING.get(code)
    if not mapping:
        return raw_name

    emoji = mapping["emoji"]
    if emoji in raw_name:
        return raw_name

    return f"{emoji} {raw_name}"


# ==========================================
# 协议解析核心
# ==========================================
def parse_port(value: Any) -> int:
    """Do not coerce booleans/floats or echo untrusted port text."""
    if isinstance(value, bool) or not re.fullmatch(r"[0-9]+", str(value)):
        raise ValueError("端口必须是 1–65535 的整数。")
    port = int(value)
    if not 1 <= port <= 65535:
        raise ValueError("端口必须是 1–65535 的整数。")
    return port


def parse_vmess_link(link: str, display_name: str) -> Dict[str, Any]:
    """解析 vmess:// 分享链接，返回 Clash/Mihomo proxies 可用的 dict。"""
    content = link[8:]

    # 修复 Base64 padding，并兼容 URL-safe Base64。
    content = content.replace("-", "+").replace("_", "/")
    content += "=" * ((4 - len(content) % 4) % 4)

    try:
        decoded = base64.b64decode(content, validate=True).decode("utf-8")
        v_obj = json.loads(decoded)
    except Exception:
        raise ValueError("Base64 或 JSON 结构解析失败") from None

    if not isinstance(v_obj, dict):
        raise ValueError("VMess JSON 必须是对象。")

    server = v_obj.get("add", "")
    port_raw = v_obj.get("port")
    uuid_raw = v_obj.get("id", "")

    if not isinstance(server, str) or not server.strip() or not isinstance(uuid_raw, str) or not uuid_raw.strip():
        raise ValueError("节点解析失败，缺失必填字段 (add/server, port, 或 id)")
    server, uuid_raw = server.strip(), uuid_raw.strip()

    port = parse_port(port_raw)

    try:
        alter_id = int(v_obj.get("aid", 0))
    except (TypeError, ValueError):
        alter_id = 0

    cipher_raw = v_obj.get("scy", "auto")
    cipher = str(cipher_raw) if cipher_raw not in ["", None, "none"] else "auto"

    node: Dict[str, Any] = {
        "name": display_name,
        "type": "vmess",
        "server": server,
        "port": port,
        "uuid": uuid_raw,
        "alterId": alter_id,
        "cipher": cipher,
        "udp": True,
        "skip-cert-verify": False,
    }

    network = str(v_obj.get("net", "tcp")).strip() or "tcp"
    if network != "tcp":
        node["network"] = network

    if str(v_obj.get("tls", "")).lower() == "tls":
        node["tls"] = True

        sni = v_obj.get("sni")
        if sni:
            node["servername"] = str(sni)

        fp = v_obj.get("fp")
        if fp:
            node["client-fingerprint"] = str(fp)

        alpn = v_obj.get("alpn")
        if alpn:
            node["alpn"] = alpn.split(",") if isinstance(alpn, str) else alpn

    if network == "ws":
        ws_opts: Dict[str, Any] = {}

        path = v_obj.get("path")
        if path:
            ws_opts["path"] = str(path)

        # 优先使用分享链接里的 host；如果为空，则回退到 server。
        host_val = str(v_obj.get("host", "")).strip()
        ws_opts["headers"] = {"Host": host_val if host_val else server}

        node["ws-opts"] = ws_opts

    return node


SUPPORTED_TRANSPORTS = frozenset({'tcp', 'ws', 'http', 'h2', 'grpc', 'xhttp'})


def _parse_uri_query(query: str, *, strict: bool = False, max_fields: int = 64) -> List[Tuple[str, str]]:
    """Parse URI query parameters with percent-decoding only (preserve literal '+')."""
    if not query:
        return []
    fields = query.split('&')
    if strict and len(fields) > max_fields:
        raise ValueError
    pairs: List[Tuple[str, str]] = []
    for field in fields:
        if not field:
            if strict:
                raise ValueError
            continue
        key, equal, value = field.partition('=')
        if not equal:
            if strict:
                raise ValueError
            continue
        if not strict and value == '':
            continue
        pairs.append((
            urllib.parse.unquote(key, errors='strict' if strict else 'replace'),
            urllib.parse.unquote(value, errors='strict' if strict else 'replace'),
        ))
    return pairs


def _query_first(query: str) -> Dict[str, str]:
    qs: Dict[str, str] = {}
    for key, value in _parse_uri_query(query, strict=False):
        qs.setdefault(key, value)
    return qs


def parse_vless_link(link: str, display_name: str) -> Dict[str, Any]:
    """解析 vless:// 分享链接，返回 Clash/Mihomo proxies 可用的 dict。"""
    try:
        parsed = urllib.parse.urlparse(link)
        server = parsed.hostname
        port_raw = parsed.port
        uuid_raw = urllib.parse.unquote(parsed.username) if parsed.username else ""
    except ValueError:
        raise ValueError("VLESS 地址或端口格式无效。") from None

    if not server or not port_raw or not uuid_raw:
        raise ValueError("节点解析失败，缺失必填字段 (server, port, 或 uuid)")

    port = parse_port(port_raw)

    qs = urllib.parse.parse_qs(parsed.query)

    def get_qs(key: str, default: str = "") -> str:
        return qs.get(key, [default])[0]

    node: Dict[str, Any] = {
        "name": display_name,
        "type": "vless",
        "server": server,
        "port": port,
        "uuid": uuid_raw,
        "udp": True,
        "skip-cert-verify": False,
    }

    network = get_qs("type", "tcp") or "tcp"
    if network != "tcp":
        node["network"] = network

    security = get_qs("security", "")
    if security in ["tls", "reality"]:
        node["tls"] = True

        sni = get_qs("sni")
        if sni:
            node["servername"] = sni

        fp = get_qs("fp")
        if fp:
            node["client-fingerprint"] = fp

        alpn = get_qs("alpn")
        if alpn:
            node["alpn"] = alpn.split(",")

        if security == "reality":
            reality_opts: Dict[str, str] = {}

            pbk = get_qs("pbk")
            if pbk:
                reality_opts["public-key"] = pbk

            sid = get_qs("sid")
            if sid:
                reality_opts["short-id"] = sid

            if reality_opts:
                node["reality-opts"] = reality_opts

    if network == "ws":
        ws_opts: Dict[str, Any] = {}

        path = get_qs("path", "")
        if path:
            ws_opts["path"] = path

        host = get_qs("host", "")
        if host:
            ws_opts["headers"] = {"Host": host}

        if ws_opts:
            node["ws-opts"] = ws_opts

    return node


def add_transport_opts(node: Dict[str, Any], path: str, host: str, *, header_type: str = "",
                       mode: str = "", ws_default_host: str = "") -> None:
    """补全传输参数，避免生成只有 network 而缺少选项、或 Mihomo 不认识的节点。

    分享链接与 Mihomo 的命名不同：链接里的 http 指 H2，tcp + headerType=http 才是
    HTTP 伪装；httpupgrade 在 Mihomo 中是 ws + v2ray-http-upgrade。Mihomo 遇到未知
    network 会静默按 TCP 连接，所以这些映射必须在这里完成。
    """
    network = node.get("network", "tcp")
    path, host = str(path or "").strip(), str(host or "").strip()
    hosts = [item.strip() for item in host.split(",") if item.strip()]
    if network == "tcp" and str(header_type or "").strip().lower() == "http":
        node["network"] = "http"
        http_opts: Dict[str, Any] = {"path": [path or "/"]}
        if hosts:
            http_opts["headers"] = {"Host": hosts}
        node["http-opts"] = http_opts
    elif network == "http":
        node["network"] = network = "h2"
    elif network == "splithttp":
        node["network"] = network = "xhttp"
    if network == "grpc" and path:
        node["grpc-opts"] = {"grpc-service-name": path}
    elif network == "h2":
        h2_opts: Dict[str, Any] = {}
        if hosts:
            h2_opts["host"] = hosts
        if path:
            h2_opts["path"] = path
        if h2_opts:
            node["h2-opts"] = h2_opts
    elif network == "httpupgrade":
        node["network"] = "ws"
        ws_opts: Dict[str, Any] = {}
        if path:
            ws_opts["path"] = path
        if host or ws_default_host:
            ws_opts["headers"] = {"Host": host or ws_default_host}
        ws_opts["v2ray-http-upgrade"] = True
        node["ws-opts"] = ws_opts
    elif network == "xhttp":
        xhttp_opts: Dict[str, Any] = {}
        if path:
            xhttp_opts["path"] = path
        if host:
            xhttp_opts["host"] = host
        mode = str(mode or "").strip()
        if mode:
            xhttp_opts["mode"] = mode
        if xhttp_opts:
            node["xhttp-opts"] = xhttp_opts
    if node.get("network", "tcp") not in SUPPORTED_TRANSPORTS:
        raise ValueError("不支持的传输方式。")


def parse_vmess_node(link: str, display_name: str) -> Dict[str, Any]:
    """parse_vmess_link 保持 v1.2.1 原样；在其结果上补全传输选项。"""
    node = parse_vmess_link(link, display_name)
    content = link[8:].replace("-", "+").replace("_", "/")
    v_obj = json.loads(base64.b64decode(content + "=" * ((4 - len(content) % 4) % 4), validate=True).decode("utf-8"))
    # VMess 分享链接用 path 字段承载 gRPC serviceName，type 字段承载 TCP 伪装类型。
    add_transport_opts(node, v_obj.get("path"), v_obj.get("host"), header_type=v_obj.get("type"),
                       mode=v_obj.get("mode"), ws_default_host=node["server"])
    return node


def parse_vless_node(link: str, display_name: str) -> Dict[str, Any]:
    """parse_vless_link 保持 v1.2.1 原样；在其结果上补全 flow、证书校验与传输选项。"""
    node = parse_vless_link(link, display_name)
    qs = _query_first(urllib.parse.urlparse(link).query)

    def get_qs(key: str) -> str:
        return qs.get(key, "")

    if node.get("tls"):
        if get_qs("sni"):
            node["servername"] = get_qs("sni")
        if "reality-opts" in node:
            if get_qs("pbk"):
                node["reality-opts"]["public-key"] = get_qs("pbk")
            if get_qs("sid"):
                node["reality-opts"]["short-id"] = get_qs("sid")
    if node.get("network") == "ws" and "ws-opts" in node:
        # parse_vless_link uses parse_qs (which turns '+' into ' '); restore literal '+'.
        if get_qs("path"):
            node["ws-opts"]["path"] = get_qs("path")
        if get_qs("host"):
            node["ws-opts"]["headers"] = {"Host": get_qs("host")}
    if get_qs("flow"):
        node["flow"] = get_qs("flow")
    if node.get("tls") and "1" in (get_qs("allowInsecure"), get_qs("insecure")):
        node["skip-cert-verify"] = True
    add_transport_opts(node, get_qs("serviceName") or get_qs("path"), get_qs("host"),
                       header_type=get_qs("headerType"), mode=get_qs("mode"))
    return node


def _trojan_host(value: str) -> bool:
    """Validate a literal or DNS name offline; never resolve it."""
    if not value or any(c.isspace() or ord(c) < 32 or ord(c) == 127 or c in '%/\\@?#' for c in value):
        return False
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        if ':' in value or re.fullmatch(r'[0-9.]+', value):
            return False
    try:
        ascii_name = (value[:-1] if value.endswith('.') else value).encode('idna').decode('ascii')
    except UnicodeError:
        return False
    return len(ascii_name) <= 253 and all(
        re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?', label)
        for label in ascii_name.split('.'))


def validate_trojan_options(node: Dict[str, Any]) -> None:
    """Small, explicit import contract for the pinned Mihomo TCP/WS subset."""
    allowed = {'name', 'type', 'server', 'port', 'password', 'udp', 'skip-cert-verify',
               'sni', 'network', 'ws-opts', 'alpn', 'client-fingerprint'}
    invalid = 'Trojan 配置无效或包含不支持的选项。'
    if (set(node) - allowed or not isinstance(node.get('password'), str)
            or node['password'] == '' or node.get('network', 'tcp') not in ('tcp', 'ws')):
        raise ValueError(invalid)
    for field in ('udp', 'skip-cert-verify'):
        if field in node and type(node[field]) is not bool:
            raise ValueError(invalid)
    if 'sni' in node and (not isinstance(node['sni'], str) or not _trojan_host(node['sni'])):
        raise ValueError(invalid)
    if 'client-fingerprint' in node and (not isinstance(node['client-fingerprint'], str)
                                         or not node['client-fingerprint'].strip()):
        raise ValueError(invalid)
    if 'alpn' in node and (not isinstance(node['alpn'], list) or not node['alpn']
                          or any(not isinstance(v, str) or not v.strip() for v in node['alpn'])):
        raise ValueError(invalid)
    if 'ws-opts' in node:
        opts = node['ws-opts']
        if node.get('network') != 'ws' or not isinstance(opts, dict) or set(opts) - {'path', 'headers'}:
            raise ValueError(invalid)
        if 'path' in opts and (not isinstance(opts['path'], str) or not opts['path'].startswith('/')
                              or any(ord(c) < 32 or ord(c) == 127 for c in opts['path'])):
            raise ValueError(invalid)
        if 'headers' in opts:
            headers = opts['headers']
            if (not isinstance(headers, dict) or set(headers) != {'Host'}
                    or not isinstance(headers['Host'], str) or not _trojan_host(headers['Host'])):
                raise ValueError(invalid)


TROJAN_QUERY_KEYS = ('type', 'security', 'sni', 'peer', 'path', 'host',
                     'fp', 'alpn', 'allowInsecure', 'insecure', 'headerType')


def parse_trojan_link(link: str, display_name: str) -> Dict[str, Any]:
    """Offline, unambiguous URI parsing; password is percent-decoded exactly once."""
    invalid = 'Trojan 链接无效或包含不支持的参数。'
    try:
        if (not link.startswith('trojan://') or any(c.isspace() or ord(c) < 32 or ord(c) == 127
                                                    or c == '\\' for c in link)
                or re.search(r'%(?![0-9a-fA-F]{2})', link)):
            raise ValueError
        parsed = urllib.parse.urlsplit(link)
        if (parsed.scheme != 'trojan' or parsed.netloc.count('@') != 1 or parsed.path
                or parsed.password is not None or not parsed.username or not parsed.hostname):
            raise ValueError
        server = parsed.hostname
        authority = parsed.netloc[parsed.netloc.index('@') + 1:]
        if authority.startswith('[') and (':' not in server or not re.fullmatch(r'\[[^\[\]]+\]:[0-9]+', authority)):
            raise ValueError
        if not _trojan_host(server):
            raise ValueError
        password = urllib.parse.unquote(parsed.username, errors='strict')
        if password == '':
            raise ValueError
        node = dict(name=display_name, type='trojan', server=server, port=parse_port(parsed.port),
                    password=password, udp=True, **{'skip-cert-verify': False})
        pairs = _parse_uri_query(parsed.query, strict=True, max_fields=16)
        query = {}
        for key, value in pairs:
            if key not in TROJAN_QUERY_KEYS or key in query or not value:
                raise ValueError
            query[key] = value
        network = query.get('type', 'tcp')
        if network not in ('tcp', 'ws') or query.get('security', 'tls') != 'tls':
            raise ValueError
        # Common client-export fields: fp/alpn map to Mihomo options, the
        # insecure flags map to skip-cert-verify, headerType=none is a no-op.
        if query.get('headerType', 'none') != 'none':
            raise ValueError
        insecure = {query[key] for key in ('allowInsecure', 'insecure') if key in query}
        if insecure - {'0', '1'} or len(insecure) > 1:
            raise ValueError
        if insecure:
            node['skip-cert-verify'] = insecure == {'1'}
        if 'fp' in query:
            node['client-fingerprint'] = query['fp']
        if 'alpn' in query:
            node['alpn'] = query['alpn'].split(',')
        if 'sni' in query and 'peer' in query and query['sni'] != query['peer']:
            raise ValueError
        sni = query.get('sni', query.get('peer'))
        if sni is not None:
            node['sni'] = sni
        if network == 'ws':
            node['network'] = 'ws'
            node['ws-opts'] = {'path': query.get('path', '/')}
            if 'host' in query:
                node['ws-opts']['headers'] = {'Host': query['host']}
        elif 'path' in query or 'host' in query:
            raise ValueError
        # Trojan always uses TLS in v1.19.31; no VLESS tls/servername switch.
        validate_trojan_options(node)
        return node
    except (ValueError, TypeError, UnicodeError):
        raise ValueError(invalid) from None


class SSValidationError(ValueError):
    """Only fixed diagnostics may cross the Shadowsocks preview boundary."""
    def __init__(self, code='invalid'):
        messages = {
            'invalid': 'Shadowsocks 链接或配置无效，请检查编码、必填字段及端口。',
            'plugin': 'Shadowsocks 插件及混淆选项不受支持。',
            'query': 'Shadowsocks URI query 参数不受支持。',
        }
        super().__init__(messages.get(code, messages['invalid']))


def validate_ss_options(node: Dict[str, Any]) -> None:
    """Keep safe plain extra fields; do not accept plugin/obfs configurations."""
    for key in node:
        normalized = key.lower().replace('_', '-')
        if (normalized in ('plugin', 'obfs', 'simple-obfs', 'v2ray-plugin', 'sip003')
                or normalized.startswith(('plugin-', 'obfs-'))):
            raise SSValidationError('plugin')
    if any(not isinstance(node.get(field), str) or node[field] == '' for field in ('cipher', 'password')):
        raise SSValidationError()
    if 'udp' in node and type(node['udp']) is not bool:
        raise SSValidationError()


def _ss_base64(value: str) -> str:
    # Strict alphabet/padding; no guessed alternate decoding after a failure.
    value = urllib.parse.unquote(value, errors='strict')
    if not re.fullmatch(r'[A-Za-z0-9+/_-]+={0,2}', value) or '=' in value and len(value) % 4:
        raise ValueError
    return base64.b64decode(value + '=' * (-len(value) % 4), altchars=b'-_', validate=True).decode('utf-8')


def _ss_endpoint(authority: str, optional_slash: bool):
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 or c == '\\' for c in authority):
        raise ValueError
    parsed = urllib.parse.urlsplit('//' + authority)
    if (parsed.username is not None or parsed.query or parsed.fragment
            or parsed.path not in (('', '/') if optional_slash else ('',))):
        raise ValueError
    server = parsed.hostname
    if not server or not _trojan_host(server):
        raise ValueError
    if parsed.netloc.startswith('[') and (':' not in server or not re.fullmatch(
            r'\[[^\[\]]+\]:[0-9]+', parsed.netloc)):
        raise ValueError
    return server, parse_port(parsed.port)


def parse_ss_link(link: str, display_name: str) -> Dict[str, Any]:
    """SIP002 encoded/plain userinfo plus requested legacy full Base64 authority."""
    try:
        if (not link.startswith('ss://') or any(c.isspace() or ord(c) < 32 or ord(c) == 127
                                                or c == '\\' for c in link)
                or re.search(r'%(?![0-9a-fA-F]{2})', link)):
            raise ValueError
        payload, _, fragment = link[5:].partition('#')
        urllib.parse.unquote(fragment, errors='strict')  # Validate even with a manual name.
        payload, has_query, query = payload.partition('?')
        if has_query:
            pairs = urllib.parse.parse_qsl(query, keep_blank_values=True, errors='strict', max_num_fields=16)
            if any(key.lower().replace('_', '-').startswith(('plugin', 'obfs', 'simple-obfs', 'v2ray-plugin', 'sip003'))
                   for key, _ in pairs):
                raise SSValidationError('plugin')
            raise SSValidationError('query')
        if '@' in payload:
            # One bounded authority split also permits standard Base64 '/' in userinfo.
            # Plain userinfo must percent-encode reserved '@' and '/' characters.
            userinfo, _, authority = payload.rpartition('@')
            if not userinfo or '@' in userinfo:
                raise ValueError
            server, port = _ss_endpoint(authority, True)
            if ':' in userinfo:
                parsed = urllib.parse.urlsplit('ss://' + userinfo + '@placeholder.invalid:443')
                if parsed.path or parsed.password is None or not parsed.username:
                    raise ValueError
                cipher = urllib.parse.unquote(parsed.username, errors='strict')
                password = urllib.parse.unquote(parsed.password, errors='strict')
            else:
                credentials = re.fullmatch(r'([^:]+):(.*)', _ss_base64(userinfo), re.DOTALL)
                if not credentials:
                    raise ValueError
                cipher, password = credentials.groups()
        else:
            # Greedy password ends at the last '@', not the first; ':'/'/' stay data.
            legacy = re.fullmatch(r'([^:]+):(.*)@([^@]+)', _ss_base64(payload), re.DOTALL)
            if not legacy:
                raise ValueError
            cipher, password, authority = legacy.groups()
            server, port = _ss_endpoint(authority, False)
        node = dict(name=display_name, type='ss', server=server, port=port,
                    cipher=cipher, password=password, udp=True)
        validate_ss_options(node)
        return node
    except SSValidationError:
        raise
    except (ValueError, TypeError, UnicodeError):
        raise SSValidationError() from None


class Hysteria2ValidationError(ValueError):
    """A fixed diagnostic; never carry URI, auth or obfuscation credentials."""
    def __init__(self):
        super().__init__('Invalid Hysteria2 URI or configuration. Check supported fields, encoding and ports.')


def hysteria2_ports(value: str) -> Tuple[int, str]:
    """Official comma/range syntax, bounded by the pinned engine's 28 segments."""
    if not isinstance(value, str) or not value or len(value) > 512:
        raise Hysteria2ValidationError()
    segments = value.split(',', 28)
    if len(segments) > 28:
        raise Hysteria2ValidationError()
    normalized, first, total = [], None, 0
    for segment in segments:
        if not re.fullmatch(r'[0-9]+(?:-[0-9]+)?', segment):
            raise Hysteria2ValidationError()
        ends = segment.split('-', 1)
        start, end = parse_port(ends[0]), parse_port(ends[-1])
        if start > end:
            raise Hysteria2ValidationError()
        total += end - start + 1
        if total > 65535:
            raise Hysteria2ValidationError()
        if first is None:
            first = start
        normalized.append(str(start) + ('-' + str(end) if len(ends) == 2 else ''))
    return first, ','.join(normalized)


def validate_hysteria2_options(node: Dict[str, Any]) -> None:
    """Explicit safe subset of Mihomo v1.19.31 Hysteria2Option, offline only."""
    try:
        allowed = {'name', 'type', 'server', 'port', 'ports', 'hop-interval', 'password',
                   'udp', 'obfs', 'obfs-password', 'sni', 'skip-cert-verify',
                   'fingerprint', 'alpn', 'up', 'down'}
        if (set(node) - allowed or node.get('type') != 'hysteria2'
                or not isinstance(node.get('name'), str) or not node['name'].strip()
                or not isinstance(node.get('server'), str) or not _trojan_host(node['server'])):
            raise ValueError
        if 'port' in node:
            if type(node['port']) is not int:
                raise ValueError
            parse_port(node['port'])
        elif 'ports' not in node:
            raise ValueError
        if 'ports' in node:
            hysteria2_ports(node['ports'])
        if 'password' in node and not isinstance(node['password'], str):
            raise ValueError
        for field in ('udp', 'skip-cert-verify'):
            if field in node and type(node[field]) is not bool:
                raise ValueError
        if 'sni' in node and (not isinstance(node['sni'], str) or not _trojan_host(node['sni'])):
            raise ValueError
        if 'obfs' in node:
            if (node['obfs'] not in ('salamander', 'gecko')
                    or not isinstance(node.get('obfs-password'), str) or node['obfs-password'] == ''):
                raise ValueError
        elif 'obfs-password' in node:
            raise ValueError
        if 'fingerprint' in node:
            value = node['fingerprint']
            if (not isinstance(value, str) or len(value) > 256
                    or not re.fullmatch(r'[0-9a-fA-F]{64}|(?:[0-9a-fA-F]{2}:){31}[0-9a-fA-F]{2}', value)):
                raise ValueError
        if 'alpn' in node and (not isinstance(node['alpn'], list) or not node['alpn']
                or len(node['alpn']) > 32 or any(not isinstance(v, str) or not v.strip()
                                               or len(v) > 255 for v in node['alpn'])):
            raise ValueError
        if 'hop-interval' in node:
            value = node['hop-interval']
            if 'ports' not in node or type(value) not in (str, int):
                raise ValueError
            value = str(value)
            if not re.fullmatch(r'[0-9]{1,5}(?:-[0-9]{1,5})?', value):
                raise ValueError
            ends = value.split('-', 1)
            if not 5 <= int(ends[0]) <= int(ends[-1]) <= 86400:
                raise ValueError
        for field in ('up', 'down'):
            if field in node:
                value = node[field]
                if type(value) not in (str, int) or len(str(value)) > 32:
                    raise ValueError
                # Go/RE2 \s is ASCII; Python's \s also accepts Unicode spaces,
                # which the pinned engine would silently treat as zero bandwidth.
                match = re.fullmatch(r'([0-9]+)(?:[ \t\n\f\r]*([KMGT]?)([Bb])ps)?', str(value))
                if not match or int(match[1]) <= 0:
                    raise ValueError
                multiplier = 1000 ** ('KMGT'.find(match[2]) + 1) if match[2] else 1
                if match[2] is None:
                    multiplier = 1000000  # Bare numeric bandwidth is Mbps.
                if int(match[1]) * multiplier > 2**64 - 1:
                    raise ValueError
    except (ValueError, TypeError, UnicodeError):
        raise Hysteria2ValidationError() from None


def parse_hysteria2_link(link: str, display_name: str) -> Dict[str, Any]:
    """Official Hysteria2/HY2 sharing URI mapped to the pinned Mihomo subset."""
    try:
        if (not link.startswith(('hysteria2://', 'hy2://')) or len(link) > 65536
                or any(c.isspace() or ord(c) < 32 or ord(c) == 127 or c == '\\' for c in link)
                or re.search(r'%(?![0-9a-fA-F]{2})', link)):
            raise ValueError
        link.encode('utf-8')  # Reject lone surrogates without exposing them.
        parsed = urllib.parse.urlsplit(link)
        if parsed.path not in ('', '/') or parsed.netloc.count('@') > 1:
            raise ValueError
        urllib.parse.unquote(parsed.fragment, errors='strict')
        userinfo, separator, authority = parsed.netloc.rpartition('@')
        if not separator:
            authority = parsed.netloc
        # Avoid urllib.port, which cannot parse official multi-port addresses.
        if authority.startswith('['):
            match = re.fullmatch(r'\[([^\[\]]+)\](?::([^:]+))?', authority)
            if not match or ':' not in match[1]:
                raise ValueError
        else:
            match = re.fullmatch(r'([^:\[\]]+)(?::([^:]+))?', authority)
            if not match:
                raise ValueError
        server, ports = match.groups()
        if not _trojan_host(server):
            raise ValueError
        port, expression = hysteria2_ports(ports) if ports is not None else (443, '443')
        node = dict(name=display_name, type='hysteria2', server=server, port=port,
                    udp=True, **{'skip-cert-verify': False})
        if separator:
            node['password'] = urllib.parse.unquote(userinfo, errors='strict')
        if ports is not None and (',' in ports or '-' in ports):
            node['ports'] = expression
        if len(parsed.query) > 16384:
            raise ValueError
        query = {}
        for field in parsed.query.split('&', 5) if parsed.query else []:
            key, equal, value = field.partition('=')
            key = urllib.parse.unquote(key, errors='strict')
            value = urllib.parse.unquote(value, errors='strict')
            if (not equal or key not in ('obfs', 'obfs-password', 'sni', 'insecure', 'pinSHA256')
                    or key in query or value == '' or len(value) > 4096):
                raise ValueError
            query[key] = value
        for uri_key, yaml_key in (('sni', 'sni'), ('obfs', 'obfs'),
                                  ('obfs-password', 'obfs-password'), ('pinSHA256', 'fingerprint')):
            if uri_key in query:
                node[yaml_key] = query[uri_key]
        if 'insecure' in query:
            if query['insecure'] not in ('0', '1'):
                raise ValueError
            node['skip-cert-verify'] = query['insecure'] == '1'
        validate_hysteria2_options(node)
        return node
    except (ValueError, TypeError, UnicodeError):
        raise Hysteria2ValidationError() from None


# ==========================================
# 批量处理层
# ==========================================
def node_key(line: str, occurrence: int = 0) -> str:
    # Key the complete input, not its line number: moving rows preserves overrides;
    # changing the URI invalidates them. Never return the URI itself to preview.
    return hashlib.sha256(line.strip().encode()).hexdigest() + ':' + str(occurrence)


def split_node_input(line: str, line_num: int):
    segments = line.split('|')
    # Remarks often contain '|' ("HK | 01"). The link starts at the first segment
    # with a supported scheme; everything after it belongs to the link.
    start = next((index for index, segment in enumerate(segments)
                  if segment.strip().startswith(SUPPORTED_URI_SCHEMES)), None)
    if start is not None and start <= 2:
        parts = [part.strip() for part in segments[:start]] + ['|'.join(segments[start:]).strip()]
    else:
        parts = [part.strip() for part in line.split('|', 2)]
    if len(parts) == 3:
        code, name, link = parts
        code = normalize_country_code(code)
        if code not in COUNTRY_MAPPING:
            raise ValueError('不支持的国家代码。请使用 ISO alpha-2 或 UNKNOWN。')
        if not name:
            raise ValueError('节点名称不能为空。')
        return code, name, link, 'Manual'
    if len(parts) == 2:
        name, link = parts
        if not name:
            raise ValueError('节点名称不能为空。')
    else:
        link = parts[0]
        name = ''
        try:
            if link.startswith(('trojan://', 'ss://', 'hysteria2://', 'hy2://')):
                name = urllib.parse.unquote(urllib.parse.urlsplit(link).fragment, errors='strict')
            elif link.startswith('vless://'):
                name = urllib.parse.unquote(urllib.parse.urlsplit(link).fragment)
            elif link.startswith('vmess://'):
                payload, _, fragment = link[8:].partition('#')
                payload += '=' * ((4 - len(payload) % 4) % 4)
                obj = json.loads(base64.b64decode(payload, altchars=b'-_', validate=True).decode())
                name = urllib.parse.unquote(fragment) or obj.get('ps', '')
        except Exception:
            raise ValueError('节点解析失败，请检查链接格式、必填字段及端口范围。') from None
        if not isinstance(name, str):
            name = ''
        name = name.strip() or f'Node-{line_num:02d}'
    code = detect_country(name)
    return code, name, link, 'Unknown' if code == 'UNKNOWN' else 'Name Detection'


def parse_node_line(line: str, line_num: int = 1, override=None, country_lookup=None) -> Tuple[str, Dict[str, Any], Dict[str, str]]:
    code, raw_name, link, source = split_node_input(line, line_num)
    if override:
        if 'name' in override:
            raw_name = override['name'].strip()
            if not raw_name:
                raise ValueError('节点名称不能为空。')
            if source != 'Manual':
                code = detect_country(raw_name)
                source = 'Unknown' if code == 'UNKNOWN' else 'Name Detection'
        if 'country' in override:
            code = normalize_country_code(override['country'])
            if code not in COUNTRY_MAPPING:
                raise ValueError('不支持的国家代码。')
            source = 'Manual'
    if not link.startswith(SUPPORTED_URI_SCHEMES):
        # Preserve historical error bytes for existing consumers and parser goldens.
        # The shared UI and protocol manual advertise the expanded accepted set.
        raise ValueError('协议不支持，仅接受 vmess:// 或 vless://。')
    display_name = build_display_name(code, raw_name)
    try:
        node = (parse_vmess_node(link.split('#', 1)[0], display_name) if link.startswith('vmess://')
                else parse_ss_link(link, display_name) if link.startswith('ss://')
                else parse_trojan_link(link, display_name) if link.startswith('trojan://')
                else parse_hysteria2_link(link, display_name) if link.startswith(('hysteria2://', 'hy2://'))
                else parse_vless_node(link, display_name))
    except (SSValidationError, Hysteria2ValidationError) as error:
        raise ValueError(str(error)) from None
    except Exception:
        raise ValueError('节点解析失败，请检查链接格式、必填字段及端口范围。') from None
    if code == 'UNKNOWN' and source != 'Manual' and country_lookup is not None:
        assisted = country_lookup.country(node['server'])
        if assisted:
            code, source = assisted, 'GeoIP'
            display_name = build_display_name(code, raw_name)
            node['name'] = display_name
    return display_name, node, dict(code=code, group=COUNTRY_MAPPING[code]['group'],
                                    source=source, raw_name=raw_name)


def preview_name(name: str, credential: str = '') -> str:
    """Do not echo a credential even if it was embedded in a user-provided remark."""
    name = re.sub(r'(?i)(?:vmess|vless|trojan|ss|hysteria2|hy2)://\S+', '[link hidden]', name)
    if credential:
        name = name.replace(credential, '[password hidden]')
        if credential.strip() and credential.strip() != credential:
            name = name.replace(credential.strip(), '[password hidden]')
    return re.sub(r'(?i)\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b', '[UUID hidden]', name)


def parse_batch_nodes(text: str, overrides=None, country_lookup=None) -> Dict[str, Any]:
    result = dict(nodes=[], node_names=[], countries=[], errors=[], preview=[])
    seen_names, occurrences = set(), {}
    overrides = overrides or {}
    for idx, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        occurrence = occurrences.get(line, 0)
        occurrences[line] = occurrence + 1
        key = node_key(line, occurrence)
        record = dict(key=key, line=idx, name='', country='UNKNOWN', protocol='—',
                      status='Error', source='Unknown', message='')
        try:
            display_name, node, info = parse_node_line(line, idx, overrides.get(key), country_lookup)
            credential = node.get('password', '') if node['type'] in ('trojan', 'ss', 'hysteria2') else ''
            shown_name = preview_name(info['raw_name'], credential)
            if node['type'] == 'hysteria2':
                shown_name = preview_name(shown_name, node.get('obfs-password', ''))
            record.update(name=shown_name, country=info['code'],
                          protocol='Hysteria2' if node['type'] == 'hysteria2' else node['type'].upper(), source=info['source'])
            if display_name in seen_names:
                raise ValueError('节点名称重复，请修改名称以防止冲突。')
            seen_names.add(display_name)
            result['nodes'].append(node)
            result['node_names'].append(display_name)
            result['countries'].append(dict(node_name=display_name, code=info['code'], group=info['group']))
            record['status'] = 'Warning' if info['code'] == 'UNKNOWN' else 'Ready'
            if record['status'] == 'Warning':
                record['message'] = 'Country Unknown — choose a country or generate as 其他节点.'
        except (ValueError, TypeError, AttributeError) as error:
            # Only fixed parser messages may be shown. Invalid override types are rejected.
            message = str(error) if isinstance(error, ValueError) else '手工修改格式无效。'
            record['message'] = message
            result['errors'].append(f'第 {idx} 行错误：{message}')
        result['preview'].append(record)
    return result


# ==========================================
# 独立测试模块
# ==========================================
if __name__ == "__main__":
    fake_vmess_no_host = (
        "eyJhZGQiOiIxLjEuMS4xIiwicG9ydCI6IjQ0MyIsImlkIjoiMDAwMC0wMDAwIiw"
        "iYWlkIjoiMCIsIm5ldCI6IndzIn0="
    )

    test_input = f"""
    US | Tim-GIA | vmess://{fake_vmess_no_host}
    HK | 🇭🇰 GIA | vless://1234-5678@2.2.2.2:443?type=ws&security=reality&sni=test.example&pbk=abcd&sid=1234&path=%2Fapi#ignored_name
    XX | ErrorCode | vmess://invalid
    TW | Tim-GIA | vmess://{fake_vmess_no_host}
    """

    parsed_result = parse_batch_nodes(test_input)
    print(json.dumps(parsed_result, indent=2, ensure_ascii=False))
