# fetch.py - fetch the pinned third-party sources the firmware builds against.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""Clone each dependency at an exact commit into third_party/src/ (gitignored)
and apply our patches from third_party/patches/<name>/. Re-running is cheap:
a directory whose marker shows the right commit and patches is left alone;
anything else is fetched afresh. The checkouts keep no .git. Pass --force to
re-fetch everything.

Every pin is a full commit hash, so a moved tag or branch can't change what
gets built. microReticulum is pinned to upstream pull request 117 (RNS 1.6
proof-of-work stamps), which isn't merged yet; GitHub keeps pull/117/head
fetchable even if the author deletes the branch."""
import argparse
import hashlib
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "src"          # --dest moves it (the Linux interop runner uses that)
PATCHES = HERE / "patches"

# name: (url, ref to fetch, commit, licence)
DEPS = {
    "microReticulum": ("https://github.com/attermann/microReticulum.git", "pull/117/head",
                       "395eb2e0ff336497f99e530e5c7f3dc0aeddaa15", "Apache-2.0"),
    "Crypto": ("https://github.com/attermann/Crypto.git", "master",
               "984dc891330986c302a86c4e312d4f5abcc28359", "MIT"),
    "microStore": ("https://github.com/attermann/microStore.git", "master",
                   "d5282e6d8849dfd3a2ba9999a5ef403310ed292d", "Apache-2.0"),
    "MsgPack": ("https://github.com/hideakitai/MsgPack.git", "v0.4.2",
                "1f552c31b940d6e9063ee17a4b3fa10c47b27169", "MIT"),
    "ArxContainer": ("https://github.com/hideakitai/ArxContainer.git", "v0.7.0",
                     "d6affcd0bc83219b863c20abf7c269214db8db2a", "MIT"),
    "ArxTypeTraits": ("https://github.com/hideakitai/ArxTypeTraits.git", "v0.3.2",
                      "702de9cc59c7e047cdc169ae3547718b289d2c02", "MIT"),
    "DebugLog": ("https://github.com/hideakitai/DebugLog.git", "v0.8.4",
                 "b581f7dde6c276c5df684e2328f406d9754d2f46", "MIT"),
    "ArduinoJson": ("https://github.com/bblanchon/ArduinoJson.git", "v7.4.2",
                    "733bc4ee82630c88c0a619a883cd3a206efae977", "MIT"),
}


def git(*args, cwd=None, check=True):
    # autocrlf off: our patches are LF and must apply to LF sources on Windows too
    return subprocess.run(["git", "-c", "core.autocrlf=false", *args], cwd=cwd, check=check,
                          capture_output=True, text=True)


def patches_for(name):
    d = PATCHES / name
    return sorted(d.glob("*.patch")) if d.is_dir() else []


MARKER = ".rnsgw-fetched"   # what was built: the commit and each patch's digest


def wanted(name, commit):
    lines = [commit] + [f"{hashlib.sha256(p.read_bytes()).hexdigest()} {p.name}" for p in patches_for(name)]
    return "\n".join(lines) + "\n"


def up_to_date(name, commit):
    m = SRC / name / MARKER
    return m.exists() and m.read_text() == wanted(name, commit)


def _writable(func, path, _exc):
    # git marks its object files read-only, which stops rmtree on Windows
    os.chmod(path, stat.S_IWRITE)
    func(path)


def has_commit(d, commit):
    return git("cat-file", "-e", commit + "^{commit}", cwd=d, check=False).returncode == 0


def fetch(name, url, ref, commit):
    """Fresh shallow clone at the pinned commit, patched, then its .git removed.
    Without .git the tree is plain files: the repo's drift check no longer
    sees eight nested repositories with "uncommitted" (patched) changes, and
    nobody is tempted to commit inside them. The marker records what was
    built, so a changed pin or patch triggers a re-fetch."""
    d = SRC / name
    if d.exists():
        shutil.rmtree(d, onexc=_writable)
    d.mkdir(parents=True)
    git("init", "-q", cwd=d)
    git("remote", "add", "origin", url, cwd=d)
    git("fetch", "-q", "--depth", "1", "origin", commit, cwd=d, check=False)
    if not has_commit(d, commit):
        git("fetch", "-q", "origin", ref, cwd=d)   # servers that refuse fetch-by-hash
    git("checkout", "-q", "--detach", commit, cwd=d)
    for p in patches_for(name):
        r = git("apply", str(p), cwd=d, check=False)
        if r.returncode != 0:
            sys.exit(f"{name}: {p.name} does not apply:\n{r.stderr}")
        print(f"  {name}: applied {p.name}")
    shutil.rmtree(d / ".git", onexc=_writable)
    (d / MARKER).write_text(wanted(name, commit))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--force", action="store_true", help="re-fetch everything")
    ap.add_argument("--dest", type=Path, help="fetch into this directory instead of third_party/src")
    args = ap.parse_args()
    global SRC
    if args.dest:
        SRC = args.dest.resolve()
    SRC.mkdir(exist_ok=True)
    for name, (url, ref, commit, _lic) in DEPS.items():
        if not args.force and up_to_date(name, commit):
            print(f"{name}: up to date at {commit[:10]}")
            continue
        print(f"{name}: preparing {commit[:10]} ({ref})")
        fetch(name, url, ref, commit)
    return 0


if __name__ == "__main__":
    sys.exit(main())
