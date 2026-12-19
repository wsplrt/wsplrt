# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'client'))

from wsplrt_wotgp.input import InputDispatcher, InputError, KeyBindings


class Keys(object):
    KEY_NONE = 0
    KEY_ESCAPE = 1
    KEY_W = 17
    KEY_R = 19
    KEY_RETURN = 28
    KEY_A = 30
    KEY_S = 31
    KEY_D = 32
    KEY_F = 33
    KEY_LSHIFT = 42
    KEY_SPACE = 57
    KEY_PGUP = 201
    KEY_UPARROW = 200
    KEY_LEFTARROW = 203
    KEY_RIGHTARROW = 205
    KEY_DOWNARROW = 208
    KEY_PGDN = 209
    KEY_LEFTMOUSE = 256
    KEY_RIGHTMOUSE = 257


class Event(object):
    def __init__(self, key, state, mods, character, cursor):
        self.key = key
        self.state = state
        self.mods = mods
        self.character = character
        self.cursorPosition = cursor
        self.modifiers = mods
        self.repeatCount = state

    def isKeyDown(self):
        return self.state >= 0

    def isKeyUp(self):
        return self.state < 0

    def isRepeatedEvent(self):
        return self.state > 0

    def isMouseButton(self):
        return self.key >= Keys.KEY_LEFTMOUSE

    def isShiftDown(self):
        return False

    def isCtrlDown(self):
        return False

    def isAltDown(self):
        return False

    def isModifierDown(self):
        return False


class MouseEvent(object):
    def __init__(self, dx, dy, dz, cursor):
        self.dx, self.dy, self.dz = dx, dy, dz
        self.cursorPosition = cursor


class BigWorld(object):
    def __init__(self):
        self.physical = set()
        self.fail_construct = False
        self.fail_method = False

    def KeyEvent(self, *args):
        if self.fail_construct:
            raise TypeError('unknown constructor')
        event = Event(*args)
        if self.fail_method:
            event.isAltDown = None
        return event

    def MouseEvent(self, *args):
        if self.fail_construct:
            raise TypeError('unknown constructor')
        return MouseEvent(*args)

    def isKeyDown(self, key):
        return key in self.physical


class Game(object):
    def __init__(self):
        self.keys = []
        self.mouse = []
        self.fail_down = False

    def handleKeyEvent(self, event):
        if self.fail_down and event.isKeyDown():
            raise RuntimeError('dispatch failed')
        self.keys.append((event.key, event.isKeyDown()))
        return True

    def handleMouseEvent(self, event):
        self.mouse.append((event.dx, event.dy, event.dz))
        return True


class Math(object):
    @staticmethod
    def Vector2(x, y):
        return (x, y)


class Cursor(object):
    position = (0.0, 0.0)


class GUI(object):
    @staticmethod
    def mcursor():
        return Cursor()


class Mapping(object):
    def __init__(self, bigworld):
        self.bigworld = bigworld
        self.commands = {
            Keys.KEY_W: [1], Keys.KEY_S: [3], Keys.KEY_A: [4], Keys.KEY_D: [5],
            Keys.KEY_LEFTMOUSE: [27], Keys.KEY_SPACE: [58], Keys.KEY_LSHIFT: [39],
            Keys.KEY_PGDN: [37], Keys.KEY_PGUP: [38],
        }

    def isFired(self, command, key):
        return command in self.commands.get(key, [])

    def isActive(self, command):
        for key in self.bigworld.physical:
            if self.isFired(command, key):
                return True
        return False

    def isActiveList(self, commands):
        return any(self.isActive(command) for command in commands)


class CommandMapping(object):
    CMD_MOVE_FORWARD = 1
    CMD_MOVE_FORWARD_SPEC = 2
    CMD_MOVE_BACKWARD = 3
    CMD_ROTATE_LEFT = 4
    CMD_ROTATE_RIGHT = 5
    CMD_CM_SHOOT = 27
    CMD_CM_INCREASE_ZOOM = 37
    CMD_CM_DECREASE_ZOOM = 38
    CMD_CM_ALTERNATE_MODE = 39
    CMD_BLOCK_TRACKS = 58

    def __init__(self, bigworld):
        self.g_instance = Mapping(bigworld)


class InputTests(unittest.TestCase):
    def setUp(self):
        self.bigworld = BigWorld()
        self.game = Game()
        self.command_mapping = CommandMapping(self.bigworld)
        CommandMapping.g_instance = self.command_mapping.g_instance
        self.dispatcher = InputDispatcher(
            self.bigworld, self.game, Keys, Math, GUI,
            self.command_mapping)

    def test_probe_constructs_without_dispatch(self):
        self.assertTrue(self.dispatcher.available)
        self.assertEqual([], self.game.keys)
        self.assertEqual([], self.game.mouse)

    def test_probe_failure_disables_availability(self):
        self.bigworld.fail_construct = True
        dispatcher = InputDispatcher(
            self.bigworld, self.game, Keys, Math, GUI, self.command_mapping)
        self.assertFalse(dispatcher.available)
        self.assertIn('unknown constructor', dispatcher.probe_error)

    def test_probe_checks_methods_used_by_game_dispatch(self):
        self.bigworld.fail_method = True
        dispatcher = InputDispatcher(
            self.bigworld, self.game, Keys, Math, GUI, self.command_mapping)
        self.assertFalse(dispatcher.available)
        self.assertIn('NoneType', dispatcher.probe_error)
        self.assertEqual([], self.game.keys)

    def test_key_down_up_and_mouse(self):
        self.dispatcher.set_key(Keys.KEY_W, True)
        self.dispatcher.set_key(Keys.KEY_W, False)
        self.dispatcher.mouse(3, -2, 1)
        self.assertEqual([(Keys.KEY_W, True), (Keys.KEY_W, False)], self.game.keys)
        self.assertEqual([(3, -2, 1)], self.game.mouse)

    def test_physical_key_is_not_double_pressed_or_released(self):
        self.bigworld.physical.add(Keys.KEY_W)
        self.dispatcher.set_key(Keys.KEY_W, True)
        self.dispatcher.set_key(Keys.KEY_W, False)
        self.assertEqual([], self.game.keys)
        self.assertEqual((), self.dispatcher.virtual_keys)

    def test_virtual_release_does_not_release_new_physical_hold(self):
        self.dispatcher.set_key(Keys.KEY_W, True)
        self.bigworld.physical.add(Keys.KEY_W)
        self.dispatcher.set_key(Keys.KEY_W, False)
        self.assertEqual([(Keys.KEY_W, True)], self.game.keys)

    def test_scoped_command_mapping_supports_held_movement(self):
        self.dispatcher.apply_actions(set(['forward']), { 'forward': Keys.KEY_W })
        mapping = self.command_mapping.g_instance
        self.assertTrue(mapping.isActive(CommandMapping.CMD_MOVE_FORWARD))
        self.assertTrue(mapping.isActiveList([CommandMapping.CMD_MOVE_FORWARD]))
        self.dispatcher.apply_actions(set(), {})
        self.assertFalse(mapping.isActive(CommandMapping.CMD_MOVE_FORWARD))
        self.assertIn('isActive', mapping.__dict__)
        self.dispatcher.release_all()
        self.assertNotIn('isActive', mapping.__dict__)

    def test_foreign_wrapper_keeps_physical_mapping_after_release(self):
        self.dispatcher.apply_actions(set(['forward']), {'forward': Keys.KEY_W})
        mapping = self.command_mapping.g_instance
        our_wrapper = mapping.isActive

        def foreign_wrapper(command):
            return our_wrapper(command)

        mapping.isActive = foreign_wrapper
        self.dispatcher.release_all()
        self.assertFalse(mapping.isActive(CommandMapping.CMD_MOVE_FORWARD))
        self.bigworld.physical.add(Keys.KEY_W)
        self.assertTrue(mapping.isActive(CommandMapping.CMD_MOVE_FORWARD))

    def test_release_all_and_restore(self):
        self.dispatcher.apply_actions(set(['forward', 'left']), {
            'forward': Keys.KEY_W, 'left': Keys.KEY_A,
        })
        self.dispatcher.release_all()
        self.assertEqual((), self.dispatcher.virtual_keys)
        self.assertEqual((Keys.KEY_A, False), self.game.keys[-2])
        self.assertEqual((Keys.KEY_W, False), self.game.keys[-1])
        self.assertNotIn('isActive', self.command_mapping.g_instance.__dict__)

    def test_failed_down_is_cleaned_up(self):
        self.game.fail_down = True
        with self.assertRaises(InputError):
            self.dispatcher.set_key(Keys.KEY_W, True)
        self.game.fail_down = False
        self.dispatcher.release_all()
        self.assertEqual((), self.dispatcher.virtual_keys)
        self.assertIn((Keys.KEY_W, False), self.game.keys)

    def test_binding_resolver_uses_current_mapping(self):
        bindings = KeyBindings(self.command_mapping, Keys)
        resolved = bindings.resolve()
        self.assertEqual(Keys.KEY_W, resolved['forward'])
        mapping = self.command_mapping.g_instance
        mapping.commands[Keys.KEY_UPARROW] = [CommandMapping.CMD_MOVE_FORWARD]
        del mapping.commands[Keys.KEY_W]
        resolved = bindings.resolve()
        self.assertEqual(Keys.KEY_UPARROW, resolved['forward'])


if __name__ == '__main__':
    unittest.main()
