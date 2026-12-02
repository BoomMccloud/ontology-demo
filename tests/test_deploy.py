"""Offline checks of the release gate: GitHub Actions runs the checks, and deploy.sh refuses a commit that
didn't pass them (docs/proposals/registry-typed-definitions.md). No network: origin is a local bare
repository, and `gh` and `ssh` are stand-ins on PATH."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "deploy.sh"
WORKFLOWS = ROOT / ".github" / "workflows"

pytestmark = pytest.mark.skipif(shutil.which("bash") is None or shutil.which("git") is None, reason="needs bash and git")


def _workflow_texts() -> dict[str, str]:
    return {p.name: p.read_text(encoding="utf-8") for p in sorted(WORKFLOWS.glob("*.y*ml"))} if WORKFLOWS.is_dir() else {}


def test_actions_run_pytest_and_pyright_on_push_and_pull_request() -> None:
    texts = _workflow_texts()
    assert texts, "no GitHub Actions workflow under .github/workflows"
    gating = [
        name
        for name, text in texts.items()
        if re.search(r"^\s*push\s*:|^on:\s*\[[^\]]*push", text, re.M)
        and re.search(r"^\s*pull_request\s*:|^on:\s*\[[^\]]*pull_request", text, re.M)
        and re.search(r"run:.*uv sync --locked", text)
        and re.search(r"run:.*\bpytest\b", text)
        and re.search(r"run:.*\bpyright\b", text)
    ]
    assert gating, "no workflow runs `uv sync --locked`, pytest and pyright on both push and pull_request"


def _git(cwd: Path, *args: str) -> str:
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *args],
        cwd=cwd, env=env, check=True, capture_output=True, text=True,
    ).stdout.strip()


def _stand_in(bin_dir: Path, name: str, body: str) -> None:
    path = bin_dir / name
    path.write_text("#!/usr/bin/env bash\n" + body, encoding="utf-8")
    path.chmod(0o755)


def _dry_run(tmp_path: Path, conclusion: str | None) -> subprocess.CompletedProcess[str]:
    """Run `deploy.sh --dry-run --skip-tests` on a commit pushed to a local origin. `gh` reports one completed
    check run with `conclusion` for that commit, or none when `conclusion` is None, in either of the two
    shapes it answers in: `gh api repos/{owner}/{repo}/commits/<sha>/check-runs` and `gh run list --commit`."""
    origin, work, bin_dir = tmp_path / "origin.git", tmp_path / "work", tmp_path / "bin"
    for d in (work, bin_dir):
        d.mkdir()
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    _git(work, "init", "-q", "-b", "main")
    (work / "README.md").write_text("x\n", encoding="utf-8")
    _git(work, "add", "README.md")
    _git(work, "commit", "-q", "-m", "release")
    _git(work, "remote", "add", "origin", str(origin))
    _git(work, "push", "-q", "origin", "main")
    sha = _git(work, "rev-parse", "HEAD")

    key, known = tmp_path / "key", tmp_path / "known_hosts"
    key.write_text("not a key\n", encoding="utf-8")
    known.write_text("", encoding="utf-8")
    config = tmp_path / "deploy.env"
    config.write_text(f"DEPLOY_HOST=deploy@server.invalid\nDEPLOY_KEY={key}\nDEPLOY_KNOWN_HOSTS={known}\n", encoding="utf-8")

    runs = [] if conclusion is None else [
        {"name": "checks", "status": "completed", "conclusion": conclusion, "head_sha": sha}
    ]
    api = json.dumps({"total_count": len(runs), "check_runs": runs})
    run_list = json.dumps([
        {"name": r["name"], "workflowName": r["name"], "status": r["status"], "conclusion": r["conclusion"],
         "headSha": sha, "databaseId": 1}
        for r in runs
    ])
    (tmp_path / "gh_api.json").write_text(api, encoding="utf-8")
    (tmp_path / "gh_runs.json").write_text(run_list, encoding="utf-8")
    _stand_in(bin_dir, "gh", (
        f'echo "$*" >> "{tmp_path}/gh_calls"\n'
        f'case "$1" in api) cat "{tmp_path}/gh_api.json" ;; run) cat "{tmp_path}/gh_runs.json" ;; *) ;; esac\n'
    ))
    _stand_in(bin_dir, "ssh", 'echo "[server] running none"\n')

    env = {
        **{k: v for k, v in os.environ.items() if k not in {"VIRTUAL_ENV"}},
        "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}",
        "DEPLOY_CONFIG": str(config),
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    return subprocess.run(
        ["bash", str(DEPLOY), "--dry-run", "--skip-tests"], cwd=work, env=env, capture_output=True, text=True,
        timeout=60,
    )


@pytest.mark.parametrize("conclusion", [None, "failure"])
def test_deploy_dry_run_refuses_a_commit_whose_checks_did_not_pass(tmp_path: Path, conclusion: str | None) -> None:
    result = _dry_run(tmp_path, conclusion)
    assert result.returncode != 0, f"deploy accepted a commit with no passing checks:\n{result.stdout}{result.stderr}"
    assert "would deploy" not in result.stdout
    assert (tmp_path / "gh_calls").exists(), "deploy did not ask GitHub for the commit's checks"


def test_deploy_dry_run_accepts_a_commit_whose_checks_passed(tmp_path: Path) -> None:
    result = _dry_run(tmp_path, "success")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "would deploy" in result.stdout
