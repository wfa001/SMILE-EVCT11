"""Load pure production modules with relative imports, without HA's __init__."""
import importlib
from pathlib import Path
import sys
from types import ModuleType

_PACKAGE = '_alphaess_bridge_pure_tests'
_ROOT = Path(__file__).resolve().parents[1] / 'custom_components' / 'alphaess_portal_bridge'


def load_pure_module(name):
    if _PACKAGE not in sys.modules:
        package = ModuleType(_PACKAGE)
        package.__path__ = [str(_ROOT)]
        sys.modules[_PACKAGE] = package
    return vars(importlib.import_module(f'{_PACKAGE}.{name}'))
