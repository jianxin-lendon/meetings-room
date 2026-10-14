"""Create / repair the project virtual environment (.venv).

Design goals
------------
* never install project dependencies into the system Python;
* work offline: pip is bootstrapped from the wheel that ships with CPython
  (Lib/ensurepip/_bundled), so no package index is required to create a
  usable environment;
* be idempotent and safe to re-run.

Usage (from the project root):

    python scripts/setup_venv.py              # create or repair .venv
    python scripts/setup_venv.py --force      # delete and recreate .venv
    python scripts/setup_venv.py --isolated   # require a fully isolated venv
                                              # (fails instead of reusing the
                                              #  system site-packages)

Two environment flavours are possible:

1. Fully isolated venv - pip installs every dependency into .venv. Use this
   when a package index (PyPI or an internal mirror) is reachable.
2. Reuse-system venv - .venv has its own interpreter and pip, and is created
   with --system-site-packages so that already-installed global packages can
   be imported when the index is unreachable. Nothing is written to the
   system Python; run this script again (or pip install -r requirements.txt
   inside .venv) once the index is available to make it fully self-contained.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENV = ROOT / ".venv"
TMP = ROOT / "var" / "tmp"
REQUIREMENTS = ROOT / "requirements.txt"


def venv_python(venv: Path = VENV) -> Path:
    if os.name == "nt":
        return venv / "Scripts" / "python.exe"
    return venv / "bin" / "python"


def run(args, description, timeout=600, check=False):
    """Run a command, echoing it first; return (ok, combined_output)."""
    print("  $ " + " ".join(str(a) for a in args))
    env = dict(os.environ)
    env["TEMP"] = str(TMP)
    env["TMP"] = str(TMP)
    env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    try:
        result = subprocess.run(
            [str(a) for a in args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
        )
    except subprocess.TimeoutExpired:
        print("    ! timed out after " + str(timeout) + "s: " + description)
        return False, ""
    output = (result.stdout or "") + (result.stderr or "")
    if check and result.returncode != 0:
        print(output.strip()[-2000:])
    return result.returncode == 0, output


def pip_available(python: Path) -> bool:
    ok, output = run([python, "-m", "pip", "--version"], "check pip", timeout=120)
    return ok and "pip" in output


def bootstrap_pip_from_bundled_wheel(python: Path) -> bool:
    """Install pip into the venv without any network access."""
    ok, output = run(
        [sys.executable, "-c",
         "import ensurepip, os; print(os.path.dirname(ensurepip.__file__))"],
        "locate bundled pip wheels",
        timeout=120,
    )
    bundled = Path(output.strip().splitlines()[-1]) / "_bundled" if ok and output.strip() else None
    if not bundled or not bundled.is_dir():
        print("    ! could not locate ensurepip bundled wheels")
        return False

    ok, _ = run(
        [sys.executable, "-m", "pip", "--python", VENV, "install",
         "--no-index", "--no-deps", "--find-links", bundled, "pip"],
        "install pip from bundled wheel",
        timeout=300,
    )
    if ok and pip_available(python):
        return True

    # Fallback: pip ships as a plain (zip) wheel, so unpack it into site-packages.
    wheels = sorted(bundled.glob("pip-*.whl"))
    if not wheels:
        print("    ! no bundled pip wheel found")
        return False
    site_packages = VENV / ("Lib/site-packages" if os.name == "nt" else "lib/python3/site-packages")
    if os.name != "nt":
        candidates = list((VENV / "lib").glob("python*/site-packages"))
        site_packages = candidates[0] if candidates else site_packages
    site_packages.mkdir(parents=True, exist_ok=True)
    print("  $ unpacking " + wheels[-1].name + " -> " + str(site_packages))
    with zipfile.ZipFile(wheels[-1]) as archive:
        archive.extractall(site_packages)
    return pip_available(python)


def create_venv(isolated: bool) -> bool:
    print("[1/4] creating virtual environment at " + str(VENV))
    TMP.mkdir(parents=True, exist_ok=True)
    base_args = [sys.executable, "-m", "venv", str(VENV)]
    if not isolated:
        base_args.append("--system-site-packages")

    ok, output = run(base_args, "create venv", timeout=600)
    if ok:
        return True

    print("    ! standard venv creation failed (ensurepip is unavailable in this sandbox)")
    print("    ! retrying with --without-pip; pip will be bootstrapped from the bundled wheel")
    shutil.rmtree(VENV, ignore_errors=True)
    fallback = [sys.executable, "-m", "venv", str(VENV), "--without-pip"]
    if not isolated:
        fallback.append("--system-site-packages")
    ok, output = run(fallback, "create venv without pip", timeout=600)
    if not ok:
        print(output.strip()[-2000:])
    return ok


def install_requirements(python: Path) -> bool:
    print("[3/4] installing requirements into the venv")
    ok, output = run(
        [python, "-m", "pip", "install", "--timeout", "8", "--retries", "0",
         "-r", REQUIREMENTS],
        "pip install -r requirements.txt",
        timeout=240,
    )
    if ok:
        return True
    tail = "\n".join(output.strip().splitlines()[-6:])
    print("    ! dependency install failed (package index unreachable?)")
    if tail:
        print("      " + tail.replace("\n", "\n      "))
    return False


def verify(python: Path) -> bool:
    print("[4/4] verifying imports")
    code = ("import fastapi, sqlalchemy, pymysql, jwt, bcrypt, uvicorn, pydantic;"
            "print('   fastapi', fastapi.__version__, '| sqlalchemy', sqlalchemy.__version__,"
            "'| pydantic', pydantic.VERSION, '| uvicorn', uvicorn.__version__)")
    ok, output = run([python, "-c", code], "import check", timeout=180)
    if output.strip():
        print(output.strip()[-1200:])
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description="Create the project virtual environment")
    parser.add_argument("--force", action="store_true", help="delete an existing .venv first")
    parser.add_argument("--isolated", action="store_true",
                        help="do not fall back to --system-site-packages")
    parser.add_argument("--skip-install", action="store_true",
                        help="only create/repair the venv and its pip, do not touch the index")
    args = parser.parse_args()

    if args.force and VENV.exists():
        resolved = VENV.resolve()
        if resolved.parent != ROOT or resolved.name != ".venv":
            raise SystemExit("refusing to delete unexpected path: " + str(resolved))
        print("removing existing " + str(resolved))
        shutil.rmtree(resolved, ignore_errors=True)

    python = venv_python()
    created = False
    if not python.exists():
        if not create_venv(args.isolated):
            print("failed to create the virtual environment")
            return 1
        created = True
    else:
        print("[1/4] reusing existing venv at " + str(VENV))

    print("[2/4] ensuring pip is available inside the venv")
    if not pip_available(python):
        if not bootstrap_pip_from_bundled_wheel(python):
            print("failed to bootstrap pip into the venv")
            return 1
        print("    pip bootstrapped from the bundled wheel (offline)")
    else:
        print("    pip already present")

    if args.skip_install:
        print("[3/4] skipped dependency installation (--skip-install)")
        isolated_ready = False
    else:
        isolated_ready = install_requirements(python)
    ok = verify(python)

    print("")
    print("=" * 66)
    if isolated_ready:
        print("虚拟环境已就绪（完全隔离，依赖安装在 .venv 内）")
    else:
        print("虚拟环境已就绪（离线模式：venv 自带解释器与 pip，依赖暂时复用系统已安装的包）")
        print("联网后执行以下命令即可让 .venv 完全自包含：")
        print("  " + str(python) + " -m pip install -r requirements.txt")
    print("")
    print("启动方式：")
    print("  .\\scripts\\run_dev.ps1                 # 自动优先使用 .venv")
    print("  " + str(python) + " -m uvicorn app.main:app --host 127.0.0.1 --port 8000")
    if not isolated_ready:
        print("")
        print("如需彻底不需要系统包，请在有网络/内网镜像时执行：")
        print("  python scripts/setup_venv.py --force --isolated")
    if created:
        print("")
        print("提示：.venv 已创建，请勿提交到版本库（见 .gitignore）。")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
