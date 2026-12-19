# -*- coding: utf-8 -*-
"""Shared constants and validated settings metadata (Python 2.7 compatible)."""

# Increment whenever the C ABI, structure layout, or semantics change.
NATIVE_ABI = 1

BUTTON_DPAD_UP = 0x0001
BUTTON_DPAD_DOWN = 0x0002
BUTTON_DPAD_LEFT = 0x0004
BUTTON_DPAD_RIGHT = 0x0008
BUTTON_START = 0x0010
BUTTON_BACK = 0x0020
BUTTON_LEFT_THUMB = 0x0040
BUTTON_RIGHT_THUMB = 0x0080
BUTTON_LEFT_SHOULDER = 0x0100
BUTTON_RIGHT_SHOULDER = 0x0200
BUTTON_A = 0x1000
BUTTON_B = 0x2000
BUTTON_X = 0x4000
BUTTON_Y = 0x8000

CONTEXT_BATTLE = 'battle'
CONTEXT_HANGAR = 'hangar'
CONTEXT_NONE = 'none'

DEFAULT_SETTINGS = {
    'version': 1,
    # Safe alpha default: polling and the settings panel work, game input does
    # not until the user explicitly enables it in the native panel.
    'enabled': False,
    'left_deadzone': 0.18,
    'right_deadzone': 0.16,
    'trigger_deadzone': 0.04,
    'response_curve': 1.0,
    'invert_left_y': False,
    'invert_right_y': False,
    'move_press': 0.50,
    'move_release': 0.32,
    'camera_sensitivity': 1.0,
    'poll_interval_ms': 20,
    'navigation_repeat_delay': 0.38,
    'navigation_repeat_interval': 0.14,
}

# kind: bool/number; numeric values are adjusted with left/right in the panel.
SETTING_SPECS = (
    {'key': 'enabled', 'kind': 'bool', 'label': u'Включить управление'},
    {'key': 'left_deadzone', 'kind': 'number', 'label': u'Deadzone левого стика',
     'minimum': 0.05, 'maximum': 0.60, 'step': 0.01, 'digits': 2},
    {'key': 'right_deadzone', 'kind': 'number', 'label': u'Deadzone правого стика',
     'minimum': 0.05, 'maximum': 0.60, 'step': 0.01, 'digits': 2},
    {'key': 'trigger_deadzone', 'kind': 'number', 'label': u'Deadzone курков',
     'minimum': 0.00, 'maximum': 0.50, 'step': 0.01, 'digits': 2},
    {'key': 'response_curve', 'kind': 'number', 'label': u'Кривая отклика',
     'minimum': 0.25, 'maximum': 4.0, 'step': 0.05, 'digits': 2},
    {'key': 'move_press', 'kind': 'number', 'label': u'Порог движения (нажатие)',
     'minimum': 0.20, 'maximum': 0.90, 'step': 0.02, 'digits': 2},
    {'key': 'camera_sensitivity', 'kind': 'number', 'label': u'Чувствительность камеры',
     'minimum': 0.20, 'maximum': 3.0, 'step': 0.10, 'digits': 1},
    {'key': 'invert_left_y', 'kind': 'bool', 'label': u'Инверсия левого стика Y'},
    {'key': 'invert_right_y', 'kind': 'bool', 'label': u'Инверсия камеры Y'},
    {'key': 'poll_interval_ms', 'kind': 'number', 'label': u'Опрос, мс',
     'minimum': 10, 'maximum': 100, 'step': 5, 'digits': 0},
)

SPEC_BY_KEY = dict((spec['key'], spec) for spec in SETTING_SPECS)
