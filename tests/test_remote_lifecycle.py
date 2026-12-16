import argparse
import io
import json
from pathlib import Path
import subprocess
import tarfile

import pytest
from conftest import local_guard_copy

from scripts import remote_lifecycle as life


def archive(path, version='1.0.1', extra=None, overrides=None):
    entries = {'VERSION': version + '\n', 'app.py': '', 'requirements.txt': '',
               'install.sh': '#!/bin/bash\n', 'update.sh': '#!/bin/bash\n', 'uninstall.sh': '#!/bin/bash\n',
               'scripts/deploy-common.sh': '#!/bin/bash\n', 'core/security.py': '', 'core/version.py': ''}
    entries.update(overrides or {})
    with tarfile.open(path, 'w:gz') as output:
        for name, data in entries.items():
            data = data.encode()
            member = tarfile.TarInfo('project/' + name)
            member.size = len(data)
            output.addfile(member, io.BytesIO(data))
        if extra:
            output.addfile(extra)


@pytest.fixture
def harness(tmp_path, monkeypatch, isolated_guard):
    monkeypatch.setattr(life.os, 'geteuid', lambda: 0)
    installed = tmp_path / 'installed'
    installed.mkdir()
    (installed / 'app.py').write_text('old')
    (installed / 'VERSION').write_text('1.0.0\n')
    (installed / 'state').mkdir()
    (installed / 'state/keep').write_text('keep')
    calls, executed, temporary = [], [], []
    versions = {}
    def fetch(url, path):
        calls.append(url)
        temporary.append(path.parent)
        if url.endswith('/latest') or '/releases/tags/' in url:
            tag = url.rsplit('/', 1)[1]
            if tag == 'latest':
                tag = 'v1.0.1'
            path.write_text(json.dumps(dict(tag_name=tag, draft=False, prerelease=False)))
        elif '/commits/' in url:
            import hashlib
            version = url.rsplit('/', 1)[1][1:]
            commit = hashlib.sha1(version.encode()).hexdigest()
            versions[commit] = version
            path.write_text(json.dumps({'sha': commit}))
        else:
            archive(path, versions[url.rsplit('/', 1)[1]])
    def execute(root, mode, metadata):
        executed.append((root, mode))
        (installed / 'VERSION').write_bytes((root / 'VERSION').read_bytes())
    args = argparse.Namespace(version=None, allow_downgrade=False, resolve_only=False)
    return installed, calls, executed, temporary, fetch, execute, args


@pytest.mark.parametrize('mode, pin', [('install', None), ('install', 'v1.2.0'), ('update', None), ('update', '1.2.0')])
def test_latest_and_pinned_exact_tag_download(harness, mode, pin):
    installed, calls, executed, temporary, fetch, execute, args = harness
    args.version = pin
    tag = life.run_lifecycle(mode, args, installed, fetch, execute)
    assert tag == ('v1.2.0' if pin else 'v1.0.1')
    info = life.read_install_info(installed)
    assert info['channel'] == 'stable' and info['tag'] == tag
    assert calls[-1].endswith('/tar.gz/' + info['commit'])
    assert '/commits/' + tag in calls[-2]
    assert all('/main' not in url for url in calls)
    assert executed[0][1] == mode
    assert (installed / 'VERSION').read_text() == tag[1:] + '\n'
    assert (installed / 'state/keep').read_text() == 'keep'
    assert all(not path.exists() for path in temporary)


def test_already_current_and_legacy_without_version(harness, capsys):
    installed, calls, executed, _, fetch, execute, args = harness
    (installed / 'VERSION').write_text('1.0.1\n')
    life.run_lifecycle('update', args, installed, fetch, execute)
    assert not executed and len(calls) == 1
    assert 'Already up to date.' in capsys.readouterr().out
    (installed / 'VERSION').unlink()
    life.run_lifecycle('update', args, installed, fetch, execute)
    assert executed and 'legacy' in capsys.readouterr().out


def test_downgrade_requires_explicit_option(harness):
    installed, calls, executed, _, fetch, execute, args = harness
    (installed / 'VERSION').write_text('2.0.0\n')
    with pytest.raises(life.LifecycleError, match='Downgrade'):
        life.run_lifecycle('update', args, installed, fetch, execute)
    assert not executed and len(calls) == 1
    args.allow_downgrade = True
    life.run_lifecycle('update', args, installed, fetch, execute)
    assert (installed / 'VERSION').read_text() == '1.0.1\n'


def test_resolve_only_needs_no_root_or_installation(harness, monkeypatch):
    installed, calls, executed, _, fetch, execute, args = harness
    monkeypatch.setattr(life.os, 'geteuid', lambda: 501)
    args.resolve_only = True
    assert life.run_lifecycle('install', args, installed, fetch, execute) == 'v1.0.1'
    assert not executed and len(calls) == 1


@pytest.mark.parametrize('response', ['not-json', '{}', '[]', '{"tag_name":1,"draft":false,"prerelease":false}',
                                    '{"tag_name":"main","draft":false,"prerelease":false}',
                                    '{"tag_name":"v1.0.1","draft":true,"prerelease":false}',
                                    '{"tag_name":"v1.0.1","draft":false,"prerelease":true}'])
def test_malformed_release_safe_no_fallback(harness, response):
    installed, calls, executed, temporary, _, execute, args = harness
    def fetch(url, path):
        calls.append(url)
        temporary.append(path.parent)
        path.write_text(response)
    with pytest.raises(life.LifecycleError):
        life.run_lifecycle('update', args, installed, fetch, execute)
    assert len(calls) == 1 and not executed
    assert all(not path.exists() for path in temporary)
    assert (installed / 'VERSION').read_text() == '1.0.0\n'


@pytest.mark.parametrize('status, code', [('404', 22), ('403', 22), ('429', 22), ('000', 28)])
def test_http_failures_and_timeout_are_explicit(tmp_path, monkeypatch, status, code):
    monkeypatch.setattr(life.subprocess, 'run', lambda *a, **kw: subprocess.CompletedProcess(a, code, status, 'secret'))
    with pytest.raises(life.LifecycleError, match='no main fallback') as error:
        life.download('https://api.github.com/example', tmp_path / 'response')
    assert 'secret' not in str(error.value)


@pytest.mark.parametrize('failure', ['network', 'invalid', 'version', 'traversal', 'symlink'])
def test_archive_failure_never_executes_and_cleans_up(harness, failure):
    installed, calls, executed, temporary, original, execute, args = harness
    def fetch(url, path):
        if '/releases/' in url or '/commits/' in url:
            return original(url, path)
        temporary.append(path.parent)
        if failure == 'network':
            raise life.LifecycleError('download failure')
        if failure == 'invalid':
            path.write_text('not an archive')
        elif failure == 'version':
            archive(path, '9.9.9')
        else:
            member = tarfile.TarInfo('project/../../outside' if failure == 'traversal' else 'project/link')
            if failure == 'symlink':
                member.type, member.linkname = tarfile.SYMTYPE, '/etc/passwd'
            archive(path, extra=member)
    with pytest.raises(life.LifecycleError):
        life.run_lifecycle('update', args, installed, fetch, execute)
    assert not executed
    assert (installed / 'VERSION').read_text() == '1.0.0\n'
    assert (installed / 'state/keep').read_text() == 'keep'
    assert all(not path.exists() for path in temporary)


def test_bootstrap_shell_executes_without_local_repository(tmp_path):
    """Run the actual standalone script with a fake curl, no network or /opt writes."""
    import os
    from conftest import ROOT
    commands = tmp_path / 'bin'
    commands.mkdir()
    curl = commands / 'curl'
    curl.write_text('''#!/usr/bin/env python3
import sys
from pathlib import Path
Path(sys.argv[sys.argv.index('--output') + 1]).write_text('{"tag_name":"v9.8.7","draft":false,"prerelease":false}')
print('200', end='')
''')
    curl.chmod(0o700)
    for mode in ('install', 'update', 'uninstall'):
        result = subprocess.run(['bash', str(ROOT / f'remote-{mode}.sh'), '--resolve-only'], cwd=tmp_path,
                                env=dict(os.environ, PATH=str(commands) + os.pathsep + os.environ['PATH']),
                                text=True, capture_output=True)
        assert result.returncode == 0, result.stderr
        assert 'Resolved stable: v9.8.7' in result.stdout


@pytest.mark.parametrize('channel', ['stable', 'main'])
def test_remote_update_bootstrap_propagates_health_failure(tmp_path, channel):
    """Run generated curl|bash entrypoint, real Python dispatch and a failing child.

    Only the root guard/install path and external downloads are replaced. No
    developer system paths or accounts are used, and no remote network is needed.
    """
    import os
    import sys
    from conftest import ROOT
    installed = tmp_path / 'installed'
    installed.mkdir()
    (installed / 'app.py').write_text('old')
    (installed / 'VERSION').write_text('1.0.0\n')
    package = tmp_path / 'source.tar.gz'
    archive(package, overrides={'update.sh': '#!/bin/bash\necho "Health check FAILED" >&2\nexit 1\n'})
    commands = tmp_path / 'bin'
    commands.mkdir()
    (commands / 'python3').symlink_to(sys.executable)
    curl = commands / 'curl'
    curl.write_text('''#!/usr/bin/env python3
import json, os, shutil, sys
from pathlib import Path
destination = Path(sys.argv[sys.argv.index('--output') + 1])
url = sys.argv[-1]
if '/releases/' in url:
    destination.write_text(json.dumps(dict(tag_name='v1.0.1', draft=False, prerelease=False)))
elif '/commits/' in url:
    destination.write_text(json.dumps(dict(sha='a'*40)))
elif '/git/ref/heads/main' in url:
    destination.write_text(json.dumps(dict(ref='refs/heads/main', object=dict(type='commit', sha='a'*40))))
else:
    shutil.copyfile(os.environ['TEST_ARCHIVE'], destination)
print('200', end='')
''')
    curl.chmod(0o700)
    script = (ROOT / 'remote-update.sh').read_text()
    assert "INSTALL_DIR = Path('/opt/clash-yaml-manager')" in script
    assert 'os.geteuid() != 0' in script
    script = script.replace("INSTALL_DIR = Path('/opt/clash-yaml-manager')", f'INSTALL_DIR = Path({str(installed)!r})')
    script = script.replace('os.geteuid() != 0', 'False')
    script = local_guard_copy(script, tmp_path / 'deployment-guard')
    result = subprocess.run(['bash', '-s', '--', '--channel', channel], input=script,
                            cwd=tmp_path, env=dict(os.environ, TEST_ARCHIVE=str(package),
                                PATH=str(commands) + os.pathsep + os.environ['PATH']),
                            text=True, capture_output=True, timeout=10)
    assert result.returncode != 0
    assert 'Health check FAILED' in result.stderr
    assert 'Update complete' not in result.stdout and '升级完成' not in result.stdout
    assert 'Installed build: 1.0.1' not in result.stdout
    assert (installed / 'VERSION').read_text() == '1.0.0\n'
    assert not (installed / 'INSTALLATION.json').exists()



@pytest.mark.parametrize('pin', [None, 'v1.2.0'])
def test_remote_uninstall_runs_under_guard_and_handles_deleted_install_dir(harness, pin, capsys):
    import shutil
    from scripts import deployment_guard as guard
    installed, calls, executed, temporary, fetch, _, args = harness
    args.version = pin
    guard_held = []
    def execute(root, mode, metadata):
        assert mode == 'uninstall' and metadata is None
        assert (root / 'uninstall.sh').is_file()
        # The deployment guard must be held while uninstall runs.
        with pytest.raises(guard.DeploymentGuardError, match='CONFLICT'):
            guard.guard_acquire()
        guard_held.append(True)
        shutil.rmtree(installed)  # Simulate user choosing to remove /opt/clash-yaml-manager.
        executed.append((root, mode))
    tag = life.run_lifecycle('uninstall', args, installed, fetch, execute)
    assert tag == ('v1.2.0' if pin else 'v1.0.1')
    assert guard_held == [True] and len(executed) == 1
    assert not installed.exists()
    assert f'Uninstall complete: {tag}' in capsys.readouterr().out
    assert all(not path.exists() for path in temporary)
    with guard.held_deployment_guard():
        pass  # Guard was released cleanly after uninstall.


def test_remote_uninstall_rejects_allow_downgrade_and_allows_resolve_only(harness, monkeypatch):
    installed, _, executed, _, fetch, execute, args = harness
    with pytest.raises(SystemExit) as error:
        life.main(['uninstall', '--allow-downgrade'])
    assert error.value.code == 2
    monkeypatch.setattr(life.os, 'geteuid', lambda: 501)
    args.resolve_only = True
    assert life.run_lifecycle('uninstall', args, installed, fetch, execute) == 'v1.0.1'
    assert not executed


def test_remote_manage_resolve_only_and_menu_actions(harness, monkeypatch, capsys):
    installed, _, executed, _, fetch, execute, args = harness
    args.action = None
    # --resolve-only works without root and executes nothing.
    monkeypatch.setattr(life.os, 'geteuid', lambda: 501)
    args.resolve_only = True
    assert life.run_manage(args, installed, fetch, execute) == 'v1.0.1'
    assert not executed
    # Non-root without --resolve-only is refused.
    args.resolve_only = False
    with pytest.raises(life.LifecycleError, match='sudo/root'):
        life.run_manage(args, installed, fetch, execute)
    # Root interactive menu: 0 quits cleanly.
    monkeypatch.setattr(life.os, 'geteuid', lambda: 0)
    commands_run = []
    def fake_runner(cmd, **kwargs):
        commands_run.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout='active\n', stderr='')
    assert life.run_manage(args, installed, fetch, execute, runner=fake_runner, prompt_reader=lambda _: '0') == 'quit'
    out = capsys.readouterr().out
    assert 'Clash YAML Manager 管理選單' in out and '已安裝 (1.0.0)' in out
    # Choice 2 dispatches to update lifecycle.
    assert life.run_manage(args, installed, fetch, execute, runner=fake_runner, prompt_reader=lambda _: '2') == 'v1.0.1'
    assert executed and executed[-1][1] == 'update'
    # Direct actions: status, restart, https.
    (installed / 'httpsctl.sh').write_text('#!/usr/bin/env bash\n')
    for direct in ('status', 'restart', 'https'):
        args.action = direct
        assert life.run_manage(args, installed, fetch, execute, runner=fake_runner) == direct
    assert any(cmd[:2] == ['systemctl', 'restart'] for cmd in commands_run)
    assert any(cmd[:2] == ['bash', str(installed / 'httpsctl.sh')] for cmd in commands_run)
    # Invalid menu choice fails closed.
    args.action = None
    with pytest.raises(life.LifecycleError, match='無效的選項'):
        life.run_manage(args, installed, fetch, execute, runner=fake_runner, prompt_reader=lambda _: '9')
