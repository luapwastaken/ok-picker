import importlib
import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class ImportGuardTests(unittest.TestCase):
    """ok_picker/__init__.py registers the docker with Krita, so it imports krita. Outside Krita that must
    be quietly skipped, but a krita module that is there and broken must not be."""

    def setUp(self):
        self._saved = {
            k: sys.modules.pop(k)
            for k in list(sys.modules)
            if k == "ok_picker" or k.startswith("ok_picker.") or k == "krita"
        }

    def tearDown(self):
        for k in [k for k in sys.modules if k == "ok_picker" or k.startswith("ok_picker.") or k == "krita"]:
            del sys.modules[k]
        sys.modules.update(self._saved)

    def test_no_krita_module_is_fine(self):
        sys.modules["krita"] = None  # `import krita` fails as it does outside Krita
        importlib.import_module("ok_picker")

    def test_a_folder_called_krita_is_fine(self):
        # tests/krita is on the path when unittest runs: a namespace package with no Krita in it
        namespace = types.ModuleType("krita")
        namespace.__path__ = [str(Path(__file__).resolve().parent / "krita")]
        sys.modules["krita"] = namespace
        importlib.import_module("ok_picker")

    def test_a_real_krita_module_that_lacks_a_name_is_an_error(self):
        broken = types.ModuleType("krita")
        broken.__file__ = "C:/Program Files/Krita (x64)/lib/krita-python-libs/krita/__init__.py"
        sys.modules["krita"] = broken
        with self.assertRaises(ImportError):
            importlib.import_module("ok_picker")


if __name__ == "__main__":
    unittest.main()
