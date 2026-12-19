# -*- coding: utf-8 -*-
"""Explicit ctypes boundary for the read-only XInput/processor DLL."""

import os

from wsplrt_wotgp.constants import NATIVE_ABI

try:
    import ctypes
except ImportError as exc:
    # Some embedded BigWorld Python builds ship ctypes/__init__.py without
    # the native _ctypes module. Importing this module must still be safe;
    # load() turns the missing runtime into a catchable NativeError.
    ctypes = None
    _CTYPES_IMPORT_ERROR = exc
else:
    _CTYPES_IMPORT_ERROR = None

_STRUCTURE_BASE = ctypes.Structure if ctypes is not None else object

try:
    TEXT_TYPE = unicode
except NameError:
    TEXT_TYPE = str


# Keep CDLL objects alive until process exit. In particular, do not unload the
# DLL while BigWorld may still be running Python finalizers.
_LOADED_LIBRARIES = []


class NativeError(Exception):
    pass


class WotgpConfig(_STRUCTURE_BASE):
    if ctypes is not None:
        _fields_ = [
            ('left_deadzone', ctypes.c_float),
            ('right_deadzone', ctypes.c_float),
            ('trigger_deadzone', ctypes.c_float),
            ('response_curve', ctypes.c_float),
            ('invert_left_y', ctypes.c_int32),
            ('invert_right_y', ctypes.c_int32),
        ]


class WotgpRawState(_STRUCTURE_BASE):
    if ctypes is not None:
        _fields_ = [
            ('connected', ctypes.c_int32),
            ('packet_number', ctypes.c_uint32),
            ('buttons', ctypes.c_uint32),
            ('left_x', ctypes.c_int32),
            ('left_y', ctypes.c_int32),
            ('right_x', ctypes.c_int32),
            ('right_y', ctypes.c_int32),
            ('left_trigger', ctypes.c_uint32),
            ('right_trigger', ctypes.c_uint32),
            ('controller_index', ctypes.c_int32),
        ]


class WotgpFrame(_STRUCTURE_BASE):
    if ctypes is not None:
        _fields_ = [
            ('connected', ctypes.c_int32),
            ('packet_number', ctypes.c_uint32),
            ('buttons', ctypes.c_uint32),
            ('pressed_buttons', ctypes.c_uint32),
            ('released_buttons', ctypes.c_uint32),
            ('left_x', ctypes.c_float),
            ('left_y', ctypes.c_float),
            ('right_x', ctypes.c_float),
            ('right_y', ctypes.c_float),
            ('left_trigger', ctypes.c_float),
            ('right_trigger', ctypes.c_float),
        ]


class NativeBridge(object):
    def __init__(self, library_path):
        self.library_path = os.path.abspath(library_path)
        self.dll = None
        self.processor = None
        self.library_name = 'unknown'

    def _prototype(self, name, result, arguments):
        function = getattr(self.dll, name)
        function.restype = result
        function.argtypes = arguments
        return function

    def load(self, settings):
        if ctypes is None:
            raise NativeError('Python ctypes/_ctypes is unavailable: %s' %
                              _CTYPES_IMPORT_ERROR)
        if not os.path.isfile(self.library_path):
            raise NativeError('DLL not found: %s' % self.library_path)
        try:
            self.dll = ctypes.CDLL(self.library_path)
            _LOADED_LIBRARIES.append(self.dll)
            self._prototype('wotgp_abi_version', ctypes.c_uint32, [])
            actual_abi = self.dll.wotgp_abi_version()
            if actual_abi != NATIVE_ABI:
                raise NativeError('native ABI mismatch: DLL %s, client %s' %
                                  (actual_abi, NATIVE_ABI))
            self._prototype('wotgp_processor_create', ctypes.c_void_p,
                            [ctypes.POINTER(WotgpConfig)])
            self._prototype('wotgp_processor_destroy', None, [ctypes.c_void_p])
            self._prototype('wotgp_processor_reset', None, [ctypes.c_void_p])
            self._prototype('wotgp_processor_set_config', ctypes.c_int,
                            [ctypes.c_void_p, ctypes.POINTER(WotgpConfig)])
            self._prototype('wotgp_processor_process', ctypes.c_int,
                            [ctypes.c_void_p, ctypes.POINTER(WotgpRawState),
                             ctypes.POINTER(WotgpFrame)])
            self._prototype('wotgp_xinput_poll', ctypes.c_int,
                            [ctypes.POINTER(WotgpRawState)])
            self._prototype('wotgp_xinput_library_name', ctypes.c_char_p, [])
            self._prototype('wotgp_client_has_focus', ctypes.c_int, [])
            library_name = self.dll.wotgp_xinput_library_name() or b'unknown'
            if not isinstance(library_name, TEXT_TYPE):
                library_name = library_name.decode('ascii', 'replace')
            self.library_name = library_name
            self.processor = self.dll.wotgp_processor_create(None)
            if not self.processor:
                raise NativeError('wotgp_processor_create returned NULL')
            self.configure(settings)
            raw = WotgpRawState()
            if self.dll.wotgp_xinput_poll(ctypes.byref(raw)) != 1:
                raise NativeError('XInput runtime is unavailable')
            return self
        except Exception:
            self.close()
            raise

    def _config(self, settings):
        return WotgpConfig(
            float(settings['left_deadzone']),
            float(settings['right_deadzone']),
            float(settings['trigger_deadzone']),
            float(settings['response_curve']),
            1 if settings.get('invert_left_y') else 0,
            1 if settings.get('invert_right_y') else 0)

    def configure(self, settings):
        if not self.processor:
            raise NativeError('processor is not initialized')
        config = self._config(settings)
        if self.dll.wotgp_processor_set_config(
                self.processor, ctypes.byref(config)) != 1:
            raise NativeError('wotgp_processor_set_config failed')

    def reset(self):
        if self.processor:
            self.dll.wotgp_processor_reset(self.processor)

    def poll(self):
        if not self.processor:
            raise NativeError('processor is not initialized')
        raw = WotgpRawState()
        if self.dll.wotgp_xinput_poll(ctypes.byref(raw)) != 1:
            raise NativeError('XInput poll failed')
        frame = WotgpFrame()
        if self.dll.wotgp_processor_process(
                self.processor, ctypes.byref(raw), ctypes.byref(frame)) != 1:
            raise NativeError('wotgp_processor_process failed')
        focused = self.dll.wotgp_client_has_focus()
        if focused not in (0, 1):
            raise NativeError('wotgp_client_has_focus failed')
        return {
            'connected': bool(frame.connected),
            'focused': bool(focused),
            'packet_number': int(frame.packet_number),
            'buttons': int(frame.buttons),
            'pressed_buttons': int(frame.pressed_buttons),
            'released_buttons': int(frame.released_buttons),
            'left_x': float(frame.left_x),
            'left_y': float(frame.left_y),
            'right_x': float(frame.right_x),
            'right_y': float(frame.right_y),
            'left_trigger': float(frame.left_trigger),
            'right_trigger': float(frame.right_trigger),
            'controller_index': int(raw.controller_index),
        }

    def close(self):
        processor, self.processor = self.processor, None
        if processor and self.dll is not None:
            try:
                self.dll.wotgp_processor_destroy(processor)
            except Exception:
                pass
