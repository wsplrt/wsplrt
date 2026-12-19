#!/usr/bin/env python3
"""Smoke test for the shared-library C ABI; requires only Python 3 stdlib."""

import ctypes as C
import pathlib
import sys


class Config(C.Structure):
    _fields_ = [
        ("left_deadzone", C.c_float),
        ("right_deadzone", C.c_float),
        ("trigger_deadzone", C.c_float),
        ("response_curve", C.c_float),
        ("invert_left_y", C.c_int32),
        ("invert_right_y", C.c_int32),
    ]


class Raw(C.Structure):
    _fields_ = [
        ("connected", C.c_int32),
        ("packet_number", C.c_uint32),
        ("buttons", C.c_uint32),
        ("left_x", C.c_int32),
        ("left_y", C.c_int32),
        ("right_x", C.c_int32),
        ("right_y", C.c_int32),
        ("left_trigger", C.c_uint32),
        ("right_trigger", C.c_uint32),
        ("controller_index", C.c_int32),
    ]


class Frame(C.Structure):
    _fields_ = [
        ("connected", C.c_int32),
        ("packet_number", C.c_uint32),
        ("buttons", C.c_uint32),
        ("pressed_buttons", C.c_uint32),
        ("released_buttons", C.c_uint32),
        ("left_x", C.c_float),
        ("left_y", C.c_float),
        ("right_x", C.c_float),
        ("right_y", C.c_float),
        ("left_trigger", C.c_float),
        ("right_trigger", C.c_float),
    ]


def main() -> int:
    default_library = pathlib.Path("build/libwotgp.so")
    library_path = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else default_library)
    lib = C.CDLL(str(library_path.resolve()))

    lib.wotgp_abi_version.argtypes = []
    lib.wotgp_abi_version.restype = C.c_uint32
    lib.wotgp_default_config.argtypes = []
    lib.wotgp_default_config.restype = Config
    lib.wotgp_processor_create.argtypes = [C.POINTER(Config)]
    lib.wotgp_processor_create.restype = C.c_void_p
    lib.wotgp_processor_process.argtypes = [
        C.c_void_p,
        C.POINTER(Raw),
        C.POINTER(Frame),
    ]
    lib.wotgp_processor_process.restype = C.c_int
    lib.wotgp_processor_destroy.argtypes = [C.c_void_p]
    lib.wotgp_processor_destroy.restype = None
    lib.wotgp_processor_set_config.argtypes = [C.c_void_p, C.POINTER(Config)]
    lib.wotgp_processor_set_config.restype = C.c_int
    lib.wotgp_xinput_poll.argtypes = [C.POINTER(Raw)]
    lib.wotgp_xinput_poll.restype = C.c_int
    lib.wotgp_xinput_library_name.argtypes = []
    lib.wotgp_xinput_library_name.restype = C.c_char_p
    lib.wotgp_client_has_focus.argtypes = []
    lib.wotgp_client_has_focus.restype = C.c_int

    # Every field is 32-bit, so these sizes also guard against accidental padding.
    assert (C.sizeof(Config), C.sizeof(Raw), C.sizeof(Frame)) == (24, 40, 44)
    assert lib.wotgp_abi_version() == 1
    assert abs(lib.wotgp_default_config().left_deadzone - 0.18) < 1e-6

    processor = lib.wotgp_processor_create(None)
    assert processor
    try:
        button_a = 0x1000
        raw = Raw(1, 42, button_a, 32767, 0, -32768, 0, 0, 255, 0)
        frame = Frame()
        assert lib.wotgp_processor_process(processor, C.byref(raw), C.byref(frame)) == 1
        assert frame.connected == 1 and frame.packet_number == 42
        assert frame.pressed_buttons == button_a
        assert abs(frame.left_x - 1.0) < 1e-6
        assert abs(frame.right_x + 1.0) < 1e-6
        assert abs(frame.right_trigger - 1.0) < 1e-6

        # Holding a button must not generate another pressed event.
        assert lib.wotgp_processor_process(processor, C.byref(raw), C.byref(frame)) == 1
        assert frame.pressed_buttons == 0

        # Disconnect releases the held button and neutralizes analog axes.
        empty = Raw()
        assert lib.wotgp_processor_process(processor, C.byref(empty), C.byref(frame)) == 1
        assert frame.released_buttons == button_a
        assert frame.left_x == 0.0 and frame.right_x == 0.0

        updated = lib.wotgp_default_config()
        updated.left_deadzone = 0.5
        assert lib.wotgp_processor_set_config(processor, C.byref(updated)) == 1
        assert lib.wotgp_processor_set_config(processor, None) == 0
        raw = Raw(1, 43, 0, 16000, 0, 0, 0, 0, 0, 0)
        assert lib.wotgp_processor_process(processor, C.byref(raw), C.byref(frame)) == 1
        assert frame.left_x == 0.0
    finally:
        lib.wotgp_processor_destroy(processor)

    # The portable build has a fail-closed stub; Windows uses the real backend.
    raw = Raw(1, 99, 0xFFFF, 1, 2, 3, 4, 5, 6, 2)
    if sys.platform != "win32":
        assert lib.wotgp_xinput_poll(C.byref(raw)) == 0
        assert raw.connected == 0 and raw.packet_number == 0 and raw.buttons == 0
        assert raw.controller_index == -1
        assert lib.wotgp_xinput_library_name() == b"unavailable"
    assert lib.wotgp_xinput_poll(None) == 0
    if sys.platform != "win32":
        assert lib.wotgp_client_has_focus() == 1

    print("[PASS] C API smoke test: ABI, config, press, hold, disconnect, XInput stub, focus")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
