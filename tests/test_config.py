# -*- coding: utf-8 -*-
import ctypes
import io
import json
import os
import shutil
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'client'))

import wsplrt_wotgp.config as config_module
from wsplrt_wotgp.config import (
    ConfigStore, _atomic_replace, validated_settings,
)


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.mkdtemp(prefix='wotgp-config-')
        self.path = os.path.join(self.directory, 'settings.json')

    def tearDown(self):
        shutil.rmtree(self.directory)

    def test_defaults_are_safe_and_complete(self):
        store = ConfigStore(self.path)
        values = store.load()
        self.assertFalse(values['enabled'])
        self.assertEqual(20, values['poll_interval_ms'])
        self.assertFalse(os.path.exists(self.path))

    def test_validation_clamps_and_ignores_unknown_values(self):
        values = validated_settings({
            'enabled': 'yes', 'left_deadzone': 99, 'right_deadzone': -2,
            'response_curve': float('nan'), 'poll_interval_ms': 500,
            'move_press': 0.3, 'move_release': 0.8, 'unknown': 'discard',
        })
        self.assertFalse(values['enabled'])
        self.assertEqual(0.60, values['left_deadzone'])
        self.assertEqual(0.05, values['right_deadzone'])
        self.assertEqual(1.0, values['response_curve'])
        self.assertEqual(100, values['poll_interval_ms'])
        self.assertEqual(0.3, values['move_release'])
        self.assertNotIn('unknown', values)

    def test_save_load_and_backup(self):
        store = ConfigStore(self.path)
        store.values['left_deadzone'] = 0.25
        store.save()
        store.values['left_deadzone'] = 0.30
        store.save()
        loaded = ConfigStore(self.path).load()
        self.assertEqual(0.30, loaded['left_deadzone'])
        with io.open(self.path + '.bak', 'r', encoding='utf-8') as handle:
            self.assertEqual(0.25, json.load(handle)['left_deadzone'])

    def test_windows_atomic_replace_error_and_unicode_paths(self):
        class Move(object):
            def __init__(self):
                self.calls = []

            def __call__(self, source, destination, flags):
                self.calls.append((source, destination, flags))
                return 0

        move = Move()
        fake_ctypes = types.ModuleType('ctypes')
        fake_ctypes.windll = types.ModuleType('windll')
        fake_ctypes.windll.kernel32 = types.ModuleType('kernel32')
        fake_ctypes.windll.kernel32.MoveFileExW = move
        fake_ctypes.c_wchar_p = ctypes.c_wchar_p
        fake_ctypes.c_ulong = ctypes.c_ulong
        fake_ctypes.c_int = ctypes.c_int
        fake_ctypes.GetLastError = lambda: 123
        original_name = config_module.os.name
        original_replace = getattr(config_module.os, 'replace', None)
        had_replace = hasattr(config_module.os, 'replace')
        original_encoding = config_module.sys.getfilesystemencoding
        original_ctypes = sys.modules.get('ctypes')
        try:
            config_module.os.name = 'nt'
            if had_replace:
                del config_module.os.replace
            config_module.sys.getfilesystemencoding = lambda: 'utf-8'
            sys.modules['ctypes'] = fake_ctypes
            with self.assertRaises(OSError) as caught:
                _atomic_replace(b'source-\xd1\x82', b'destination-\xd1\x82')
            self.assertIn('123', str(caught.exception))
            self.assertEqual(u'source-\u0442', move.calls[0][0])
            self.assertEqual(u'destination-\u0442', move.calls[0][1])
            self.assertEqual(0x9, move.calls[0][2])
        finally:
            config_module.os.name = original_name
            if had_replace:
                config_module.os.replace = original_replace
            config_module.sys.getfilesystemencoding = original_encoding
            if original_ctypes is None:
                sys.modules.pop('ctypes', None)
            else:
                sys.modules['ctypes'] = original_ctypes

    def test_corrupt_file_is_not_overwritten_on_load(self):
        with open(self.path, 'wb') as handle:
            handle.write(b'{broken')
        store = ConfigStore(self.path)
        values = store.load()
        self.assertFalse(values['enabled'])
        self.assertTrue(store.last_error)
        with open(self.path, 'rb') as handle:
            self.assertEqual(b'{broken', handle.read())
        with self.assertRaises(RuntimeError):
            store.save()
        with open(self.path, 'rb') as handle:
            self.assertEqual(b'{broken', handle.read())
        store.set('left_deadzone', 0.25)  # explicit panel edit may replace it
        with io.open(self.path, 'r', encoding='utf-8') as handle:
            self.assertEqual(0.25, json.load(handle)['left_deadzone'])
        self.assertFalse(store.load_failed)


if __name__ == '__main__':
    unittest.main()
