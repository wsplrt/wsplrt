# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'client'))

from wsplrt_wotgp.constants import (
    BUTTON_A, BUTTON_BACK, BUTTON_START, CONTEXT_BATTLE, CONTEXT_HANGAR,
    CONTEXT_NONE, DEFAULT_SETTINGS,
)
from wsplrt_wotgp.runtime import WotgpClient


def frame(**kwargs):
    result = {
        'connected': True, 'focused': True,
        'buttons': 0, 'pressed_buttons': 0,
        'released_buttons': 0, 'left_x': 0.0, 'left_y': 0.0,
        'right_x': 0.0, 'right_y': 0.0,
        'left_trigger': 0.0, 'right_trigger': 0.0,
        'controller_index': 0,
    }
    result.update(kwargs)
    return result


class Logger(object):
    def info(self, *args, **kwargs):
        pass

    def error(self, *args, **kwargs):
        pass


class Dispatcher(object):
    def __init__(self):
        self.available = True
        self.probe_error = ''
        self.last_error = ''
        self.virtual_keys = ()
        self.releases = 0
        self.applied = []
        self.mouse_calls = []
        self.pulses = []

    def release_all(self):
        self.releases += 1
        self.virtual_keys = ()

    def apply_actions(self, actions, bindings):
        self.applied.append((set(actions), dict(bindings)))
        self.virtual_keys = tuple(sorted(bindings.get(a, 0) for a in actions))

    def mouse(self, *args):
        self.mouse_calls.append(args)

    def pulse(self, key):
        self.pulses.append(key)


class Mapper(object):
    def __init__(self):
        self.resets = 0
        self.battle_calls = 0
        self.hangar_calls = 0
        self.settings = None

    def reset(self):
        self.resets += 1

    def configure(self, settings):
        self.settings = settings
        self.reset()

    def battle(self, frame, dt):
        self.battle_calls += 1
        return {'actions': set(), 'mouse': (0, 0, 0)}

    def hangar(self, frame, dt):
        self.hangar_calls += 1
        return []


class Panel(object):
    def __init__(self):
        self.visible = False
        self.mapper = Mapper()
        self.status = None
        self.last_error = ''
        self.close_on_handle = False

    def open(self):
        self.visible = True

    def close(self):
        self.visible = False

    def set_status(self, status):
        self.status = status

    def handle_frame(self, frame, dt):
        if self.close_on_handle:
            self.close()


class Store(object):
    def __init__(self, enabled=True):
        self.values = dict(DEFAULT_SETTINGS)
        self.values['enabled'] = enabled
        self.last_error = ''
        self.saves = 0

    def save(self):
        self.saves += 1


class Native(object):
    library_name = 'fake-xinput'

    def __init__(self):
        self.error = None
        self.resets = 0

    def reset(self):
        self.resets += 1

    def poll(self):
        if self.error:
            raise self.error
        return frame()

    def configure(self, settings):
        pass


class BigWorld(object):
    def __init__(self):
        self.callbacks = []
        self.cancelled = []

    def callback(self, seconds, function):
        self.callbacks.append((seconds, function))
        return len(self.callbacks)

    def cancelCallback(self, identifier):
        self.cancelled.append(identifier)


class RuntimeTests(unittest.TestCase):
    def client(self, enabled=True):
        client = WotgpClient()
        client.initialized = True
        client.failed = False
        client.logger = Logger()
        client.store = Store(enabled)
        client.dispatcher = Dispatcher()
        client.mapper = Mapper()
        client.panel = Panel()
        client.native = Native()
        client.bigworld = BigWorld()
        client.bindings = type('Bindings', (object,), {'values': {}, 'resolve': lambda self: {}})()
        client._hangar_keys = {'accept': 28}
        client._was_connected = True
        client._controller_index = 0
        client._awaiting_neutral = False
        client._last_time = 1.0
        client._detect_context = lambda: CONTEXT_HANGAR
        client._battle_ready = lambda: True
        return client

    def test_disabled_master_never_maps_game_input(self):
        client = self.client(enabled=False)
        client._process(frame(left_y=1.0), 0.02, 2.0)
        self.assertEqual(0, client.mapper.battle_calls)
        self.assertEqual(0, client.mapper.hangar_calls)
        self.assertEqual([], client.dispatcher.pulses)

    def test_disconnect_releases_and_requires_neutral(self):
        client = self.client()
        client.dispatcher.virtual_keys = (17,)
        client._process(frame(connected=False), 0.02, 2.0)
        self.assertEqual(1, client.dispatcher.releases)
        self.assertTrue(client._awaiting_neutral)
        self.assertEqual(CONTEXT_NONE, client._context)

    def test_reconnect_held_button_is_ignored_until_neutral(self):
        client = self.client()
        client._was_connected = False
        client._awaiting_neutral = True
        client._process(frame(buttons=BUTTON_A, pressed_buttons=BUTTON_A), 0.02, 2.0)
        self.assertEqual(0, client.mapper.hangar_calls)
        self.assertEqual([], client.dispatcher.pulses)
        client._process(frame(), 0.02, 2.02)
        self.assertFalse(client._awaiting_neutral)
        client.mapper.hangar = lambda f, dt: ['accept']
        client._process(frame(buttons=BUTTON_A, pressed_buttons=BUTTON_A), 0.02, 2.04)
        self.assertEqual([28], client.dispatcher.pulses)

    def test_focus_loss_releases_and_focus_return_requires_neutral(self):
        client = self.client()
        client.dispatcher.virtual_keys = (17,)
        client.panel.visible = True
        client._process(frame(focused=False, buttons=BUTTON_A), 0.02, 2.0)
        self.assertEqual(1, client.dispatcher.releases)
        self.assertEqual(1, client.native.resets)
        self.assertTrue(client._awaiting_neutral)
        self.assertFalse(client.panel.visible)
        self.assertEqual([], client.dispatcher.pulses)
        client._process(frame(focused=False), 0.02, 2.02)
        self.assertEqual(1, client.dispatcher.releases)
        client._process(frame(focused=True, buttons=BUTTON_A), 0.02, 2.04)
        self.assertTrue(client._awaiting_neutral)
        self.assertEqual([], client.dispatcher.pulses)
        client._process(frame(focused=True), 0.02, 2.06)
        self.assertFalse(client._awaiting_neutral)
        client.mapper.hangar = lambda f, dt: ['accept']
        client._process(frame(focused=True, buttons=BUTTON_A,
                              pressed_buttons=BUTTON_A), 0.02, 2.08)
        self.assertEqual([28], client.dispatcher.pulses)

    def test_xinput_slot_change_releases_and_requires_neutral(self):
        client = self.client()
        client.dispatcher.virtual_keys = (17,)
        client._process(frame(controller_index=1, buttons=BUTTON_A,
                              pressed_buttons=BUTTON_A), 0.02, 2.0)
        self.assertEqual(1, client.dispatcher.releases)
        self.assertEqual(1, client.native.resets)
        self.assertTrue(client._awaiting_neutral)
        self.assertEqual([], client.dispatcher.pulses)
        client._process(frame(controller_index=1), 0.02, 2.02)
        self.assertFalse(client._awaiting_neutral)
        client.mapper.hangar = lambda f, dt: ['accept']
        client._process(frame(controller_index=1, buttons=BUTTON_A,
                              pressed_buttons=BUTTON_A), 0.02, 2.04)
        self.assertEqual([28], client.dispatcher.pulses)

    def test_back_start_opens_panel_and_releases(self):
        client = self.client()
        client.dispatcher.virtual_keys = (17,)
        client._process(frame(buttons=BUTTON_BACK | BUTTON_START), 0.02, 2.0)
        self.assertTrue(client.panel.visible)
        self.assertEqual(1, client.dispatcher.releases)
        self.assertTrue(client._awaiting_neutral)

    def test_panel_close_requires_neutral_before_game_input(self):
        client = self.client()
        client.panel.visible = True
        client.panel.close_on_handle = True
        client._process(frame(), 0.02, 2.0)
        self.assertFalse(client.panel.visible)
        self.assertTrue(client._awaiting_neutral)
        self.assertEqual(0, client.mapper.hangar_calls)

    def test_battle_gui_or_observer_blocks_mapping(self):
        client = self.client()
        client._detect_context = lambda: CONTEXT_BATTLE
        client._battle_ready = lambda: False
        client._process(frame(right_trigger=1.0), 0.02, 2.0)
        self.assertEqual(0, client.mapper.battle_calls)
        self.assertEqual([], client.dispatcher.applied)

    def test_battle_ready_checks_all_gui_flags_and_replay(self):
        client = self.client()

        class Player(object):
            inputHandler = object()
            flags = 0
            observer = False

            def userSeesWorld(self):
                return True

            def isObserver(self):
                return self.observer

            def getForcedGuiControlModeFlags(self):
                return self.flags

        player = Player()
        client.bigworld.player = lambda: player
        client.game = type('Game', (object,), {
            'g_replayCtrl': type('Replay', (object,), {'isPlaying': False})(),
        })()
        ready = lambda: WotgpClient._battle_ready(client)
        self.assertTrue(ready())
        for flags in (1, 2, 4, 8, 15):
            player.flags = flags
            self.assertFalse(ready())
        player.flags = 0
        client.game.g_replayCtrl.isPlaying = True
        self.assertFalse(ready())
        client.game.g_replayCtrl.isPlaying = False
        player.observer = True
        self.assertFalse(ready())

    def test_latched_mapping_error_fails_closed_on_next_tick(self):
        client = self.client()
        client.dispatcher.last_error = 'mapping broken'
        client._tick()
        self.assertTrue(client.failed)
        self.assertFalse(client.store.values['enabled'])
        self.assertEqual(1, client.dispatcher.releases)

    def test_poll_exception_fails_closed_and_disables_persisted_input(self):
        client = self.client()
        client.native.error = RuntimeError('poll broken')
        client._tick()
        self.assertTrue(client.failed)
        self.assertFalse(client.store.values['enabled'])
        self.assertEqual(1, client.store.saves)
        self.assertEqual(1, client.dispatcher.releases)
        self.assertEqual([], client.bigworld.callbacks)


if __name__ == '__main__':
    unittest.main()
