"""Stdlib bootstrap embedded into all four curl|bash entrypoints (install/update/uninstall/manage). Stable by default; main requires explicit selection."""
import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

if __name__ == '__main__' and __file__ != '<stdin>':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.install_info import read_install_info, write_install_info, make_install_info, display_build
from scripts.deployment_guard import held_deployment_guard, current_deployment_guard, DeploymentGuardError

REPOSITORY = 'wwintj/clash-yaml-manager'
INSTALL_DIR = Path('/opt/clash-yaml-manager')
SEMVER = r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)'


class LifecycleError(RuntimeError):
    pass


def version_tuple(value):
    if not re.fullmatch(SEMVER, value):
        raise LifecycleError('Invalid stable version; expected X.Y.Z or vX.Y.Z.')
    return tuple(map(int, value.split('.')))


def tag_name(value):
    if not isinstance(value, str):
        raise LifecycleError('Invalid release tag type.')
    version = value[1:] if value.startswith('v') else value
    version_tuple(version)
    return 'v' + version


def download(url, destination):
    result = subprocess.run([
        'curl', '--fail', '--silent', '--show-error', '--location',
        '--proto', '=https', '--proto-redir', '=https', '--connect-timeout', '10',
        '--max-time', '120', '--output', str(destination), '--write-out', '%{http_code}', url,
    ], capture_output=True, text=True)
    if result.returncode:
        status = result.stdout.strip()
        reason = {'404': 'Release not found', '403': 'GitHub access denied or API rate limit',
                  '429': 'GitHub API rate limit'}.get(status, 'Network/TLS/timeout or download error')
        raise LifecycleError(f'{reason} (HTTP {status or "unknown"}). Stopped; no main fallback.')


def resolve_release(directory, requested=None, fetch=download):
    endpoint = 'latest' if requested is None else 'tags/' + tag_name(requested)
    response = directory / 'release.json'
    fetch(f'https://api.github.com/repos/{REPOSITORY}/releases/{endpoint}', response)
    try:
        release = json.loads(response.read_text(encoding='utf-8'))
        tag = release['tag_name']
        if release.get('draft') is not False or release.get('prerelease') is not False:
            raise ValueError
        if tag_name(tag) != tag or (requested and tag != tag_name(requested)):
            raise ValueError
    except (KeyError, TypeError, ValueError, OSError, LifecycleError):
        raise LifecycleError('Malformed or non-stable GitHub Release response. Stopped.') from None
    return tag


def extract_archive(archive, directory, tag=None):
    """Manually extract only regular files/dirs after validating the entire archive."""
    try:
        with tarfile.open(archive, 'r:gz') as source:
            members = source.getmembers()
            if not members or len(members) > 10000 or sum(m.size for m in members) > 200 * 1024 * 1024:
                raise ValueError
            roots, names = set(), set()
            for member in members:
                path = PurePosixPath(member.name)
                if (path.is_absolute() or '..' in path.parts or '\\' in member.name or not path.parts
                        or not (member.isdir() or member.isfile()) or str(path) in names):
                    raise ValueError
                roots.add(path.parts[0])
                names.add(str(path))
            if len(roots) != 1:
                raise ValueError
            for member in members:
                target = directory / member.name
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True, mode=0o700)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                    with source.extractfile(member) as incoming, target.open('xb') as outgoing:
                        shutil.copyfileobj(incoming, outgoing)
                    target.chmod(0o700 if member.mode & 0o111 else 0o600)
        root = directory / roots.pop()
        required = ('VERSION', 'app.py', 'requirements.txt', 'install.sh', 'update.sh',
                    'uninstall.sh', 'scripts/deploy-common.sh', 'core/security.py', 'core/version.py')
        if not all((root / name).is_file() for name in required):
            raise ValueError
        base_version = (root / 'VERSION').read_text().rstrip('\n')
        version_tuple(base_version)
        if tag is not None and base_version != tag[1:]:
            raise ValueError
        for script in ('install.sh', 'update.sh', 'uninstall.sh', 'scripts/deploy-common.sh'):
            subprocess.run(['bash', '-n', str(root / script)], check=True, capture_output=True)
        return root
    except (tarfile.TarError, OSError, ValueError, LifecycleError, subprocess.CalledProcessError):
        raise LifecycleError('Invalid release archive or VERSION/tag mismatch; nothing installed.') from None


def execute_script(root, mode, metadata):
    if mode in ('install', 'uninstall'):
        # curl|bash consumes stdin. Read interactive prompts from the controlling TTY.
        try:
            terminal = open('/dev/tty', 'r')
        except OSError:
            message = ('Installation needs a terminal for port and hidden password input.'
                       if mode == 'install' else
                       'Uninstallation needs a terminal for confirmation prompts.')
            raise LifecycleError(message) from None
        env = dict(os.environ, CLASH_DEPLOY_METADATA=str(metadata)) if mode == 'install' else dict(os.environ)
        with terminal:
            subprocess.run(['bash', f'{mode}.sh'], cwd=root, stdin=terminal, check=True, env=env)
    else:
        env = dict(os.environ, CLASH_DEPLOY_METADATA=str(metadata))
        guard = current_deployment_guard()
        subprocess.run(['bash', 'update.sh'], cwd=root, check=True, env=guard.environment(env),
                       pass_fds=(guard.directory, guard.lock))


def resolve_commit(directory, channel, tag=None, fetch=download):
    response = directory / 'commit.json'
    endpoint = 'git/ref/heads/main' if channel == 'main' else 'commits/' + tag
    fetch(f'https://api.github.com/repos/{REPOSITORY}/{endpoint}', response)
    try:
        value = json.loads(response.read_text(encoding='utf-8'))
        if channel == 'main':
            if value['ref'] != 'refs/heads/main' or value['object']['type'] != 'commit':
                raise ValueError
            commit = value['object']['sha']
        else:
            commit = value['sha']
        if not isinstance(commit, str) or not re.fullmatch(r'[0-9a-f]{40}', commit):
            raise ValueError
    except (KeyError, TypeError, ValueError, OSError):
        raise LifecycleError('Malformed GitHub commit response. Stopped; no channel fallback.') from None
    return commit


def sidecar_admission():
    """Pure operator-setting check; guard and actual quiet evidence remain required."""
    mode = os.environ.get('CLASH_BACKUP_SIDECAR_MODE', 'OFF')
    if mode not in ('OFF', 'OPTIONAL', 'STRICT'):
        raise LifecycleError('Sidecar preflight refused: INVALID_MODE; nothing updated.')
    if mode != 'OFF' and os.environ.get('CLASH_BACKUP_EXTERNAL_WRITERS_QUIET') != 'YES':
        raise LifecycleError('Sidecar preflight refused: EXTERNAL_WRITERS_QUIET_REQUIRED; nothing updated.')


def run_lifecycle(mode, args, install_dir=INSTALL_DIR, fetch=download, execute=execute_script):
    channel = getattr(args, 'channel', 'stable')
    if channel not in ('stable', 'main'):
        raise LifecycleError('Invalid channel; choose stable or main.')
    if channel == 'main' and args.version:
        raise LifecycleError('--version cannot be combined with --channel main')
    if not args.resolve_only and os.geteuid() != 0:
        raise LifecycleError('Please run with sudo/root.')
    if mode == 'update' and not args.resolve_only and not (install_dir / 'app.py').is_file():
        raise LifecycleError('Existing installation not found; use remote-install.sh.')
    if mode in ('update', 'uninstall') and not args.resolve_only:
        with held_deployment_guard():
            if mode == 'update':
                sidecar_admission()
            return _run_lifecycle(mode, args, install_dir, fetch, execute)
    return _run_lifecycle(mode, args, install_dir, fetch, execute)


def _run_lifecycle(mode, args, install_dir, fetch, execute):
    channel = getattr(args, 'channel', 'stable')
    print(f'Channel: {channel}', flush=True)
    if channel == 'main':
        print('Development channel selected. This build is not a Stable Release.', flush=True)
    with tempfile.TemporaryDirectory(prefix=f'clash-yaml-manager-{mode}-') as work:
        directory = Path(work)
        tag = resolve_release(directory, args.version, fetch) if channel == 'stable' else None
        commit = resolve_commit(directory, channel, fetch=fetch) if channel == 'main' else None
        if tag:
            print(f'Resolved stable: {tag}', flush=True)
        if commit:
            print(f'Resolved commit: {commit}', flush=True)
        if args.resolve_only:
            return tag or commit
        current, installed_info = None, None
        if mode == 'update':
            installed = install_dir / 'VERSION'
            if installed.exists():
                current = installed.read_text().rstrip('\n')
                version_tuple(current)
                try:
                    installed_info = read_install_info(install_dir, current)
                except ValueError as error:
                    raise LifecycleError(str(error)) from None
                installed_channel = installed_info['channel'] if installed_info else 'stable'
                print('Installed build: ' + display_build(current, installed_info), flush=True)
                if installed_channel != channel:
                    print(f'Switching channel: {installed_channel} → {channel}', flush=True)
                if channel == 'main':
                    print('Installed commit: ' + str(installed_info['commit'] if installed_info else 'unknown'), flush=True)
                    print('Remote main commit: ' + commit, flush=True)
                    if installed_channel == 'main' and installed_info['commit'] == commit:
                        print('Already up to date.', flush=True)
                        return commit
                else:
                    current_tuple, target_tuple = version_tuple(current), version_tuple(tag[1:])
                    if installed_channel in ('main', 'local') and target_tuple <= current_tuple and not args.allow_downgrade:
                        raise LifecycleError('A development build is currently installed. Latest Stable is based on an older '
                            'or equal release. Refusing automatic channel downgrade; use --channel stable --allow-downgrade.')
                    if installed_channel == 'stable' and current_tuple == target_tuple:
                        print('Already up to date.', flush=True)
                        return tag
                    if target_tuple < current_tuple and not args.allow_downgrade:
                        raise LifecycleError('Downgrade refused; use --allow-downgrade explicitly.')
            else:
                if (install_dir / 'INSTALLATION.json').exists():
                    raise LifecycleError('Installation metadata exists without VERSION; inspect deployment backup.')
                print('Installed version: legacy (no VERSION); preserving existing data during migration.', flush=True)
        if commit is None:
            commit = resolve_commit(directory, 'stable', tag, fetch)
            print(f'Resolved commit: {commit}', flush=True)
        archive = directory / 'source.tar.gz'
        # Both channels download immutable commits; stable commits come only from Releases.
        fetch(f'https://codeload.github.com/{REPOSITORY}/tar.gz/{commit}', archive)
        root = extract_archive(archive, directory / 'extracted', tag)
        base_version = (root / 'VERSION').read_text().rstrip('\n')
        print(f'Base version: {base_version}', flush=True)
        if mode == 'uninstall':
            execute(root, mode, None)
            current_deployment_guard().validate()
            print(f'Uninstall complete: {tag or commit}', flush=True)
            return tag or commit
        info = make_install_info(channel, base_version, commit, tag)
        # Keep deployment data outside the source archive and out of .env.
        write_install_info(directory, info)
        execute(root, mode, directory / 'INSTALLATION.json')
        if (install_dir / 'VERSION').read_text().rstrip('\n') != base_version:
            raise LifecycleError('Installed VERSION verification failed; inspect deployment backup.')
        # Old stable lifecycle scripts predate metadata hooks. Finalize those too.
        if mode == 'update':
            current_deployment_guard().validate()
        write_install_info(install_dir, info)
        if read_install_info(install_dir, base_version) != info:
            raise LifecycleError('Installed build metadata verification failed.')
        print('Installed build: ' + display_build(base_version, info), flush=True)
        print(f'{mode.capitalize()} complete: {tag or commit}', flush=True)
        return tag or commit


def inspect_local_status(install_dir=INSTALL_DIR, runner=subprocess.run):
    installed = (install_dir / 'app.py').is_file()
    build = '未安裝'
    if installed:
        version_file = install_dir / 'VERSION'
        if version_file.is_file():
            try:
                current = version_file.read_text(encoding='utf-8').rstrip('\n')
                version_tuple(current)
                info = read_install_info(install_dir, current)
                build = '已安裝 (' + display_build(current, info) + ')'
            except (OSError, ValueError, LifecycleError):
                build = '已安裝 (版本中繼資料異常)'
        else:
            build = '已安裝 (legacy / 無 VERSION)'
    service = 'unknown'
    try:
        result = runner(['systemctl', 'is-active', 'clash-yaml-manager'],
                        capture_output=True, text=True)
        state = (result.stdout or '').strip()
        service = state if state else ('inactive' if result.returncode else 'active')
    except OSError:
        service = 'unavailable'
    return installed, build, service


def read_menu_choice(prompt='請輸入選項編號 [0-6]: ', prompt_reader=None):
    if prompt_reader is not None:
        return prompt_reader(prompt)
    try:
        with open('/dev/tty', 'r', encoding='utf-8', errors='replace') as terminal:
            sys.stdout.write(prompt)
            sys.stdout.flush()
            line = terminal.readline()
            return '0' if line == '' else line.strip()
    except OSError:
        raise LifecycleError(
            'Management menu needs an interactive terminal, or pass a direct action '
            '(install, update, uninstall, status, logs, restart, https).'
        ) from None


def run_local_action(action, install_dir=INSTALL_DIR, runner=subprocess.run):
    if action in ('status', 'logs'):
        if not (install_dir / 'app.py').is_file():
            print('尚未偵測到已安裝的 clash-yaml-manager（目錄：' + str(install_dir) + '）。', flush=True)
            return action
        if action == 'status':
            runner(['systemctl', 'status', 'clash-yaml-manager', '--no-pager'])
            runner(['journalctl', '-u', 'clash-yaml-manager', '-n', '30', '--no-pager'])
        else:
            runner(['journalctl', '-u', 'clash-yaml-manager', '-n', '50', '--no-pager'])
        return action
    if action == 'restart':
        if not (install_dir / 'app.py').is_file():
            raise LifecycleError('Existing installation not found; install first.')
        runner(['systemctl', 'restart', 'clash-yaml-manager'], check=True)
        result = runner(['systemctl', 'is-active', 'clash-yaml-manager'], capture_output=True, text=True)
        print('Service status: ' + ((result.stdout or '').strip() or 'unknown'), flush=True)
        return action
    if action == 'https':
        httpsctl = install_dir / 'httpsctl.sh'
        if not httpsctl.is_file():
            raise LifecycleError('httpsctl.sh not found in ' + str(install_dir) + '; install or upgrade first.')
        runner(['bash', str(httpsctl), 'status'])
        print('提示：啟用／續簽／停用 HTTPS 請執行 sudo bash ' + str(httpsctl) + ' enable|renew|disable', flush=True)
        return action
    raise LifecycleError('Unsupported management action: ' + str(action))


def run_manage(args, install_dir=INSTALL_DIR, fetch=download, execute=execute_script,
               runner=subprocess.run, prompt_reader=None):
    if args.resolve_only:
        return run_lifecycle('install', args, install_dir, fetch, execute)
    if os.geteuid() != 0:
        raise LifecycleError('Please run with sudo/root.')
    action = getattr(args, 'action', None)
    if not action:
        _, build, service = inspect_local_status(install_dir, runner=runner)
        print('==========================================================', flush=True)
        print('  Clash YAML Manager 管理選單', flush=True)
        print('==========================================================', flush=True)
        print(f'  安裝狀態 : {build}', flush=True)
        print(f'  服務狀態 : {service}', flush=True)
        print('----------------------------------------------------------', flush=True)
        print('  1. 一鍵安裝（Stable 最新版）', flush=True)
        print('  2. 一鍵升級（保留設定與資料）', flush=True)
        print('  3. 一鍵卸載（安全備份並清理）', flush=True)
        print('  4. 查看服務狀態與近期日誌', flush=True)
        print('  5. 重新啟動服務', flush=True)
        print('  6. HTTPS 憑證管理（httpsctl.sh status）', flush=True)
        print('  0. 退出', flush=True)
        print('----------------------------------------------------------', flush=True)
        choice = read_menu_choice(prompt_reader=prompt_reader)
        mapping = {
            '1': 'install',
            '2': 'update',
            '3': 'uninstall',
            '4': 'status',
            '5': 'restart',
            '6': 'https',
            '0': 'quit',
        }
        if choice not in mapping:
            raise LifecycleError(f'無效的選項：{choice}（請輸入 0-6）。')
        action = mapping[choice]
        if action == 'quit':
            print('已退出管理選單。', flush=True)
            return 'quit'
    if action in ('install', 'update', 'uninstall'):
        if action != 'update' and args.allow_downgrade:
            raise LifecycleError('--allow-downgrade applies only to update')
        return run_lifecycle(action, args, install_dir, fetch, execute)
    return run_local_action(action, install_dir, runner=runner)


def main(argv=None):
    parser = argparse.ArgumentParser(description='Install/update/uninstall/manage using Stable by default; explicitly select main for development testing.')
    parser.add_argument('mode', choices=('install', 'update', 'uninstall', 'manage'))
    parser.add_argument('action', nargs='?', choices=('install', 'update', 'uninstall', 'status', 'logs', 'restart', 'https'),
                        help='Optional direct action for manage mode')
    parser.add_argument('--channel', choices=('stable', 'main'), default='stable')
    parser.add_argument('--version', help='Pin a published stable release, vX.Y.Z or X.Y.Z')
    parser.add_argument('--allow-downgrade', action='store_true')
    parser.add_argument('--resolve-only', action='store_true', help='Read-only stable tag lookup; no root needed')
    args = parser.parse_args(argv)
    if args.mode != 'manage' and args.action is not None:
        parser.error('Direct action applies only to manage')
    if args.channel == 'main' and args.version:
        parser.error('--version cannot be combined with --channel main')
    if args.mode not in ('update', 'manage') and args.allow_downgrade:
        parser.error('--allow-downgrade applies only to update')
    try:
        if args.mode == 'manage':
            run_manage(args)
        else:
            run_lifecycle(args.mode, args)
    except DeploymentGuardError as error:
        parser.exit(error.exit_code, 'Deployment guard refused: ' + error.code + '\n')
    except (LifecycleError, ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
