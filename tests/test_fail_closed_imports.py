# -*- coding: utf-8 -*-
"""Subprocess regressions for import-time failures in the game client."""
from __future__ import print_function

import os
import subprocess
import sys
import textwrap
import unittest


ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))


def script_for(target, message, body):
    lines = [
        'from __future__ import print_function',
        'import os',
        'import sys',
        'try:',
        '    import builtins',
        'except ImportError:',
        '    import __builtin__ as builtins',
        'ROOT = ' + repr(ROOT),
        'TARGET = ' + repr(target),
        'MESSAGE = ' + repr(message),
        'sys.path.insert(0, os.path.join(ROOT, "client"))',
        'original_import = builtins.__import__',
        'def blocked_import(name, *args, **kwargs):',
        '    if name == TARGET or name.startswith(TARGET + "."):',
        '        raise ImportError(MESSAGE)',
        '    return original_import(name, *args, **kwargs)',
        'builtins.__import__ = blocked_import',
        '',
    ]
    return '\n'.join(lines) + textwrap.dedent(body)


def run_python(source):
    process = subprocess.Popen(
        [sys.executable, '-c', source], cwd=ROOT,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    stdout, stderr = process.communicate()
    return (process.returncode,
            stdout.decode('utf-8', 'replace'),
            stderr.decode('utf-8', 'replace'))


class FailClosedImportTests(unittest.TestCase):
    def test_missing_ctypes_is_contained_until_native_load(self):
        body = '''\
            from wsplrt_wotgp.native import NativeBridge, NativeError
            from wsplrt_wotgp.runtime import WotgpClient
            bridge = NativeBridge('unused')
            try:
                bridge.load({})
            except NativeError as exc:
                if '_ctypes' not in str(exc):
                    raise
            else:
                raise AssertionError('missing ctypes was not rejected')
            print('PASS missing ctypes import/load fail-closed')
        '''
        code, stdout, stderr = run_python(script_for(
            'ctypes', 'No module named _ctypes', body))
        self.assertEqual(0, code, stderr)
        self.assertIn('PASS missing ctypes import/load fail-closed', stdout)

    def test_missing_ctypes_full_init_preserves_disabled_settings(self):
        body = '''\
            import shutil
            import tempfile
            import types
            import wsplrt_wotgp.runtime as runtime

            directory = tempfile.mkdtemp(prefix='wotgp-missing-ctypes-')
            original_name = os.name
            had_replace = hasattr(os, 'replace')
            original_replace = getattr(os, 'replace', None)
            try:
                config_directory = os.path.join(directory, 'mods', 'configs', 'wotgp')
                os.makedirs(config_directory)
                settings_path = os.path.join(config_directory, 'settings.json')
                disabled = b'{"enabled": false}\\n'
                with open(settings_path, 'wb') as handle:
                    handle.write(disabled)
                for name in ('BigWorld', 'CommandMapping', 'GUI', 'Keys',
                             'Math', 'game'):
                    sys.modules[name] = types.ModuleType(name)
                runtime.find_game_root = lambda: directory
                runtime.config_directory = lambda root: config_directory
                runtime.find_native_dll = lambda root: os.path.join(
                    directory, 'unused.dll')
                client = runtime.WotgpClient()
                runtime.get_client = lambda: client

                # Python 2.7 on Windows has no os.replace and lazily imports
                # ctypes for MoveFileExW. The real client takes this path in
                # _fail() while trying to persist enabled=false.
                os.name = 'nt'
                if had_replace:
                    del os.replace
                import mod_wsplrt_wotgp
                mod_wsplrt_wotgp.init()
                if not client.failed or client.initialized:
                    raise AssertionError('client did not fail closed')
                if client.store.values['enabled']:
                    raise AssertionError('input was enabled')
                with open(settings_path, 'rb') as handle:
                    if handle.read() != disabled:
                        raise AssertionError('disabled settings were overwritten')
                leftovers = [name for name in os.listdir(config_directory)
                             if '.tmp-' in name]
                if leftovers:
                    raise AssertionError('temporary settings were leaked')
                mod_wsplrt_wotgp.fini()
                print('PASS full missing-_ctypes init/fini fail-closed')
            finally:
                os.name = original_name
                if had_replace:
                    os.replace = original_replace
                shutil.rmtree(directory)
        '''
        code, stdout, stderr = run_python(script_for(
            'ctypes', 'No module named _ctypes', body))
        self.assertEqual(0, code, stderr)
        self.assertIn('PASS full missing-_ctypes init/fini fail-closed', stdout)

    def test_entry_contains_runtime_import_failures(self):
        body = '''\
            import mod_wsplrt_wotgp
            mod_wsplrt_wotgp.init()
            mod_wsplrt_wotgp.fini()
            print('PASS entry import failures contained')
        '''
        code, stdout, stderr = run_python(script_for(
            'wsplrt_wotgp.runtime', 'simulated runtime import failure', body))
        self.assertEqual(0, code, stderr)
        self.assertIn('PASS entry import failures contained', stdout)
        self.assertGreaterEqual(stderr.count('simulated runtime import failure'), 2)


if __name__ == '__main__':
    unittest.main()
