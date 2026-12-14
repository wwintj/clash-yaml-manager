"""Bounded, flock-protected login attempts shared by Gunicorn workers."""
import ipaddress
import math
import time

from core.state import LockBusyError, StateError, file_lock, private_directory, read_json, write_json

# Password hashing is deliberately slow. Allow one hash at a time across all
# workers, and let extra concurrent logins wait only briefly before a 429, so a
# login flood cannot occupy every Gunicorn worker (and stall /s/ subscriptions).
HASH_WAIT_SECONDS = 0.5
HASH_POLL_SECONDS = 0.025


class LoginLimiter:
    def __init__(self, directory, max_failures=5, window=600, lockout=900,
                 max_entries=4096, clock=time.time):
        if any(type(value) is not int or value <= 0 for value in (max_failures, window, lockout, max_entries)):
            raise ValueError('登录限速配置必须是正整数。')
        directory = private_directory(directory)
        self.path, self.lock_path = directory / 'login_attempts.json', directory / 'login_attempts.lock'
        self.hash_lock_path = directory / 'login_hash.lock'
        self.max_failures, self.window, self.lockout = max_failures, window, lockout
        self.max_entries, self.clock = max_entries, clock

    @staticmethod
    def _ip(ip):
        try:
            address = ipaddress.ip_address(ip)
            if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
                address = address.ipv4_mapped
            return str(address)
        except ValueError:
            # Do not let malformed proxy input create unlimited arbitrary keys.
            return 'unknown'

    def _load(self, now):
        if not self.path.exists() and not self.path.is_symlink():
            return {}
        state = read_json(self.path)
        if not isinstance(state, dict) or state.get('version') != 1 or not isinstance(state.get('ips'), dict):
            raise StateError('登录限速状态无效。')
        result = {}
        for ip, record in state['ips'].items():
            if (not isinstance(record, dict) or not isinstance(record.get('failures'), list) or
                    not isinstance(record.get('blocked_until'), (int, float)) or
                    any(not isinstance(t, (int, float)) or not math.isfinite(t) for t in record['failures']) or
                    not math.isfinite(record['blocked_until'])):
                raise StateError('登录限速状态无效。')
            blocked = record['blocked_until']
            if blocked and blocked <= now:
                continue  # Fixed lockout: blocked requests never extend it.
            failures = [t for t in record['failures'] if t > now - self.window]
            if blocked > now or failures:
                result[ip] = dict(failures=failures, blocked_until=blocked)
        return result

    def _save(self, ips):
        write_json(self.path, {'version': 1, 'ips': ips})

    def _retry(self, ips, ip, now):
        record = ips.get(ip)
        if record and record['blocked_until'] > now:
            return max(1, math.ceil(record['blocked_until'] - now))
        if not record and len(ips) >= self.max_entries:
            # Never evict active locks to make room: fail closed for new IPs.
            expiry = min(r['blocked_until'] or r['failures'][-1] + self.window for r in ips.values())
            return max(1, math.ceil(expiry - now))
        return 0

    def retry_after(self, ip):
        with file_lock(self.lock_path):
            now = self.clock()
            ips = self._load(now)
            self._save(ips)  # prune expired entries, including on blocked requests
            return self._retry(ips, self._ip(ip), now)

    def _hash_slot(self):
        """Wait briefly for the single cross-worker hashing slot; None when busy."""
        deadline = time.monotonic() + HASH_WAIT_SECONDS
        while True:
            slot = file_lock(self.hash_lock_path, blocking=False)
            try:
                slot.__enter__()
                return slot
            except LockBusyError:
                if time.monotonic() >= deadline:
                    return None
                time.sleep(HASH_POLL_SECONDS)

    def _release(self, ip, at):
        """Undo a reservation whose verification never completed."""
        with file_lock(self.lock_path):
            ips = self._load(self.clock())
            record = ips.get(ip)
            if record and at in record['failures']:
                record['failures'].remove(at)
                if record['blocked_until'] == at + self.lockout and len(record['failures']) < self.max_failures:
                    record['blocked_until'] = 0
                if not record['failures'] and not record['blocked_until']:
                    ips.pop(ip)
            self._save(ips)

    def attempt(self, ip, authenticate):
        """Reserve a counted attempt under the lock, verify outside it, then record.

        The reservation is stored as a failure before the slow password check,
        so concurrent workers can never exceed max_failures for one IP; success
        clears it. The limiter lock is never held during hashing.

        The callback must return a truthy auth snapshot on success or None on
        failure. Passwords/hashes never enter the limiter's state or diagnostics.
        """
        ip = self._ip(ip)
        with file_lock(self.lock_path):
            now = self.clock()
            ips = self._load(now)
            retry = self._retry(ips, ip, now)
            if retry:
                self._save(ips)
                return None, retry
            record = ips.setdefault(ip, dict(failures=[], blocked_until=0))
            record['failures'].append(now)
            if len(record['failures']) >= self.max_failures:
                record['blocked_until'] = now + self.lockout
            self._save(ips)

        slot = self._hash_slot()
        if slot is None:
            self._release(ip, now)
            return None, 1
        try:
            authenticated = authenticate()
        except BaseException:
            slot.__exit__(None, None, None)
            self._release(ip, now)
            raise
        slot.__exit__(None, None, None)

        with file_lock(self.lock_path):
            current = self.clock()
            ips = self._load(current)
            if authenticated:
                ips.pop(ip, None)
                retry = 0
            else:
                record = ips.get(ip)
                retry = (max(1, math.ceil(record['blocked_until'] - current))
                         if record and record['blocked_until'] > current else 0)
            self._save(ips)
            return authenticated, retry
