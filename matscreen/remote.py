"""Remote execution helpers for SSH workstations and SLURM clusters.

All command builders return argument lists suitable for ``subprocess.run(..., shell=False)``
and quote remote shell arguments with ``shlex.quote`` to prevent shell injection.
"""

from __future__ import annotations

from dataclasses import dataclass
import os
import posixpath
import re
import shlex
from typing import Literal

SchedulerType = Literal["ssh", "slurm"]

_UNSAFE_LINE_RE = re.compile(r"[\r\n\x00]")
_SAFE_IDENT_RE = re.compile(r"^[A-Za-z0-9._-]+$")


def _validate_no_control(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    if _UNSAFE_LINE_RE.search(value):
        raise ValueError(f"{name} must not contain newlines or null bytes")
    return value


def _validate_host_or_user(value: str, name: str) -> str:
    _validate_no_control(value, name)
    if value.startswith("-"):
        raise ValueError(f"{name} must not start with '-'")
    if any(ch.isspace() for ch in value):
        raise ValueError(f"{name} must not contain whitespace")
    return value


def _validate_positive_int(value: int, name: str, minimum: int = 1) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}")
    return value


def render_slurm_script(
    run_dir: str | os.PathLike[str],
    job_name: str = "matscreen",
    nodes: int = 1,
    ntasks: int = 1,
    cpus_per_task: int = 16,
    gpus: int = 0,
    walltime: str = "04:00:00",
    partition: str = "compute",
    python_bin: str = "python",
) -> str:
    """Render a SLURM ``sbatch`` script to run ``matscreen.worker`` on ``run_dir``."""
    run_dir_str = _validate_no_control(os.fspath(run_dir), "run_dir")
    job_name_str = _validate_no_control(job_name, "job_name")
    if not _SAFE_IDENT_RE.match(job_name_str):
        raise ValueError("job_name may only contain letters, digits, '.', '_', and '-'")
    walltime_str = _validate_no_control(walltime, "walltime")
    partition_str = _validate_no_control(partition, "partition")
    python_str = _validate_no_control(python_bin, "python_bin")

    nodes_i = _validate_positive_int(nodes, "nodes", minimum=1)
    ntasks_i = _validate_positive_int(ntasks, "ntasks", minimum=1)
    cpus_i = _validate_positive_int(cpus_per_task, "cpus_per_task", minimum=1)
    gpus_i = _validate_positive_int(gpus, "gpus", minimum=0)

    lines = [
        "#!/bin/bash",
        f"#SBATCH --job-name={job_name_str}",
        f"#SBATCH --nodes={nodes_i}",
        f"#SBATCH --ntasks={ntasks_i}",
        f"#SBATCH --cpus-per-task={cpus_i}",
    ]
    if gpus_i > 0:
        lines.append(f"#SBATCH --gres=gpu:{gpus_i}")
    lines.extend(
        [
            f"#SBATCH --time={walltime_str}",
            f"#SBATCH --partition={partition_str}",
            "",
            "set -euo pipefail",
            f"{shlex.quote(python_str)} -X utf8 -m matscreen.worker run {shlex.quote(run_dir_str)}",
            "",
        ]
    )
    return "\n".join(lines)


@dataclass(frozen=True)
class RemoteTarget:
    """Remote SSH or SLURM execution target and pure command-list builders."""

    host: str
    user: str
    remote_dir: str
    port: int = 22
    scheduler: SchedulerType = "ssh"

    def __post_init__(self) -> None:
        _validate_host_or_user(self.host, "host")
        _validate_host_or_user(self.user, "user")
        _validate_no_control(self.remote_dir, "remote_dir")
        port_i = _validate_positive_int(self.port, "port", minimum=1)
        if port_i > 65535:
            raise ValueError("port must be <= 65535")
        if self.scheduler not in ("ssh", "slurm"):
            raise ValueError("scheduler must be 'ssh' or 'slurm'")

    @property
    def destination(self) -> str:
        """Return ``user@host`` target string."""
        return f"{self.user}@{self.host}"

    def build_scp_push_cmd(self, local_dir: str | os.PathLike[str]) -> list[str]:
        """Build an ``scp`` command list to upload ``local_dir`` to ``remote_dir``."""
        local_str = _validate_no_control(os.fspath(local_dir), "local_dir")
        return [
            "scp",
            "-r",
            "-P",
            str(self.port),
            local_str,
            f"{self.destination}:{self.remote_dir}",
        ]

    def build_ssh_run_cmd(
        self,
        run_dir: str | os.PathLike[str],
        python_bin: str = "python",
        slurm_script: str = "submit.slurm",
    ) -> list[str]:
        """Build an ``ssh`` command list to launch screening on the remote host."""
        run_dir_str = _validate_no_control(os.fspath(run_dir), "run_dir")
        if self.scheduler == "slurm":
            script_name = _validate_no_control(slurm_script, "slurm_script")
            script_path = posixpath.join(run_dir_str, script_name)
            remote_cmd = f"sbatch {shlex.quote(script_path)}"
        else:
            python_str = _validate_no_control(python_bin, "python_bin")
            remote_cmd = (
                f"{shlex.quote(python_str)} -X utf8 -m matscreen.worker run "
                f"{shlex.quote(run_dir_str)}"
            )
        return [
            "ssh",
            "-p",
            str(self.port),
            self.destination,
            remote_cmd,
        ]

    def build_scp_pull_cmd(self, local_dir: str | os.PathLike[str]) -> list[str]:
        """Build an ``scp`` command list to download ``remote_dir`` into ``local_dir``."""
        local_str = _validate_no_control(os.fspath(local_dir), "local_dir")
        return [
            "scp",
            "-r",
            "-P",
            str(self.port),
            f"{self.destination}:{self.remote_dir}",
            local_str,
        ]
