# -*- coding: utf-8 -*-
"""Run the offline suite with the same Python major/minor as the client."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'client'))
sys.path.insert(0, ROOT)

suite = unittest.defaultTestLoader.discover(os.path.join(ROOT, 'tests'),
                                            pattern='test_*.py')
result = unittest.TextTestRunner(verbosity=2).run(suite)
sys.exit(0 if result.wasSuccessful() else 1)
