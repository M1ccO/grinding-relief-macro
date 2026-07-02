"""Run the unittest suite inside FreeCADCmd."""

import os
import sys
import unittest


sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

suite = unittest.defaultTestLoader.discover(
    os.path.join(ROOT, "tests"),
    pattern="test_*.py",
    top_level_dir=ROOT,
)
result = unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(0 if result.wasSuccessful() else 1)
