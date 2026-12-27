<!-- SPDX-License-Identifier: Apache-2.0 -->

# Requirements

This page lists the platforms that Diavlos supports, the programs that each feature needs, and the
versions that the tests ran with.

## Supported platforms

Diavlos requires Python 3.11 or newer. The caller and the session host can each run Linux or macOS:

| Feature | Linux | macOS |
|---|---|---|
| tmux and dtach sessions, jobs, SSH, and forwards | Yes | Yes |
| Docker sessions | Yes | Not in the regular tests. See [Docker on macOS](#docker-on-macos) |
| SSHFS mounts, by session host | Yes | No. Diavlos raises `MountSetupError` |

Windows is not supported, because the transports and sessions run POSIX tools such as `ssh`, `tmux`,
and `dtach`.

## Required programs

Diavlos runs the programs in this table but does not install them. The program and the service of
the backend that you select must be available before you create a session. A host needs only the
programs of the features that use it.

| Feature | Caller | Session host |
|---|---|---|
| `SSHTransport`, port forwards | OpenSSH client 8.7 or later (`ssh`, `scp`) | `sshd` with the SFTP subsystem |
| Jobs | | `base64`, `find`, and [process information](#process-information). For a Docker session, these and `/bin/sh` in the image, and a writable `/tmp` in the container |
| tmux sessions | | `tmux` 2.1 or later, `base64`, `pgrep`, `pkill`, `timeout`, and [process information](#process-information) |
| dtach sessions | | `dtach`, `/bin/bash` unless you pass another `shell`, `base64`, `pgrep`, `pkill`, `timeout`, and [process information](#process-information) |
| Docker sessions | For a remote host, the `docker-ssh` extra | A Docker daemon that the caller can reach. File copies and `interactive_shell()` also need the `docker` CLI |
| Reverse forwards into Docker sessions | | `ss`, and `GatewayPorts clientspecified` in the configuration of `sshd` |
| SSHFS mounts | See [SSHFS mounts](sshfs-mounts.md) | See [SSHFS mounts](sshfs-mounts.md) |

If a program is not on `PATH`, set its path as [Executables](configuration.md#executables)
describes.

### Process information

Diavlos identifies a process by its start time and its POSIX session, so that it never signals
another process that has the same ID. It reads them from `/proc` on Linux, and with `/usr/bin/perl`
on macOS. On macOS, only root can read the start time of another user's process. The status of a job
that a `sudo` shell started therefore raises an error there until the job ends. On a host that
offers neither, the command of a job does not run, and Diavlos reports an error instead of killing
the processes that a session leaves.

### macOS session hosts

macOS includes every program that the table names, except these:

- `tmux` and `dtach`. Install them, for example with Homebrew.
- `timeout`. Diavlos uses `/usr/bin/perl` in its place, unless you set `timeout_executable`.
- `ss`. See [Docker on macOS](#docker-on-macos).

A command over SSH does not read the login profile, which is where Homebrew extends `PATH`. If
Diavlos does not find `tmux` or `dtach`, do one of these on the session host or in your program:

- Extend `PATH` in `~/.zshenv`, or in `~/.bashrc` if the login shell is bash.
- Set the [path of the program](configuration.md#executables), such as `/opt/homebrew/bin/tmux`.

### Docker on macOS

Docker on macOS runs containers in a Linux virtual machine. The regular tests do not cover it,
because the arm64 runners of GitHub cannot start one. The Docker integration tests ran once, with
Python 3.12 and Colima on macOS 15 (Intel): 20 passed. The other results show these limits:

- A forward that you add to a running session on a remote Mac gets no answer, because the tunnel goes
  to the address of the container, and macOS cannot reach it. Declare the forward when you create the
  session. Diavlos then publishes the port.
- Reverse forwards into Docker sessions need `ss`, which macOS does not have.

### Remote Docker hosts

For a remote Docker session, the Docker SDK connects to `ssh://<host>`. This connection needs
`paramiko`, which the `docker-ssh` extra installs:

```shell
python -m pip install "diavlos[docker-ssh]"
```

## What has been tested

The results in this section are from one Linux machine, except where they name macOS. A version that
is not in the tables can work, but no test ran with it.

### Test suites

- The unit suite passed on Linux with Python 3.11.15, 3.12.14, 3.13.15, and 3.14.4.
- On macOS 26 (arm64), the unit suite passed with Python 3.11 and 3.14, and the integration tests
  that need neither Docker nor SSHFS passed with Python 3.12. These ran on a GitHub-hosted runner,
  with OpenSSH 10.5p1, tmux 3.8a, and dtach 0.9. The unit tests of Linux commands skip themselves
  there.
- The integration suite passed, with no test skipped, with Python 3.14.4 on Ubuntu 26.04 (Linux
  7.0). This suite uses real sessions, daemons, and network connections. The SSH host was
  `localhost` in each test.

[Integration testing](integration-testing.md) describes how to run each suite.

### Tested versions

| Component | Tested version |
|---|---|
| OpenSSH client and server | 10.2p1 |
| tmux | 2.1, 2.6, 2.9a, 3.0a, 3.2a, 3.3a, 3.4, 3.5a, and 3.6 |
| dtach | 0.9 |
| Docker daemon and CLI | 29.10.2 |
| Docker SDK for Python | 7.2.0. The unit tests also ran with 7.1.0 |
| SSHFS | 3.7.3, with FUSE 3.18.2 |
| Shells for the session commands | bash 5.3.9, dash 0.5.12, zsh 5.9 |
| Container image | `alpine:3.20` |

The tmux versions older than 3.6 were built from the release sources and ran the local tmux tests.
The other tests ran with tmux 3.6. The tmux and dtach sessions also ran with `zsh` as their shell.

### Tested features

The integration suite covers these features:

| Feature | Tested with |
|---|---|
| Commands and output capture | tmux, dtach, and Docker sessions, each local and over SSH |
| Jobs | tmux, dtach, and Docker sessions, each local; tmux and Docker sessions over SSH |
| File copies | Local and SSH transports; tmux and Docker sessions |
| Rebuild from a registry | tmux, dtach, and Docker sessions |
| Port forwards | tmux sessions over SSH; Docker sessions, local and over SSH |
| Reverse forwards | tmux sessions over SSH; Docker sessions over SSH |
| SSHFS mounts declared at creation | tmux, dtach, and Docker sessions |
| SSHFS mounts added later | tmux and Docker sessions |
| `diavlos-cli` | Local tmux sessions |
| `examples/interactive.py`, `examples/container.py` | A local Docker session |
| `examples/commands.py`, `jobs.py`, `registry.py`, `files.py`, and `parallel.py` | Local tmux sessions |
| `examples/reverse_forward.py`, `examples/mounts.py` | tmux sessions over SSH |

The unit suite tests manifest sync and `reconcile()`. The integration suite runs them only in the
examples. The unit suite also runs the custom backend of
[`examples/custom_backend.py`](../examples/custom_backend.py) on a real local shell.

### Not tested

- An OpenSSH client older than 10.2. The minimum version is 8.7.
- An SSH host on another machine.
- Docker sessions with Docker Desktop, or with macOS on arm64.
- SSHFS mounts of the directories of a macOS caller.
- tmux, dtach, and SSH on versions of macOS older than 26, or on an Intel processor.

### Continuous integration

The workflows in [`.github/workflows/`](../.github/workflows/) run the unit suite on Python 3.11 to
3.14 on Linux, and on Python 3.11 and 3.14 on macOS. They run the integration tests on Python 3.12:
all of them on Linux, and those that need neither Docker nor SSHFS on macOS. In these tests, the
runner is also the remote host.

## Related pages

- [Configuration](configuration.md): set the path of each program.
- [Transports](transports.md): use Diavlos over SSH.
- [SSHFS mounts](sshfs-mounts.md): what mounts need on each host.
- [Integration testing](integration-testing.md): run the test suites.
