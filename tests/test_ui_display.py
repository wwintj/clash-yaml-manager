"""Display regressions at the real HTML/API boundary, with legacy bytes retained."""
import io

import pytest
from conftest import post, LINK
from core import parser
from core.ui import display_message


@pytest.mark.parametrize('uri,english', [
    ('PRIVATE-uri', '不支援的協定'),
    ('vless://PRIVATE-invalid', '無法解析節點'),
    ('ss://PRIVATE-invalid?plugin=x', '不支援 Shadowsocks 外掛及混淆選項。'),
    ('ss://PRIVATE-invalid?unexpected=1', '不支援 Shadowsocks URI query 參數。'),
])
def test_parse_api_legacy_bytes_and_generate_traditional_display(logged_in, uri, english):
    legacy = parser.parse_batch_nodes(uri)
    response = post(logged_in, '/parse-nodes', {'batch_nodes': uri})
    assert response.json == {'nodes': legacy['preview'], 'errors': legacy['errors']}
    assert english in display_message(legacy['preview'][0]['message'])
    html = post(logged_in, '/process', {'batch_nodes': uri}, follow_redirects=True).text
    assert f'第 1 行錯誤：{english}' in html
    assert 'PRIVATE-invalid' not in html and 'PRIVATE-uri' not in html


@pytest.mark.parametrize('source,english', [
    ('[PRIVATE-body', 'YAML 格式錯誤'),
    ('proxies: PRIVATE-body\n', 'proxies 必須是清單。'),
    ('proxy-groups: [{name: Test, proxies: PRIVATE-body}]\n', 'proxy-groups 第 1 項的 proxies 必須是字串清單。'),
    ('proxy-groups: [{name: Test, proxies: [PRIVATE-missing]}]\n', '含有無效的節點或策略組引用。'),
])
def test_diff_api_and_generate_same_display_without_private_errors(logged_in, source, english):
    def body():
        return dict(batch_nodes='US|UI Test|'+LINK, country_geoip='off', yaml_source='custom',
                    yaml_file=(io.BytesIO(source.encode()), 'base.yaml'))
    preview = post(logged_in, '/api/preview-yaml-diff', body())
    assert preview.status_code == 400
    generated = post(logged_in, '/process', body())
    assert generated.status_code == 400
    assert english in display_message(preview.json['error'])
    assert display_message(preview.json['error']) in generated.text
    assert 'PRIVATE-body' not in generated.text and 'PRIVATE-missing' not in generated.text


def test_user_country_aliases_special_group_values_and_escaping_unchanged(web, logged_in):
    html = logged_in.get('/').text
    assert 'lang="zh-Hant-TW"' in html
    assert '🇺🇸 US · 美國' in html
    assert 'value="🎥 奈飞节点"' in html and '🎥 Netflix 節點' in html
    for label in ['🎥 Netflix 節點', '📹 YouTube 影片', '💬 AI 平台', '📲 Telegram 訊息', '🎵 TikTok', '🎬 HBO', '🏰 Disney+', '𝕏 X/Twitter']:
        assert f'<span>{label}</span>' in html
    assert 'country_mapping' not in html
    with logged_in.session_transaction() as session:
        session['page_context'] = {'error_messages': ['<img src=x onerror=alert(1)>']}
    html = logged_in.get('/').text
    assert '&lt;img src=x onerror=alert(1)&gt;' in html
    assert '<img src=x onerror=alert(1)>' not in html
    assert parser.parse_batch_nodes('日本|test|'+LINK)['errors'] # Existing ISO-only input semantics.


def test_compound_node_validation_keeps_longest_safe_phrase():
    from core.yaml_utils import validate_new_nodes
    values = dict(name='Test', type='vless', server='example.com', uuid='test', port=0)
    message = next(error for error in validate_new_nodes([values]) if '1–65535' in error)
    assert display_message(message) == '第 1 個節點連接埠必須是 1–65535 的整數。'



def test_failed_generate_400_includes_browser_translation_tables(logged_in):
    response = post(logged_in, '/process', {'batch_nodes': 'vless://bad', 'country_geoip': 'off'})
    assert response.status_code == 400
    assert 'id="ui-display-phrases"' in response.text
    assert 'id="ui-display-labels"' in response.text


def test_parse_nodes_413_returns_json_and_hysteria2_error_translates(web, logged_in):
    assert 'Hysteria2' in display_message(
        'Invalid Hysteria2 URI or configuration. Check supported fields, encoding and ports.')
    assert '不支援的傳輸方式' in display_message('不支持的传输方式。')
    web.app.config['MAX_CONTENT_LENGTH'] = 128
    response = post(logged_in, '/parse-nodes', {'batch_nodes': 'x' * 512})
    assert response.status_code == 413 and response.is_json
    assert '50MB' in display_message(response.json['error'])



def test_bootstrap_is_self_hosted_and_security_headers_are_set(logged_in):
    response = logged_in.get('/')
    assert response.status_code == 200
    assert 'cdn.jsdelivr.net' not in response.text
    assert '/static/vendor/bootstrap@5.3.3/dist/css/bootstrap.min.css' in response.text
    assert '/static/vendor/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js' in response.text
    assert response.headers.get('X-Frame-Options') == 'DENY'
    assert response.headers.get('X-Content-Type-Options') == 'nosniff'
    csp = response.headers.get('Content-Security-Policy', '')
    assert "script-src 'self'" in csp and "frame-ancestors 'none'" in csp
    for asset in ('vendor/bootstrap@5.3.3/dist/css/bootstrap.min.css',
                  'vendor/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js'):
        served = logged_in.get('/static/' + asset)
        assert served.status_code == 200 and len(served.data) > 50_000


def test_simplified_ui_disclosure_and_settings_cli_commands(logged_in):
    home = logged_in.get('/').text
    assert 'id="advanced-options"' in home
    assert '<details id="advanced-options" class="ui-disclosure mt-4">' in home
    assert 'id="generate-result"' not in home  # No empty placeholder table before generating
    assert '使用與安全說明' in home
    settings = logged_in.get('/settings').text
    assert '一鍵維運命令（SSH）' in settings
    assert 'remote-manage.sh' in settings and 'remote-update.sh' in settings and 'remote-uninstall.sh' in settings
    assert 'copy-command-btn' in settings
