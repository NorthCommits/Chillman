import importlib
import os
import sys


def test_importing_app_main_does_not_read_settings():
    saved = {k: os.environ.pop(k, None) for k in list(os.environ) if k.startswith("CHILMAN_") or k == "AWS_REGION"}
    try:
        for name in list(sys.modules):
            if name == "app.main" or name.startswith("app.main."):
                del sys.modules[name]
        importlib.import_module("app.main")
    finally:
        for k, v in saved.items():
            if v is not None:
                os.environ[k] = v
