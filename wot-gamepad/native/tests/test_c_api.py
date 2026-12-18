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

    # Every field is 32-bit, so these sizes also guard against accidental padding.
    assert (C.sizeof(Config), C.sizeof(Raw), C.sizeof(Frame)) == (24, 36, 44)
    assert abs(lib.wotgp_default_config().left_deadzone - 0.18) < 1e-6

    processor = lib.wotgp_processor_create(None)
    assert processor
    try:
        button_a = 0x1000
        raw = Raw(1, 42, button_a, 32767, 0, -32768, 0, 0, 255)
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
    finally:
        lib.wotgp_processor_destroy(processor)

    print("[PASS] C API smoke test: ABI, press, hold, disconnect")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
