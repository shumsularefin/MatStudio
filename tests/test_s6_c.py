"""Unit tests for WP S6-C (matscreen.remote)."""

from __future__ import annotations

from pathlib import Path
import unittest

from matscreen.remote import RemoteTarget, render_slurm_script


class TestSlurmScriptRendering(unittest.TestCase):
    def test_cpu_script_defaults(self) -> None:
        script = render_slurm_script("/scratch/user/run_01")
        lines = script.splitlines()
        self.assertEqual(lines[0], "#!/bin/bash")
        self.assertIn("#SBATCH --job-name=matscreen", lines)
        self.assertIn("#SBATCH --nodes=1", lines)
        self.assertIn("#SBATCH --ntasks=1", lines)
        self.assertIn("#SBATCH --cpus-per-task=16", lines)
        self.assertIn("#SBATCH --time=04:00:00", lines)
        self.assertIn("#SBATCH --partition=compute", lines)
        self.assertFalse(any("--gres=gpu" in line for line in lines))
        self.assertIn("python -X utf8 -m matscreen.worker run /scratch/user/run_01", lines)

    def test_gpu_script_custom_options(self) -> None:
        script = render_slurm_script(
            "/scratch/user/run with spaces",
            job_name="ndcuo3_screen",
            nodes=2,
            ntasks=4,
            cpus_per_task=8,
            gpus=2,
            walltime="12:00:00",
            partition="gpu-a100",
            python_bin="/opt/conda/bin/python",
        )
        self.assertIn("#SBATCH --job-name=ndcuo3_screen", script)
        self.assertIn("#SBATCH --nodes=2", script)
        self.assertIn("#SBATCH --ntasks=4", script)
        self.assertIn("#SBATCH --cpus-per-task=8", script)
        self.assertIn("#SBATCH --gres=gpu:2", script)
        self.assertIn("#SBATCH --time=12:00:00", script)
        self.assertIn("#SBATCH --partition=gpu-a100", script)
        self.assertIn(
            "/opt/conda/bin/python -X utf8 -m matscreen.worker run '/scratch/user/run with spaces'",
            script,
        )

    def test_slurm_rejects_injection(self) -> None:
        with self.assertRaises(ValueError):
            render_slurm_script("/scratch/run1\nrm -rf /")
        with self.assertRaises(ValueError):
            render_slurm_script("/scratch/run1", job_name="bad\n#SBATCH --mail-user=x")
        with self.assertRaises(ValueError):
            render_slurm_script("/scratch/run1", nodes=0)
        with self.assertRaises(ValueError):
            render_slurm_script("/scratch/run1", gpus=-1)


class TestRemoteTarget(unittest.TestCase):
    def test_ssh_target_commands(self) -> None:
        target = RemoteTarget(
            host="cluster.example.edu",
            user="alice",
            remote_dir="/home/alice/runs/run_01",
            port=2222,
            scheduler="ssh",
        )
        push_cmd = target.build_scp_push_cmd(Path("local/run_01"))
        self.assertEqual(
            push_cmd,
            ["scp", "-r", "-P", "2222", str(Path("local/run_01")), "alice@cluster.example.edu:/home/alice/runs/run_01"],
        )

        run_cmd = target.build_ssh_run_cmd("/home/alice/runs/run_01")
        self.assertEqual(
            run_cmd,
            [
                "ssh",
                "-p",
                "2222",
                "alice@cluster.example.edu",
                "python -X utf8 -m matscreen.worker run /home/alice/runs/run_01",
            ],
        )

        pull_cmd = target.build_scp_pull_cmd("local/results")
        self.assertEqual(
            pull_cmd,
            ["scp", "-r", "-P", "2222", "alice@cluster.example.edu:/home/alice/runs/run_01", "local/results"],
        )

    def test_slurm_target_ssh_run_cmd_quotes_path(self) -> None:
        target = RemoteTarget(
            host="hpc.example.edu",
            user="bob",
            remote_dir="/scratch/bob/run_02",
            scheduler="slurm",
        )
        run_cmd = target.build_ssh_run_cmd("/scratch/bob/run 02", slurm_script="job.slurm")
        self.assertEqual(
            run_cmd,
            [
                "ssh",
                "-p",
                "22",
                "bob@hpc.example.edu",
                "sbatch '/scratch/bob/run 02/job.slurm'",
            ],
        )

    def test_ssh_run_cmd_quotes_injection_attempt(self) -> None:
        target = RemoteTarget(
            host="hpc.example.edu",
            user="bob",
            remote_dir="/scratch/bob/run",
            scheduler="ssh",
        )
        run_cmd = target.build_ssh_run_cmd("/scratch/bob/run; touch /tmp/pwned")
        self.assertIsInstance(run_cmd, list)
        self.assertEqual(len(run_cmd), 5)
        self.assertIn("'/scratch/bob/run; touch /tmp/pwned'", run_cmd[4])

    def test_target_validation(self) -> None:
        with self.assertRaises(ValueError):
            RemoteTarget(host="-oProxyCommand=evil", user="bob", remote_dir="/tmp/r")
        with self.assertRaises(ValueError):
            RemoteTarget(host="hpc.example.edu", user="bob", remote_dir="/tmp/r", port=0)
        with self.assertRaises(ValueError):
            RemoteTarget(host="hpc.example.edu", user="bob", remote_dir="/tmp/r", port=70000)
        with self.assertRaises(ValueError):
            RemoteTarget(host="hpc.example.edu", user="bob", remote_dir="/tmp/r", scheduler="pbs")  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
