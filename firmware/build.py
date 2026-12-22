# build.py - build the firmware for QEMU or for the real board.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""Usage:  python build.py qemu|hw|relay [--clean]

qemu  the emulator build: simulated board over UART1, OpenETH, test hooks.
      Also writes build-qemu/flash.bin and qemu_efuse.bin for sim/run_qemu.py.
hw    the Heltec build. It compiles; nothing has run it on a board yet.
relay the same with WiFi off when nobody uses the booth (sdkconfig.relay).

Needs ESP-IDF v6.1.1 (IDF_PATH, default ~/esp/esp-idf-v6.1.1) with its tools
installed: idf_tools.py install --targets=esp32s3 required qemu-xtensa, then
idf_tools.py install-python-env. Run those from PowerShell or cmd: ESP-IDF
refuses to run when it sees Git Bash (MSYSTEM), and this script hides that
variable from it for the same reason.

ESP-IDF also mishandles spaces in paths, and this repo lives under
"Programs (Scripts)", so the build runs through a junction in %TEMP% that
points back at this folder. The output still lands here.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
IDF = Path(os.environ.get("IDF_PATH") or Path.home() / "esp" / "esp-idf-v6.1.1")
CONFIGS = {
    "qemu": ("build-qemu", "sdkconfig.defaults;sdkconfig.qemu"),
    "hw": ("build-hw", "sdkconfig.defaults"),
    "relay": ("build-relay", "sdkconfig.defaults;sdkconfig.relay"),
}
FLASH_SIZE = "16MB"


def idf_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k != "MSYSTEM"}
    env["IDF_PATH"] = str(IDF)
    out = subprocess.run([sys.executable, str(IDF / "tools" / "idf_tools.py"), "export",
                          "--format", "key-value"], env=env, capture_output=True, text=True)
    if out.returncode:
        sys.exit("idf_tools.py export failed:\n" + out.stderr)
    for line in out.stdout.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            env[k] = v.replace("%PATH%", env.get("PATH", "")).replace("$PATH", env.get("PATH", ""))
    return env


def idf_python(env: dict[str, str]) -> str:
    venv = env.get("IDF_PYTHON_ENV_PATH")
    if not venv:
        sys.exit("IDF_PYTHON_ENV_PATH not set: run idf_tools.py install-python-env")
    exe = Path(venv) / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not exe.exists():
        sys.exit(f"no ESP-IDF Python at {exe}")
    return str(exe)


def spaceless(path: Path) -> Path:
    """A path to this folder with no spaces in it: the folder itself, or a junction."""
    if " " not in str(path):
        return path
    link = Path(tempfile.gettempdir()) / "rnsgw-firmware"
    if " " in str(link):
        sys.exit(f"temp folder {link.parent} has spaces too; set TEMP to a path without")
    if link.exists():
        if link.resolve() == path:
            return link
        os.rmdir(link)   # a junction to somewhere else: rmdir removes the link, not the target
    subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(path)], check=True,
                   capture_output=True)
    return link


def main() -> int:
    args = sys.argv[1:]
    if not args or args[0] not in CONFIGS:
        print(__doc__)
        return 2
    target = args[0]
    build_dir, defaults = CONFIGS[target]
    # The Reticulum stack's sources are fetched at pinned commits, not stored here
    r = subprocess.run([sys.executable, str(HERE / "third_party" / "fetch.py")])
    if r.returncode:
        return r.returncode
    # The booth page goes into flash: pack it into main/booth_files.c first
    r = subprocess.run([sys.executable, str(HERE / "pack_booth.py")])
    if r.returncode:
        return r.returncode
    env = idf_env()
    py = idf_python(env)
    src = spaceless(HERE)
    if "--clean" in args:
        shutil.rmtree(HERE / build_dir, ignore_errors=True)
    # ESP-IDF reads the defaults only when it first writes sdkconfig, so a
    # change to them would do nothing in a folder that has been built before
    made = HERE / build_dir / "sdkconfig"
    if made.exists() and any((HERE / d).stat().st_mtime > made.stat().st_mtime for d in defaults.split(";")):
        made.unlink()
    cmd = [py, str(IDF / "tools" / "idf.py"), "-C", str(src), "-B", str(src / build_dir),
           f"-DSDKCONFIG={src / build_dir / 'sdkconfig'}", f"-DSDKCONFIG_DEFAULTS={defaults}",
           "set-target", "esp32s3"] if not (HERE / build_dir / "sdkconfig").exists() else None
    if cmd:
        r = subprocess.run(cmd, env=env, cwd=src)
        if r.returncode:
            return r.returncode
    r = subprocess.run([py, str(IDF / "tools" / "idf.py"), "-C", str(src), "-B", str(src / build_dir),
                        f"-DSDKCONFIG={src / build_dir / 'sdkconfig'}",
                        f"-DSDKCONFIG_DEFAULTS={defaults}", "build"], env=env, cwd=src)
    if r.returncode:
        return r.returncode
    if target == "qemu":
        out = src / build_dir
        r = subprocess.run([py, "-m", "esptool", "--chip", "esp32s3", "merge-bin",
                            f"--pad-to-size={FLASH_SIZE}", "-o", "flash.bin", "@flash_args"],
                           env=env, cwd=out)
        if r.returncode:
            return r.returncode
        code = ("import sys; sys.path.insert(0, sys.argv[1]); "
                "from idf_py_actions.qemu_ext import QEMU_TARGETS; "
                "open(sys.argv[2], 'wb').write(QEMU_TARGETS['esp32s3'].default_efuse)")
        r = subprocess.run([py, "-c", code, str(IDF / "tools"), str(out / "qemu_efuse.bin")],
                           env=env, cwd=out)
        if r.returncode:
            return r.returncode
        print(f"flash image: {HERE / build_dir / 'flash.bin'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
