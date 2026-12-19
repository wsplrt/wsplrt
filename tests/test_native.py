# -*- coding: utf-8 -*-
import ctypes
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'client'))

from wsplrt_wotgp.constants import DEFAULT_SETTINGS, NATIVE_ABI
from wsplrt_wotgp.native import (
    NativeBridge, NativeError, WotgpConfig, WotgpFrame, WotgpRawState,
)


class NativeTests(unittest.TestCase):
    def test_abi_sizes_and_config_conversion(self):
        self.assertEqual(24, ctypes.sizeof(WotgpConfig))
        self.assertEqual(40, ctypes.sizeof(WotgpRawState))
        self.assertEqual(44, ctypes.sizeof(WotgpFrame))
        bridge = NativeBridge('unused')
        settings = dict(DEFAULT_SETTINGS)
        settings['invert_right_y'] = True
        config = bridge._config(settings)
        self.assertAlmostEqual(0.18, config.left_deadzone, places=5)
        self.assertEqual(0, config.invert_left_y)
        self.assertEqual(1, config.invert_right_y)
        self.assertIsNone(bridge.processor)

    def test_abi_mismatch_is_rejected_before_processor_creation(self):
        class Function(object):
            def __init__(self, value):
                self.value = value

            def __call__(self):
                return self.value

        class WrongAbiDll(object):
            wotgp_abi_version = Function(NATIVE_ABI + 1)

            def __getattr__(self, name):
                raise AssertionError('DLL used before ABI validation: ' + name)

        original_cdll = ctypes.CDLL
        original_isfile = os.path.isfile
        ctypes.CDLL = lambda path: WrongAbiDll()
        os.path.isfile = lambda path: True
        try:
            bridge = NativeBridge('wrong-abi.dll')
            with self.assertRaises(NativeError) as caught:
                bridge.load(DEFAULT_SETTINGS)
            self.assertIn('ABI mismatch', str(caught.exception))
            self.assertIsNone(bridge.processor)
        finally:
            ctypes.CDLL = original_cdll
            os.path.isfile = original_isfile

    @unittest.skipIf(sys.platform == 'win32', 'portable stub test')
    def test_portable_xinput_stub_fails_closed(self):
        path = os.path.join(os.path.dirname(__file__), '..', 'build', 'libwotgp.so')
        if not os.path.isfile(path):
            self.skipTest('build/libwotgp.so is not built')
        bridge = NativeBridge(path)
        with self.assertRaises(NativeError):
            bridge.load(DEFAULT_SETTINGS)
        self.assertIsNone(bridge.processor)


if __name__ == '__main__':
    unittest.main()
