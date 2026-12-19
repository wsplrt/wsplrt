# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'client'))

from wsplrt_wotgp.constants import (
    BUTTON_A, BUTTON_B, BUTTON_DPAD_DOWN, BUTTON_DPAD_LEFT,
    BUTTON_DPAD_RIGHT, BUTTON_DPAD_UP, DEFAULT_SETTINGS,
)
from wsplrt_wotgp.mapping import ControllerMapper, is_neutral


def frame(**kwargs):
    result = {
        'connected': True, 'buttons': 0, 'pressed_buttons': 0,
        'released_buttons': 0, 'left_x': 0.0, 'left_y': 0.0,
        'right_x': 0.0, 'right_y': 0.0,
        'left_trigger': 0.0, 'right_trigger': 0.0,
    }
    result.update(kwargs)
    return result


class MappingTests(unittest.TestCase):
    def setUp(self):
        self.settings = dict(DEFAULT_SETTINGS)
        self.mapper = ControllerMapper(self.settings)

    def test_movement_press_and_release_hysteresis(self):
        self.assertNotIn('forward', self.mapper.battle(frame(left_y=0.49), 0.02)['actions'])
        self.assertIn('forward', self.mapper.battle(frame(left_y=0.50), 0.02)['actions'])
        self.assertIn('forward', self.mapper.battle(frame(left_y=0.33), 0.02)['actions'])
        self.assertNotIn('forward', self.mapper.battle(frame(left_y=0.31), 0.02)['actions'])

    def test_dpad_and_opposite_directions(self):
        mapped = self.mapper.battle(frame(buttons=BUTTON_DPAD_UP, left_x=-0.8), 0.02)
        self.assertIn('forward', mapped['actions'])
        self.assertIn('left', mapped['actions'])
        mapped = self.mapper.battle(frame(left_y=-0.9, left_x=0.9), 0.02)
        self.assertNotIn('forward', mapped['actions'])
        self.assertNotIn('left', mapped['actions'])
        self.assertIn('backward', mapped['actions'])
        self.assertIn('right', mapped['actions'])

    def test_opposite_dpad_directions_are_cancelled(self):
        buttons = (BUTTON_DPAD_UP | BUTTON_DPAD_DOWN |
                   BUTTON_DPAD_LEFT | BUTTON_DPAD_RIGHT)
        mapped = self.mapper.battle(frame(buttons=buttons), 0.02)
        self.assertTrue({'forward', 'backward', 'left', 'right'}.isdisjoint(
            mapped['actions']))

    def test_trigger_is_manual_held_action_with_hysteresis(self):
        self.assertNotIn('fire', self.mapper.battle(frame(right_trigger=0.59), 0.02)['actions'])
        self.assertIn('fire', self.mapper.battle(frame(right_trigger=0.60), 0.02)['actions'])
        self.assertIn('fire', self.mapper.battle(frame(right_trigger=0.36), 0.02)['actions'])
        self.assertNotIn('fire', self.mapper.battle(frame(right_trigger=0.34), 0.02)['actions'])

    def test_camera_preserves_fractional_motion_and_clamps_dt(self):
        first = self.mapper.battle(frame(right_x=1.0), 0.0005)['mouse']
        self.assertEqual(0, first[0])
        second = self.mapper.battle(frame(right_x=1.0), 0.0005)['mouse']
        self.assertEqual(1, second[0])
        large = self.mapper.battle(frame(right_x=1.0), 10.0)['mouse']
        self.assertEqual(110, large[0])

    def test_camera_y_coordinate_conversion_after_native_inversion(self):
        normal = self.mapper.battle(frame(right_y=1.0), 0.02)['mouse'][1]
        self.mapper.reset()
        # Native invert_right_y has already negated this normalized frame.
        inverted = self.mapper.battle(frame(right_y=-1.0), 0.02)['mouse'][1]
        self.assertEqual(-normal, inverted)

    def test_hangar_navigation_repeats_only_while_held(self):
        held = frame(left_y=0.8)
        self.assertEqual(['nav_up'], self.mapper.hangar(held, 0.02))
        self.assertEqual([], self.mapper.hangar(held, 0.10))
        self.assertEqual([], self.mapper.hangar(held, 0.10))
        self.assertEqual([], self.mapper.hangar(held, 0.10))
        self.assertEqual(['nav_up'], self.mapper.hangar(held, 0.10))
        self.assertEqual([], self.mapper.hangar(held, 0.05))
        self.assertEqual(['nav_up'], self.mapper.hangar(held, 0.10))
        self.assertEqual([], self.mapper.hangar(frame(), 0.02))
        self.assertEqual(['nav_up'], self.mapper.hangar(held, 0.02))

    def test_hangar_accept_back_use_pressed_edges(self):
        self.assertEqual(['accept', 'back'], self.mapper.hangar(
            frame(pressed_buttons=BUTTON_A | BUTTON_B), 0.02))
        self.assertEqual([], self.mapper.hangar(
            frame(buttons=BUTTON_A | BUTTON_B), 0.02))

    def test_neutral_gate_requires_all_controls_released(self):
        self.assertTrue(is_neutral(frame()))
        self.assertFalse(is_neutral(frame(buttons=BUTTON_A)))
        self.assertFalse(is_neutral(frame(left_x=0.2)))
        self.assertFalse(is_neutral(frame(right_trigger=0.2)))


if __name__ == '__main__':
    unittest.main()
