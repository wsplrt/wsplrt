# -*- coding: utf-8 -*-
"""Pure controller mapping. No BigWorld imports: offline-testable logic."""

from wsplrt_wotgp.constants import (
    BUTTON_A, BUTTON_B, BUTTON_DPAD_DOWN, BUTTON_DPAD_LEFT,
    BUTTON_DPAD_RIGHT, BUTTON_DPAD_UP, BUTTON_LEFT_SHOULDER,
    BUTTON_RIGHT_SHOULDER,
)


def _clamp_dt(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return 0.0
    if value != value or value < 0.0:
        return 0.0
    return min(0.10, value)


def is_neutral(frame):
    return (not frame.get('buttons', 0) and
            abs(frame.get('left_x', 0.0)) < 0.08 and
            abs(frame.get('left_y', 0.0)) < 0.08 and
            abs(frame.get('right_x', 0.0)) < 0.08 and
            abs(frame.get('right_y', 0.0)) < 0.08 and
            frame.get('left_trigger', 0.0) < 0.08 and
            frame.get('right_trigger', 0.0) < 0.08)


class ControllerMapper(object):
    def __init__(self, settings):
        self.settings = settings
        self._direction_state = {}
        self._trigger_state = {}
        self._camera_x = 0.0
        self._camera_y = 0.0
        self._nav_direction = None
        self._nav_hold = 0.0
        self._nav_repeated = False

    def configure(self, settings):
        self.settings = settings
        self.reset()

    def reset(self):
        self._direction_state.clear()
        self._trigger_state.clear()
        self._camera_x = self._camera_y = 0.0
        self._nav_direction = None
        self._nav_hold = 0.0
        self._nav_repeated = False

    def _held(self, group, name, value, press, release):
        previous = self._direction_state.get(name, False) if group == 'direction' \
            else self._trigger_state.get(name, False)
        current = value >= (release if previous else press)
        target = self._direction_state if group == 'direction' else self._trigger_state
        target[name] = current
        return current

    def battle(self, frame, dt):
        """Return manual actions; movement is digital, never auto-fire/aim."""
        dt = _clamp_dt(dt)
        settings = self.settings
        press = float(settings['move_press'])
        release = min(float(settings['move_release']), press)
        lx = float(frame.get('left_x', 0.0))
        ly = float(frame.get('left_y', 0.0))
        buttons = frame.get('buttons', 0)
        values = {
            'forward': max(ly, 1.0 if buttons & BUTTON_DPAD_UP else 0.0),
            'backward': max(-ly, 1.0 if buttons & BUTTON_DPAD_DOWN else 0.0),
            'left': max(-lx, 1.0 if buttons & BUTTON_DPAD_LEFT else 0.0),
            'right': max(lx, 1.0 if buttons & BUTTON_DPAD_RIGHT else 0.0),
        }
        # D-pad plus stick can request opposite digital directions at once.
        # Cancel both rather than holding W+S or A+D in the game.
        if values['forward'] > 0.0 and values['backward'] > 0.0:
            values['forward'] = values['backward'] = 0.0
        if values['left'] > 0.0 and values['right'] > 0.0:
            values['left'] = values['right'] = 0.0
        actions = set()
        for name, value in values.items():
            if self._held('direction', name, value, press, release):
                actions.add(name)
        if (frame.get('right_trigger', 0.0) >=
                (0.35 if self._trigger_state.get('fire') else 0.60)):
            self._trigger_state['fire'] = True
            actions.add('fire')
        else:
            self._trigger_state['fire'] = False
        if (frame.get('left_trigger', 0.0) >=
                (0.35 if self._trigger_state.get('alternate') else 0.60)):
            self._trigger_state['alternate'] = True
            actions.add('alternate')
        else:
            self._trigger_state['alternate'] = False
        if buttons & 0x1000:
            actions.add('handbrake')
        if buttons & BUTTON_LEFT_SHOULDER:
            actions.add('zoom_out')
        if buttons & BUTTON_RIGHT_SHOULDER:
            actions.add('zoom_in')

        sensitivity = float(settings.get('camera_sensitivity', 1.0))
        self._camera_x += float(frame.get('right_x', 0.0)) * 1100.0 * sensitivity * dt
        # invert_right_y is applied once by the native processor. This layer
        # only converts normalized stick-up (positive Y) to mouse-up (negative).
        self._camera_y += (-float(frame.get('right_y', 0.0)) * 750.0 *
                           sensitivity * dt)
        dx = int(self._camera_x)
        dy = int(self._camera_y)
        self._camera_x -= dx
        self._camera_y -= dy
        return {'actions': actions, 'mouse': (dx, dy, 0)}

    def _navigation_direction(self, frame):
        buttons = frame.get('buttons', 0)
        dpad = ((BUTTON_DPAD_UP, 'nav_up'),
                (BUTTON_DPAD_DOWN, 'nav_down'),
                (BUTTON_DPAD_LEFT, 'nav_left'),
                (BUTTON_DPAD_RIGHT, 'nav_right'))
        for mask, name in dpad:
            if buttons & mask:
                return name
        x = float(frame.get('left_x', 0.0))
        y = float(frame.get('left_y', 0.0))
        if max(abs(x), abs(y)) < 0.42:
            return None
        if abs(x) > abs(y):
            return 'nav_right' if x > 0.0 else 'nav_left'
        return 'nav_up' if y > 0.0 else 'nav_down'

    def hangar(self, frame, dt):
        """Return discrete UI pulses; no button is autonomously activated."""
        dt = _clamp_dt(dt)
        pulses = []
        pressed = frame.get('pressed_buttons', 0)
        if pressed & BUTTON_A:
            pulses.append('accept')
        if pressed & BUTTON_B:
            pulses.append('back')

        direction = self._navigation_direction(frame)
        if direction != self._nav_direction:
            self._nav_direction = direction
            self._nav_hold = 0.0
            self._nav_repeated = False
            if direction is not None:
                pulses.append(direction)
        elif direction is not None:
            self._nav_hold += dt
            delay = float(self.settings.get('navigation_repeat_delay', 0.38))
            interval = float(self.settings.get('navigation_repeat_interval', 0.14))
            if not self._nav_repeated and self._nav_hold >= delay:
                pulses.append(direction)
                self._nav_repeated = True
                self._nav_hold = 0.0
            elif self._nav_repeated:
                count = 0
                while self._nav_hold >= interval and count < 3:
                    pulses.append(direction)
                    self._nav_hold -= interval
                    count += 1
        return pulses
