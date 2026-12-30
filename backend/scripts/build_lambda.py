import shutil
import subprocess
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
BUILD_DIR = BACKEND / "build" / "lambda"
APP_DIR = BACKEND / "app"

RUNTIME_PACKAGES = [
    "fastapi",
    "pydantic>=2",
    "pydantic-settings>=2",
    "mangum",
    "cryptography",
]

PYTHON_VERSION = "3.13"
PLATFORM = "x86_64-manylinux2014"


def main() -> None:
    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)
    BUILD_DIR.mkdir(parents=True)
    shutil.copytree(APP_DIR, BUILD_DIR / "app")

    cmd = [
        "uv",
        "pip",
        "install",
        "--target",
        str(BUILD_DIR),
        "--python-platform",
        PLATFORM,
        "--python-version",
        PYTHON_VERSION,
        *RUNTIME_PACKAGES,
    ]
    subprocess.run(cmd, check=True)
    print(f"Built Lambda package at {BUILD_DIR}")


if __name__ == "__main__":
    main()
