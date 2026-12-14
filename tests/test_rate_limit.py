import json
import multiprocessing

import pytest

from core.rate_limit import LoginLimiter
from core.state import StateError


def test_two_limiters_share_threshold_expiry_and_prune(tmp_path):
    now = [1000.0]
    a, b = [LoginLimiter(tmp_path, clock=lambda: now[0]) for _ in range(2)]
    for _ in range(3):
        assert a.attempt('192.0.2.1', lambda: None) == (None, 0)
    assert b.attempt('192.0.2.1', lambda: None) == (None, 0)
    assert b.attempt('192.0.2.1', lambda: None) == (None, 900)
    assert a.retry_after('192.0.2.1') == 900
    now[0] += 899
    assert b.attempt('192.0.2.1', lambda: pytest.fail('locked login must not verify password')) == (None, 1)
    now[0] += 1
    assert a.retry_after('192.0.2.1') == 0
    assert json.loads(a.path.read_text())['ips'] == {}


def test_window_and_success_reset(tmp_path):
    now = [1000.0]
    limiter = LoginLimiter(tmp_path, max_failures=2, window=10, clock=lambda: now[0])
    limiter.attempt('192.0.2.1', lambda: None)
    now[0] += 11
    assert limiter.attempt('192.0.2.1', lambda: None) == (None, 0)
    assert limiter.attempt('192.0.2.1', lambda: {'authenticated': True}) == ({'authenticated': True}, 0)
    assert json.loads(limiter.path.read_text())['ips'] == {}


def test_only_ips_and_times_persisted(tmp_path):
    limiter = LoginLimiter(tmp_path)
    secret = 'never-persist-this-password-or-hash'
    limiter.attempt('192.0.2.1', lambda: secret if False else None)
    record = json.loads(limiter.path.read_text())['ips']['192.0.2.1']
    assert set(record) == {'failures', 'blocked_until'}
    assert secret not in limiter.path.read_text()
    assert limiter.path.stat().st_mode & 0o777 == 0o600


def test_bounded_state_does_not_evict_locked_ip(tmp_path):
    now = [1000.0]
    limiter = LoginLimiter(tmp_path, max_failures=1, max_entries=1, clock=lambda: now[0])
    limiter.attempt('192.0.2.1', lambda: None)
    assert limiter.attempt('192.0.2.2', lambda: pytest.fail('capacity is full')) == (None, 900)
    assert list(json.loads(limiter.path.read_text())['ips']) == ['192.0.2.1']
    now[0] += 901
    assert limiter.attempt('192.0.2.2', lambda: True) == (True, 0)


def test_corrupt_limiter_fails_closed(tmp_path):
    limiter = LoginLimiter(tmp_path)
    limiter.path.write_text('{invalid')
    with pytest.raises(StateError):
        limiter.attempt('192.0.2.1', lambda: True)


def _failed_attempts(directory, number):
    limiter = LoginLimiter(directory)
    for _ in range(number):
        limiter.attempt('192.0.2.1', lambda: None)


def test_process_shared_failures(tmp_path):
    ctx = multiprocessing.get_context('spawn')
    processes = [ctx.Process(target=_failed_attempts, args=(str(tmp_path), count)) for count in (3, 2)]
    for process in processes:
        process.start()
    for process in processes:
        process.join(10)
        assert process.exitcode == 0
    assert LoginLimiter(tmp_path).retry_after('192.0.2.1') > 0



def test_limiter_lock_is_not_held_while_password_is_verified(tmp_path):
    import threading
    limiter, other = LoginLimiter(tmp_path), LoginLimiter(tmp_path)
    seen = []
    def verify():
        worker = threading.Thread(target=lambda: seen.append(other.retry_after('192.0.2.9')))
        worker.start(); worker.join(2)
        assert not worker.is_alive(), 'limiter lock held during hashing'
        return None
    assert limiter.attempt('192.0.2.1', verify) == (None, 0)
    assert seen == [0]


def test_reservation_bounds_concurrent_guesses_and_success_clears(tmp_path):
    now = [1000.0]
    limiter = LoginLimiter(tmp_path, max_failures=2, clock=lambda: now[0])
    nested = []
    def first():
        # A concurrent attempt from the same IP sees the in-flight reservation.
        nested.append(limiter.attempt('192.0.2.1', lambda: None))
        return None
    # Hashing slot is held by the outer attempt, so the nested one cannot hash;
    # its reservation is released and it is not counted as a failure.
    assert limiter.attempt('192.0.2.1', first) == (None, 0)
    assert nested == [(None, 1)]
    assert limiter.attempt('192.0.2.1', lambda: None) == (None, 900)
    assert limiter.attempt('192.0.2.1', lambda: pytest.fail('locked')) == (None, 900)


def test_busy_hash_slot_returns_retry_without_counting(tmp_path, monkeypatch):
    from core import rate_limit
    from core.state import file_lock
    monkeypatch.setattr(rate_limit, 'HASH_WAIT_SECONDS', 0.05)
    limiter = LoginLimiter(tmp_path)
    with file_lock(limiter.hash_lock_path):
        assert limiter.attempt('192.0.2.1', lambda: pytest.fail('must not hash')) == (None, 1)
    assert json.loads(limiter.path.read_text())['ips'] == {}


def test_verification_error_releases_reservation(tmp_path):
    limiter = LoginLimiter(tmp_path, max_failures=1)
    def broken():
        raise StateError('auth unavailable')
    with pytest.raises(StateError):
        limiter.attempt('192.0.2.1', broken)
    assert json.loads(limiter.path.read_text())['ips'] == {}
    assert limiter.attempt('192.0.2.1', lambda: True) == (True, 0)
