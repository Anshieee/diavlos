# SPDX-License-Identifier: Apache-2.0
"""The commands for a macOS host. The tests of the sessions and jobs run them on macOS."""

import contextlib
import os
import shlex
import shutil
import signal
import subprocess
import sys
from pathlib import Path

import pytest

from diavlos import macos_host
from diavlos.exceptions import TransportError
from diavlos.runtime.process_sessions import ProcessSessions
from diavlos.runtime.tmux import TmuxRuntime
from diavlos.transport import LocalTransport
from tests.unit.fakes import SHELLS

needs_perl = pytest.mark.skipif(
    not Path(macos_host.PERL).exists(), reason=f"{macos_host.PERL} missing"
)


@needs_perl
@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize(
    ("command", "status"),
    [
        ("timeout 0.2 sleep 5", 124),
        # A process that the command started must not hold the output open.
        ("timeout 0.2 sh -c 'sleep 5; :'", 124),
        ("timeout 5 sh -c 'exit 3'", 3),
        ("timeout 5 sh -c 'kill -KILL $$'", 128 + 9),
        ("timeout 5 no-such-program", 127),
    ],
)
def test_timeout_fallback(tmp_path: Path, shell: str, command: str, status: int) -> None:
    for name in ("sh", "sleep"):
        (tmp_path / name).symlink_to(str(shutil.which(name)))

    done = subprocess.run(
        [str(shutil.which(shell)), "-c", macos_host.timeout_fallback("timeout") + command],
        check=False,
        capture_output=True,
        env={"PATH": str(tmp_path)},
        timeout=4,
    )

    assert done.returncode == status


@needs_perl
def test_timeout_fallback_passes_signals_on() -> None:
    program = macos_host._perl(
        macos_host._TIMEOUT, "30", "sh", "-c", shlex.quote("echo; exec sleep 30")
    )
    with subprocess.Popen(shlex.split(program), stdout=subprocess.PIPE) as process:
        assert process.stdout is not None
        process.stdout.readline()
        process.terminate()

        assert process.wait(timeout=5) == 128 + signal.SIGTERM


def test_installed_timeout_is_used(tmp_path: Path) -> None:
    (tmp_path / "timeout").write_text("#!/bin/sh\nexit 42\n")
    (tmp_path / "timeout").chmod(0o700)

    done = subprocess.run(
        ["/bin/sh", "-c", macos_host.timeout_fallback("timeout") + "timeout 1 true"],
        check=False,
        env={"PATH": str(tmp_path)},
    )

    assert done.returncode == 42


def test_configured_timeout_has_no_fallback() -> None:
    assert macos_host.timeout_fallback("/opt/bin/timeout") == ""


@needs_perl
@pytest.mark.skipif(sys.platform == "darwin", reason="needs a host that is not macOS")
@pytest.mark.parametrize(
    "command",
    [
        macos_host.record_process_command("$$"),
        macos_host.match_process_command("$$", "0"),
        macos_host.process_table_command("2", "2"),
        macos_host.seen_now_command(),
        macos_host.still_running_command("boot", 1, "2"),
        macos_host.kill_sessions_command("2", 0, 0),
    ],
)
def test_other_systems_are_refused(command: str) -> None:
    """The system calls have other meanings there, so nothing may look ended."""
    done = subprocess.run(["sh", "-c", command], check=False, capture_output=True, text=True)

    assert done.returncode not in {0, 1}
    assert done.stdout == ""
    assert "is not macOS" in done.stderr


@pytest.mark.skipif(sys.platform != "darwin", reason="needs macOS")
async def test_failing_perl_ends_no_session(monkeypatch: pytest.MonkeyPatch) -> None:
    """A host that can't list its processes must not read as "no process is left"."""
    monkeypatch.setattr(macos_host, "PERL", "/usr/bin/false")

    with pytest.raises(TransportError):
        await TmuxRuntime.kill_process_sessions(LocalTransport(), [2**22 + 1], 0)


def test_lookup_finds_its_own_ancestors() -> None:
    """Diavlos can run inside the session that it looks for."""
    command = TmuxRuntime.own_processes_command("diavlos-test-ances[t]or")
    script = f"echo $$; {command}; :"  # the last command keeps the shell from becoming the lookup

    done = subprocess.run(
        ["sh", "-c", macos_host.timeout_fallback("timeout") + script, "diavlos-test-ancestor"],
        check=True,
        capture_output=True,
        text=True,
    )

    shell, *found = done.stdout.split()
    assert shell in found


needs_macos = pytest.mark.skipif(sys.platform != "darwin", reason="needs macOS")


@pytest.fixture
def other_session() -> int:
    """A POSIX session that a process of another user leads."""
    listed = subprocess.run(
        ["ps", "-axo", "pid=,uid="], check=True, capture_output=True, text=True
    ).stdout
    for pid, uid in (map(int, line.split()) for line in listed.splitlines()):
        with contextlib.suppress(OSError):
            if uid != os.getuid() and pid > 0 and os.getsid(pid) == pid:
                return pid
    pytest.skip("no process of another user leads a session")


@needs_macos
def test_job_id_of_another_user(other_session: int) -> None:
    """The recorded process has ended, which must not look like a failure to identify it."""
    done = subprocess.run(
        ["sh", "-c", macos_host.match_process_command(str(other_session), str(os.getuid()))],
        check=True,
        capture_output=True,
        text=True,
    )

    _boot, _, stat = done.stdout.partition(" ")
    fields = stat.rpartition(")")[2].split()
    assert fields == ["S", *["0"] * 19]


@needs_macos
def test_job_of_another_user(other_session: int) -> None:
    """A root shell in the session can start one, and it must not look ended."""
    uid = subprocess.run(
        ["ps", "-o", "uid=", "-p", str(other_session)], check=True, capture_output=True, text=True
    ).stdout.strip()

    done = subprocess.run(
        ["sh", "-c", macos_host.match_process_command(str(other_session), uid)], check=False
    )

    assert done.returncode == 1


@needs_macos
async def test_unreadable_start_is_not_another_session(other_session: int) -> None:
    """A retry must not forget a recorded process that only root can look at."""
    recorded = await ProcessSessions.seen_now(LocalTransport(), [other_session])

    with pytest.raises(TransportError, match="recorded one"):
        await recorded.still_running(LocalTransport(), "pgrep")
