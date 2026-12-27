# SPDX-License-Identifier: Apache-2.0
"""The commands for a macOS host. The tests of the sessions and jobs run them on macOS."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from diavlos import macos_host
from diavlos.exceptions import TransportError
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
        macos_host.match_process_command("$$"),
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
