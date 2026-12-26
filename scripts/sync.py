#!/usr/bin/env python3
"""Cross-platform, fast-forward-only sync for haki and external plugins.

Safely updates the local haki repository and every repository declared in
`external-plugins.json` without ever force-resetting, pushing, or touching
dirty working trees. Works with both Jujutsu (`.jj`) and Git-only clones
across macOS, Windows, and Linux.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


def run_cmd(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=str(cwd) if cwd else None,
        text=True,
        capture_output=True,
        check=False,
    )


def log(msg: str) -> None:
    print(msg, flush=True)


def sync_jj_repo(repo_path: Path, name: str, dry_run: bool) -> bool:
    """Fast-forward a Jujutsu (`.jj`) repository on `main`. Returns True on success/skip."""
    jj = shutil.which("jj")
    if not jj:
        log(f"[{name}] WARNING: .jj found at {repo_path} but `jj` is not on PATH; skipping.")
        return False

    base = [jj, "-R", str(repo_path), "--no-pager"]

    status = run_cmd([*base, "status"])
    if status.returncode != 0:
        log(f"[{name}] WARNING: jj status failed ({status.stderr.strip()}); skipping.")
        return False
    if "The working copy has no changes." not in status.stdout:
        log(f"[{name}] Skipping: working copy has uncommitted changes.")
        return True

    main_res = run_cmd([*base, "log", "-r", "main", "--no-graph", "-T", 'commit_id ++ "\\n"'])
    if main_res.returncode != 0:
        log(f"[{name}] WARNING: could not resolve `main` bookmark; skipping.")
        return False
    main_commits = [line.strip() for line in main_res.stdout.splitlines() if line.strip()]
    if len(main_commits) != 1:
        log(f"[{name}] Skipping: `main` bookmark is missing or conflicted ({len(main_commits)} commits).")
        return True
    old_main = main_commits[0]

    if dry_run:
        log(f"[{name}] [dry-run] Would fetch origin and fast-forward jj `main` from {old_main[:8]} if behind.")
        return True

    fetch = run_cmd([*base, "git", "fetch", "--remote", "origin"])
    if fetch.returncode != 0:
        log(f"[{name}] WARNING: jj git fetch failed ({fetch.stderr.strip()}); skipping.")
        return False

    remote_res = run_cmd([*base, "log", "-r", "main@origin", "--no-graph", "-T", 'commit_id ++ "\\n"'])
    if remote_res.returncode != 0:
        log(f"[{name}] WARNING: could not resolve `main@origin`; skipping.")
        return False
    remote_commits = [line.strip() for line in remote_res.stdout.splitlines() if line.strip()]
    if len(remote_commits) != 1:
        log(f"[{name}] Skipping: `main@origin` is missing or conflicted.")
        return True
    remote_main = remote_commits[0]

    if old_main == remote_main:
        log(f"[{name}] Already up to date at {old_main[:8]}.")
        return True

    ahead = run_cmd([*base, "log", "-r", f"main@origin..{old_main}", "--no-graph", "-T", 'commit_id ++ "\\n"'])
    if ahead.returncode != 0:
        log(f"[{name}] WARNING: failed to check ahead commits; skipping.")
        return False
    if ahead.stdout.strip():
        log(f"[{name}] Skipping: local `main` ({old_main[:8]}) is ahead or diverged from `main@origin` ({remote_main[:8]}).")
        return True

    behind = run_cmd([*base, "log", "-r", f"{old_main}..main@origin", "--no-graph", "-T", 'commit_id ++ "\\n"'])
    if behind.returncode != 0 or not behind.stdout.strip():
        log(f"[{name}] Skipping: unable to confirm fast-forward from {old_main[:8]} to {remote_main[:8]}.")
        return True

    bset = run_cmd([*base, "bookmark", "set", "main", "-r", "main@origin"])
    if bset.returncode != 0:
        log(f"[{name}] WARNING: failed to advance `main` bookmark ({bset.stderr.strip()}).")
        return False

    new_res = run_cmd([*base, "new", "main@origin"])
    if new_res.returncode != 0:
        log(f"[{name}] WARNING: failed to advance working copy ({new_res.stderr.strip()}).")
        return False

    log(f"[{name}] Updated {old_main[:8]} -> {remote_main[:8]} (jj).")
    return True


def sync_git_repo(repo_path: Path, name: str, dry_run: bool) -> bool:
    """Fast-forward a Git-only repository on `main`. Returns True on success/skip."""
    git = shutil.which("git")
    if not git:
        log(f"[{name}] WARNING: `git` is not on PATH; skipping.")
        return False

    base = [git, "-C", str(repo_path)]

    status = run_cmd([*base, "status", "--porcelain"])
    if status.returncode != 0:
        log(f"[{name}] WARNING: git status failed ({status.stderr.strip()}); skipping.")
        return False
    if status.stdout.strip():
        log(f"[{name}] Skipping: working tree has uncommitted changes.")
        return True

    branch = run_cmd([*base, "branch", "--show-current"])
    if branch.returncode != 0 or branch.stdout.strip() != "main":
        current = branch.stdout.strip() or "detached"
        log(f"[{name}] Skipping: active branch is `{current}`, not `main`.")
        return True

    head_res = run_cmd([*base, "rev-parse", "HEAD"])
    if head_res.returncode != 0:
        log(f"[{name}] WARNING: git rev-parse HEAD failed; skipping.")
        return False
    old_head = head_res.stdout.strip()

    if dry_run:
        log(f"[{name}] [dry-run] Would fetch origin and fast-forward git `main` from {old_head[:8]} if behind.")
        return True

    fetch = run_cmd([*base, "fetch", "origin"])
    if fetch.returncode != 0:
        log(f"[{name}] WARNING: git fetch failed ({fetch.stderr.strip()}); skipping.")
        return False

    counts_res = run_cmd([*base, "rev-list", "--left-right", "--count", "HEAD...origin/main"])
    if counts_res.returncode != 0:
        log(f"[{name}] WARNING: git rev-list failed ({counts_res.stderr.strip()}); skipping.")
        return False
    parts = counts_res.stdout.strip().split()
    if len(parts) != 2:
        log(f"[{name}] WARNING: unexpected rev-list output `{counts_res.stdout.strip()}`; skipping.")
        return False
    ahead, behind = int(parts[0]), int(parts[1])

    if ahead == 0 and behind == 0:
        log(f"[{name}] Already up to date at {old_head[:8]}.")
        return True
    if ahead > 0:
        log(f"[{name}] Skipping: local `main` is ahead/diverged (ahead={ahead}, behind={behind}).")
        return True

    merge = run_cmd([*base, "merge", "--ff-only", "origin/main"])
    if merge.returncode != 0:
        log(f"[{name}] WARNING: git merge --ff-only failed ({merge.stderr.strip()}).")
        return False

    new_head = run_cmd([*base, "rev-parse", "HEAD"]).stdout.strip()
    log(f"[{name}] Updated {old_head[:8]} -> {new_head[:8]} (git).")
    return True


def sync_repo(repo_path: Path, name: str, dry_run: bool) -> bool:
    if (repo_path / ".jj").is_dir():
        return sync_jj_repo(repo_path, name, dry_run)
    if (repo_path / ".git").exists():
        return sync_git_repo(repo_path, name, dry_run)
    log(f"[{name}] Skipping: {repo_path} is neither a .jj nor a .git repository.")
    return True


def clone_repo(repo_url: str, dest: Path, name: str, dry_run: bool) -> bool:
    if dry_run:
        log(f"[{name}] [dry-run] Would clone {repo_url} into {dest}.")
        return True

    dest.parent.mkdir(parents=True, exist_ok=True)
    jj = shutil.which("jj")
    git = shutil.which("git")
    if jj:
        log(f"[{name}] Cloning {repo_url} into {dest} (jj)...")
        res = run_cmd([jj, "git", "clone", repo_url, str(dest)])
    elif git:
        log(f"[{name}] Cloning {repo_url} into {dest} (git)...")
        res = run_cmd([git, "clone", repo_url, str(dest)])
    else:
        log(f"[{name}] ERROR: neither `jj` nor `git` found on PATH.")
        return False

    if res.returncode != 0:
        log(f"[{name}] WARNING: clone failed ({res.stderr.strip()}).")
        return False
    log(f"[{name}] Cloned into {dest}.")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Safely fast-forward haki and external plugins.")
    parser.add_argument("--dry-run", action="store_true", help="Show planned actions without modifying repos.")
    parser.add_argument("--only-external", action="store_true", help="Skip syncing haki itself; only sync external-plugins.json.")
    parser.add_argument(
        "--config-dir",
        type=Path,
        default=Path.home() / ".gemini" / "config",
        help="Path to Antigravity global config directory (default: ~/.gemini/config).",
    )
    parser.add_argument(
        "--best-effort",
        action="store_true",
        help="Always exit 0 even if one or more repositories fail to fetch/clone.",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    all_ok = True

    if not args.only_external:
        if not sync_repo(repo_root, "haki", args.dry_run):
            all_ok = False

    manifest_path = repo_root / "external-plugins.json"
    if manifest_path.is_file():
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception as exc:
            log(f"[external-plugins.json] ERROR: failed to parse manifest: {exc}")
            return 0 if args.best_effort else 1

        plugins_dir = args.config_dir / "plugins"
        for item in data.get("plugins", []):
            name = str(item.get("name", "")).strip()
            repo_url = str(item.get("repository", "")).strip()
            if not name or not repo_url:
                continue
            dest = plugins_dir / name
            if dest.exists() or dest.is_symlink():
                if not sync_repo(dest, name, args.dry_run):
                    all_ok = False
            else:
                if not clone_repo(repo_url, dest, name, args.dry_run):
                    all_ok = False

    if all_ok or args.best_effort:
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
