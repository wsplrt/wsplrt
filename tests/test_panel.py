# -*- coding: utf-8 -*-
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'client'))

from wsplrt_wotgp.config import ConfigStore
from wsplrt_wotgp.constants import BUTTON_A, BUTTON_B
from wsplrt_wotgp.panel import SettingsPanel


class Values(object):
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class Node(object):
    def __init__(self, value=''):
        self.value = value
        self.text = value
        self.textureName = value
        self.children = []
        self.position = (0, 0, 0)
        self.visible = True
        self.script = 'not-passive'
        self.focus = True

    def addChild(self, node, name):
        self.children.append((name, node))


class GUI(object):
    Simple = Values(
        eHAnchor=Values(LEFT=0), eVAnchor=Values(TOP=0),
        ePositionMode=Values(PIXEL=1, LEGACY=2),
        eSizeMode=Values(PIXEL=1, LEGACY=2),
        eMaterialFX=Values(BLEND=1),
    )

    def __init__(self):
        self.roots = []
        self.fail_add_root = False

    def Window(self, texture):
        return Node(texture)

    def Text(self, text):
        return Node(text)

    def screenResolution(self):
        return (1920, 1080)

    def addRoot(self, root):
        self.roots.append(root)
        if self.fail_add_root:
            raise RuntimeError('attached then failed')

    def delRoot(self, root):
        self.roots.remove(root)


def frame(**kwargs):
    result = {'buttons': 0, 'pressed_buttons': 0, 'left_x': 0.0, 'left_y': 0.0}
    result.update(kwargs)
    return result


class PanelTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.mkdtemp(prefix='wotgp-panel-')
        self.store = ConfigStore(os.path.join(self.directory, 'settings.json'))
        self.store.load()
        self.gui = GUI()
        self.changes = []
        self.panel = SettingsPanel(self.gui, self.store,
                                   lambda key, value: self.changes.append((key, value)) or '')
        self.panel.init()

    def tearDown(self):
        self.panel.destroy()
        shutil.rmtree(self.directory)

    def test_native_tree_is_passive_and_initially_hidden(self):
        self.assertEqual(1, len(self.gui.roots))
        self.assertFalse(self.panel.visible)
        self.assertIsNone(self.panel.root.script)
        self.assertFalse(self.panel.root.focus)
        self.assertEqual('wotgp/settings.font', self.panel.text.font)
        self.assertEqual(['selection', 'text'],
                         [name for name, node in self.panel.root.children])
        self.assertEqual(self.panel.selection.position[2], self.panel.text.position[2])
        self.panel.open()
        self.assertTrue(self.panel.visible)
        self.assertIn(u'Включить управление', self.panel.text.text)
        self.assertIn(u'ВЫКЛ', self.panel.text.text)

    def test_accept_enables_and_saves(self):
        self.panel.open()
        self.panel.handle_frame(frame(pressed_buttons=BUTTON_A), 0.02)
        self.assertTrue(self.store.values['enabled'])
        self.assertEqual([('enabled', True)], self.changes)
        self.assertTrue(os.path.isfile(self.store.path))

    def test_failed_apply_forces_master_off(self):
        self.panel.on_change = lambda key, value: 'probe failed'
        self.panel.open()
        self.panel.handle_frame(frame(pressed_buttons=BUTTON_A), 0.02)
        self.assertFalse(self.store.values['enabled'])
        self.assertIn('probe failed', self.panel.last_error)

    def test_numeric_adjust_preserves_navigation_hold(self):
        self.panel.open()
        self.panel.selected = 1
        self.panel.handle_frame(frame(left_x=0.8), 0.02)
        self.assertAlmostEqual(0.19, self.store.values['left_deadzone'])
        self.assertEqual('nav_right', self.panel.mapper._nav_direction)
        self.panel.handle_frame(frame(left_x=0.8), 0.02)
        self.assertAlmostEqual(0.19, self.store.values['left_deadzone'])

    def test_partial_add_root_can_be_destroyed(self):
        self.panel.destroy()
        self.gui.fail_add_root = True
        panel = SettingsPanel(self.gui, self.store, None)
        with self.assertRaises(RuntimeError):
            panel.init()
        panel.destroy()
        self.assertEqual([], self.gui.roots)

    def test_back_closes_and_destroy_removes_root(self):
        self.panel.open()
        self.panel.handle_frame(frame(pressed_buttons=BUTTON_B), 0.02)
        self.assertFalse(self.panel.visible)
        self.panel.destroy()
        self.assertEqual([], self.gui.roots)


if __name__ == '__main__':
    unittest.main()
