import shutil
import subprocess
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
BUILD_DIR = BACKEND / "build" / "lambda"
APP_DIR = BACKEND / "app"
REQUIREMENTS = BUILD_DIR / "requirements.txt"

PYTHON_VERSION = "3.13"
PLATFORM = "x86_64-manylinux2014"
PRUNED_PACKAGES = ["boto3", "uvicorn"]


def main() -> None:
    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)
    BUILD_DIR.mkdir(parents=True)
    shutil.copytree(APP_DIR, BUILD_DIR / "app")

    export_cmd = [
        "uv",
        "export",
        "--no-dev",
        "--no-emit-project",
        "--no-hashes",
        "--format",
        "requirements.txt",
        "--output-file",
        str(REQUIREMENTS),
    ]
    for package in PRUNED_PACKAGES:
        export_cmd.extend(["--prune", package])
    subprocess.run(export_cmd, check=True, cwd=BACKEND)

    install_cmd = [
        "uv",
        "pip",
        "install",
        "--target",
        str(BUILD_DIR),
        "--python-platform",
        PLATFORM,
        "--python-version",
        PYTHON_VERSION,
        "--requirement",
        str(REQUIREMENTS),
    ]
    subprocess.run(install_cmd, check=True)
    print(f"Built Lambda package at {BUILD_DIR}")


if __name__ == "__main__":
    main()
