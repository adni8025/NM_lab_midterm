import argparse
import os
import sys
import time
from pathlib import Path
from urllib.parse import quote

import requests
from git import Repo, InvalidGitRepositoryError, GitCommandError

EXTS = {".py", ".txt", ".jpg"}

def collect_files(repo_dir: Path):
    out = []
    for root, dirs, files in os.walk(repo_dir):
        if ".git" in dirs:
            dirs.remove(".git")
        for fn in files:
            p = Path(root) / fn
            if p.suffix.lower() in EXTS:
                out.append(p.relative_to(repo_dir).as_posix())
    return sorted(set(out))

def ensure_repo(repo_dir: Path):
    try:
        return Repo(repo_dir)
    except InvalidGitRepositoryError:
        return Repo.init(repo_dir)

def ensure_git_identity(repo: Repo, name: str, email: str):
    with repo.config_writer() as cw:
        try:
            _ = cw.get_value("user", "name")
        except Exception:
            cw.set_value("user", "name", name)
        try:
            _ = cw.get_value("user", "email")
        except Exception:
            cw.set_value("user", "email", email)

def github_create_repo(user: str, token: str, repo_name: str, private: bool):
    url = "https://api.github.com/user/repos"
    headers = {"Authorization": f"token {token}", "Accept": "application/vnd.github+json"}
    payload = {"name": repo_name, "private": bool(private)}
    r = requests.post(url, headers=headers, json=payload, timeout=20)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"GitHub repo create failed: {r.status_code} {r.text}")
    return r.json()

def github_delete_repo_if_exists(user: str, token: str, repo_name: str):
    url = f"https://api.github.com/repos/{user}/{repo_name}"
    headers = {"Authorization": f"token {token}", "Accept": "application/vnd.github+json"}
    r = requests.get(url, headers=headers, timeout=20)
    if r.status_code == 200:
        d = requests.delete(url, headers=headers, timeout=20)
        if d.status_code not in (204,):
            raise RuntimeError(f"GitHub repo delete failed: {d.status_code} {d.text}")

def set_remote(repo: Repo, remote_name: str, url: str):
    if remote_name in [r.name for r in repo.remotes]:
        repo.git.remote("set-url", remote_name, url)
    else:
        repo.create_remote(remote_name, url)

def ensure_branch(repo: Repo, branch: str):
    try:
        repo.git.checkout(branch)
    except GitCommandError:
        repo.git.checkout("-b", branch)

def list_local_changes(repo: Repo):
    lines = repo.git.status("--porcelain").splitlines()
    paths = []
    for line in lines:
        if not line.strip():
            continue
        p = line[3:].strip()
        if p.startswith('"') and p.endswith('"'):
            p = p[1:-1]
        paths.append(p)
    return sorted(set(paths))

def filter_ext(paths):
    return sorted({p for p in paths if Path(p).suffix.lower() in EXTS})

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo-dir", default=".", help="Local directory to use as the git repo")
    ap.add_argument("--github-user", default="adni8025")
    ap.add_argument("--token", default=os.environ.get("GITHUB_TOKEN"))
    ap.add_argument("--repo-name", default="NM_lab_midterm", help="Base repo name")
    ap.add_argument("--private", action="store_true")
    ap.add_argument("--branch", default="main")
    ap.add_argument("--git-name", default="adni8025")
    ap.add_argument("--git-email", default="adni8025@users.noreply.github.com")
    ap.add_argument("--remote-name", default="origin")
    ap.add_argument("--force-new", action="store_true", help="Always create a new repo name (timestamped)")
    ap.add_argument("--delete-if-exists", action="store_true", help="Delete repo if it already exists (DANGEROUS)")
    args = ap.parse_args()

    if not args.token:
        print("ERROR: set GITHUB_TOKEN or pass --token")
        sys.exit(1)

    repo_dir = Path(args.repo_dir).resolve()
    repo = ensure_repo(repo_dir)
    ensure_git_identity(repo, args.git-name if hasattr(args, "git-name") else args.git_name, args.git-email if hasattr(args, "git-email") else args.git_email)

    base = args.repo_name
    if args.force_new:
        base = f"{base}_{time.strftime('%Y%m%d_%H%M%S')}"

    if args.delete_if_exists:
        github_delete_repo_if_exists(args.github_user, args.token, base)

    created = github_create_repo(args.github_user, args.token, base, args.private)

    clean_url = created["clone_url"]
    auth_url = clean_url.replace("https://", f"https://{quote(args.github_user)}:{quote(args.token)}@")

    set_remote(repo, args.remote_name, auth_url)
    ensure_branch(repo, args.branch)

    try:
        repo.remote(args.remote_name).fetch()
    except Exception:
        pass

    files = collect_files(repo_dir)
    if not files:
        print("No .py/.txt/.jpg files found to push.")
        return

    repo.index.add(files)
    staged = filter_ext(repo.git.diff("--cached", "--name-only").splitlines())

    if staged:
        msg = f"Initial lab upload ({time.strftime('%Y-%m-%d %H:%M:%S')})"
        repo.index.commit(msg)

    try:
        repo.git.push("--set-upstream", args.remote_name, args.branch)
    except GitCommandError:
        repo.git.push(args.remote_name, args.branch)

    changed = filter_ext(list_local_changes(repo))
    if changed:
        repo.index.add(changed)
        staged2 = filter_ext(repo.git.diff("--cached", "--name-only").splitlines())
        if staged2:
            repo.index.commit(f"Update modified lab files ({time.strftime('%Y-%m-%d %H:%M:%S')})")
            repo.git.push(args.remote_name, args.branch)

    set_remote(repo, args.remote_name, clean_url)
    print(f"Repo created: https://github.com/{args.github_user}/{base}")
    print("Done.")

if __name__ == "__main__":
    main()
