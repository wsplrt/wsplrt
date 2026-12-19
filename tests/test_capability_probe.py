# -*- coding: utf-8 -*-
from __future__ import print_function

import json
import os
import shutil
import sys
import tempfile
import unittest


ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(ROOT, 'diagnostics', 'capability'))
import mod_wsplrt_capability as probe

try:
    import builtins
except ImportError:
    import __builtin__ as builtins


class Handle(object):
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


class FakeImp(object):
    PY_SOURCE = 1
    PY_COMPILED = 2
    C_EXTENSION = 3
    PKG_DIRECTORY = 5
    PY_BUILTIN = 6

    def __init__(self):
        self.calls = []
        self.handles = []

    def get_magic(self):
        return b'\x03\xf3\x0d\x0a'

    def find_module(self, name):
        self.calls.append(name)
        if name == '_ctypes':
            raise ImportError('simulated missing module')
        if name == 'nt':
            return None, 'nt', ('', '', self.PY_BUILTIN)
        if name == 'ctypes':
            handle = Handle()
            self.handles.append(handle)
            return handle, '/private/account/ctypes', ('', '', self.PKG_DIRECTORY)
        return None, '/private/account/' + name + '.pyd', ('.pyd', 'rb', self.C_EXTENSION)


class Sink(object):
    def write(self, value):
        pass

    def flush(self):
        pass


class CapabilityProbeTests(unittest.TestCase):
    def test_discovery_does_not_import_targets_and_hides_paths(self):
        fake_imp = FakeImp()
        original_find_root = probe._find_game_root
        original_import = builtins.__import__

        def guarded_import(name, *args, **kwargs):
            if name.split('.')[0] in probe.MODULE_NAMES:
                raise AssertionError('target module imported: ' + name)
            return original_import(name, *args, **kwargs)

        try:
            probe._find_game_root = lambda: None
            builtins.__import__ = guarded_import
            report, root = probe.collect_report(fake_imp)
        finally:
            builtins.__import__ = original_import
            probe._find_game_root = original_find_root

        self.assertIsNone(root)
        self.assertEqual(list(probe.MODULE_NAMES), fake_imp.calls)
        self.assertEqual('03f30d0a', report['sys']['magic'])
        self.assertEqual('missing', report['modules']['_ctypes']['origin'])
        self.assertEqual('builtin', report['modules']['nt']['origin'])
        self.assertEqual('package', report['modules']['ctypes']['origin'])
        self.assertTrue(fake_imp.handles[0].closed)
        serialized = json.dumps(report, sort_keys=True)
        self.assertNotIn('/private', serialized)
        self.assertNotIn('account', serialized)
        self.assertFalse(report['design']['native_code_loaded'])
        self.assertFalse(report['design']['process_started'])

    def test_os_probe_checks_presence_without_calling_process_apis(self):
        class FakeOs(object):
            name = 'nt'
            P_NOWAIT = 1

            @staticmethod
            def forbidden():
                raise AssertionError('process API was called')

            spawnv = forbidden
            system = forbidden
            popen = forbidden

        result = probe._os_capabilities(FakeOs())
        self.assertTrue(result['spawnv_present'])
        self.assertTrue(result['P_NOWAIT_present'])
        self.assertTrue(result['system_present'])
        self.assertTrue(result['popen_present'])

    def test_report_is_confined_to_own_relative_path(self):
        directory = tempfile.mkdtemp(prefix='wotgp-capability-test-')
        fake_imp = FakeImp()
        original_find_root = probe._find_game_root
        original_stdout = sys.stdout
        try:
            os.makedirs(os.path.join(directory, 'win64'))
            for path in (os.path.join(directory, 'version.xml'),
                         os.path.join(directory, 'win64', 'Tanki.exe'),
                         os.path.join(directory, 'python27.dll')):
                with open(path, 'wb') as handle:
                    handle.write(b'')
            probe._find_game_root = lambda: directory
            sys.stdout = Sink()
            report, root = probe.collect_report(fake_imp)
            relative = probe.write_report(report, root)
        finally:
            sys.stdout = original_stdout
            probe._find_game_root = original_find_root

        try:
            self.assertEqual(directory, root)
            self.assertEqual(probe.REPORT_RELATIVE_PATH, relative)
            destination = os.path.join(directory, *relative.split('/'))
            with open(destination, 'rb') as handle:
                raw = handle.read()
            self.assertNotIn(directory.encode('utf-8'), raw)
            self.assertNotIn(b'/private', raw)
            decoded = json.loads(raw.decode('utf-8'))
            self.assertTrue(decoded['filesystem']['candidates']['python27.dll'])
            self.assertEqual(directory, probe._find_game_root(directory))
        finally:
            shutil.rmtree(directory)

    def test_entry_contains_collector_and_report_errors(self):
        original_collect = probe.collect_report
        original_write = probe.write_report
        original_stdout = sys.stdout
        try:
            sys.stdout = Sink()

            def fail_collect():
                raise RuntimeError('simulated collector failure')

            probe.collect_report = fail_collect
            probe.init()
            probe.collect_report = lambda: ({'schema': 1}, None)

            def fail_write(report, root):
                raise OSError('simulated report failure')

            probe.write_report = fail_write
            probe.init()
            self.assertIsNone(probe.fini())
        finally:
            probe.collect_report = original_collect
            probe.write_report = original_write
            sys.stdout = original_stdout


if __name__ == '__main__':
    unittest.main()
