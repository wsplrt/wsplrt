# -*- coding: utf-8 -*-
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'client'))

from wsplrt_wotgp.paths import (
    config_directory, find_game_root, find_native_dll, native_candidates,
)


class PathTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='wotgp-paths-')
        self.old_override = os.environ.get('WOTGP_DLL')
        os.environ.pop('WOTGP_DLL', None)

    def tearDown(self):
        if self.old_override is None:
            os.environ.pop('WOTGP_DLL', None)
        else:
            os.environ['WOTGP_DLL'] = self.old_override
        shutil.rmtree(self.root)

    def make_client(self):
        os.makedirs(os.path.join(self.root, 'win64'))
        for relative in ('version.xml', os.path.join('win64', 'Tanki.exe')):
            with open(os.path.join(self.root, relative), 'wb') as handle:
                handle.write(b'test')

    def test_find_game_root_accepts_only_identified_x64_client(self):
        self.make_client()
        start = os.path.join(self.root, 'win64')
        self.assertEqual(self.root, find_game_root(start))
        self.assertEqual(os.path.join(self.root, 'mods', 'configs', 'wotgp'),
                         config_directory(self.root))

    def test_find_game_root_refuses_writable_fallback(self):
        with self.assertRaises(RuntimeError):
            find_game_root(self.root)
        os.makedirs(os.path.join(self.root, 'win64'))
        with open(os.path.join(self.root, 'win64', 'Tanki.exe'), 'wb') as handle:
            handle.write(b'not enough evidence')
        with self.assertRaises(RuntimeError):
            find_game_root(self.root)

    def test_native_dll_override_and_installer_path(self):
        self.make_client()
        expected = os.path.join(self.root, 'mods', 'wotgp', 'native',
                                'wotgp_x64.dll')
        self.assertEqual(expected, native_candidates(self.root)[0])
        self.assertEqual(expected, find_native_dll(self.root))
        override = os.path.join(self.root, 'custom.dll')
        os.environ['WOTGP_DLL'] = override
        self.assertEqual(override, native_candidates(self.root)[0])
        with open(override, 'wb') as handle:
            handle.write(b'test')
        self.assertEqual(override, find_native_dll(self.root))


if __name__ == '__main__':
    unittest.main()
