"""Run the demo, check two files, or verify the project from a clean clone."""
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parent


def find_uv():
    installed = shutil.which("uv")
    if installed:
        return installed
    # Keep the bootstrap tool separate from the project's managed .venv.
    folder = ROOT / ".runner"
    name = "uv.exe" if sys.platform == "win32" else "uv"
    candidates = [folder / directory / name for directory in ("bin", "Scripts")]
    if not any(binary.is_file() for binary in candidates):
        print("Installing uv in .runner/ for this project.", file=sys.stderr, flush=True)
        subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
                        "--quiet", "--upgrade", "--target", folder, "uv==0.9.26"], check=True, stdout=sys.stderr)
    for binary in candidates:
        if binary.is_file():
            return binary
    raise OSError("Could not find the uv executable after installation.")


def main(args):
    if "--rules-only" in args:
        return subprocess.call([sys.executable, ROOT / "checker.py", *args])
    python = [find_uv(), "run", "--project", ROOT, "--locked", "python"]
    if args in (["--verify"], ["--verify", "--errors"]):
        subprocess.run([*python, "-m", "unittest"], cwd=ROOT, check=True)
        return subprocess.call([*python, "evaluate.py", *args[1:]], cwd=ROOT)
    return subprocess.call([*python, ROOT / "checker.py", *args])


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"{error}\nFor a standard-library demo, run python checker.py --rules-only.")
