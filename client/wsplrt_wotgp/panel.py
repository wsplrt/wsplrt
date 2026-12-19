# -*- coding: utf-8 -*-
"""Passive native GUI settings panel, driven only by polled controller state."""

import copy

from wsplrt_wotgp import VERSION
from wsplrt_wotgp.constants import BUTTON_START, SETTING_SPECS
from wsplrt_wotgp.mapping import ControllerMapper

try:
    TEXT_TYPE = unicode
except NameError:
    TEXT_TYPE = str


class SettingsPanel(object):
    ROW_HEIGHT = 24
    TEXT_X = 24
    TEXT_Y = 16
    FIRST_ROW_LINE = 3

    def __init__(self, gui, store, on_change, logger=None):
        self.gui = gui
        self.store = store
        self.on_change = on_change
        self.logger = logger
        self.root = None
        self.text = None
        self.selection = None
        self.selected = 0
        self.status = {}
        self.last_error = ''
        self._added = False
        self._last_render = None
        self.mapper = ControllerMapper(store.values)

    def _passive(self, node):
        # Do not register native GUI input callbacks. InputDispatcher owns all
        # synthetic events; this avoids native BW::KeyEvent callback conversion.
        node.script = None
        node.focus = False
        node.mouseButtonFocus = False
        node.moveFocus = False
        node.crossFocus = False
        node.dragFocus = False
        node.dropFocus = False

    def _place(self, node, x, y):
        simple = self.gui.Simple
        node.horizontalAnchor = simple.eHAnchor.LEFT
        node.verticalAnchor = simple.eVAnchor.TOP
        node.horizontalPositionMode = simple.ePositionMode.PIXEL
        node.verticalPositionMode = simple.ePositionMode.PIXEL
        node.position = (x, y, 0)

    def _window(self, parent, name, texture, x, y, width, height):
        node = self.gui.Window(texture)
        self._passive(node)
        simple = self.gui.Simple
        node.widthMode = simple.eSizeMode.PIXEL
        node.heightMode = simple.eSizeMode.PIXEL
        node.materialFX = simple.eMaterialFX.BLEND
        node.colour = (255, 255, 255, 255)
        node.width = width
        node.height = height
        self._place(node, x, y)
        if parent is not None:
            parent.addChild(node, name)
        return node

    def init(self):
        width, height = 760, 500
        screen_w, screen_h = self.gui.screenResolution()
        x = max(8, int((float(screen_w) - width) / 2))
        y = max(8, int((float(screen_h) - height) / 2))
        self.root = self._window(None, 'wotgpSettings',
            'gui/maps/wotgp/panel.dds', x, y, width, height)
        self.selection = self._window(self.root, 'selection',
            'gui/maps/wotgp/selection.dds', 12, 86, width - 24, self.ROW_HEIGHT)
        self.text = self.gui.Text(u'')
        self._passive(self.text)
        self.text.font = 'wotgp/settings.font'
        self.text.colour = (235, 241, 248, 255)
        self.text.colourFormatting = False
        self.text.multiline = True
        self.text.explicitSize = False
        self.text.widthMode = self.gui.Simple.eSizeMode.LEGACY
        self.text.heightMode = self.gui.Simple.eSizeMode.LEGACY
        self._place(self.text, self.TEXT_X, self.TEXT_Y)
        self.root.addChild(self.text, 'text')
        self.root.visible = False
        # Mark before addRoot: a foreign GUI implementation may attach the root
        # and then raise. Runtime _fail() must still attempt delRoot().
        self._added = True
        self.gui.addRoot(self.root)
        self.render(force=True)
        return self

    @property
    def visible(self):
        return bool(self.root is not None and self.root.visible)

    def open(self):
        if self.root is None:
            return
        self.mapper.reset()
        self.selected = 0
        self.root.visible = True
        self.render(force=True)

    def close(self):
        if self.root is not None:
            self.root.visible = False
        self.mapper.reset()

    def set_status(self, status):
        self.status = dict(status)
        if self.visible:
            self.render()

    def _value(self, spec):
        value = self.store.values.get(spec['key'])
        if spec['kind'] == 'bool':
            return u'ВКЛ' if value else u'ВЫКЛ'
        digits = spec.get('digits', 0)
        return ('%.*f' % (digits, float(value)))

    def render(self, force=False):
        if self.root is None:
            return
        lines = [
            u'WOTGP %s — ALPHA / тестовая сборка' % TEXT_TYPE(VERSION),
            u'Back+Start/B: закрыть   D-pad/стик: выбор   A: переключить',
            u'',
        ]
        for index, spec in enumerate(SETTING_SPECS):
            marker = u'>' if index == self.selected else u' '
            lines.append(u'%s %s: %s' % (marker, spec['label'], self._value(spec)))
        lines.append(u'')
        lines.append(u'Контроллер: %s | Контекст: %s | Ввод: %s' % (
            (u'да, slot %s' % TEXT_TYPE(self.status.get('controller_index'))
             if self.status.get('connected') else u'нет'),
            TEXT_TYPE(self.status.get('context', 'none')),
            u'ВКЛ' if self.store.values.get('enabled') else u'ВЫКЛ'))
        lines.append(u'DLL: %s' % TEXT_TYPE(self.status.get('library', 'unknown')))
        keys = self.status.get('keys', ())
        lines.append(u'Виртуальные клавиши: %s' % (
            u','.join([TEXT_TYPE(key) for key in keys]) if keys else u'нет'))
        error = self.last_error or self.status.get('error', '')
        lines.append(u'Статус: %s' % (TEXT_TYPE(error)[:110] if error else u'ожидание'))
        value = u'\n'.join(lines)
        if force or value != self._last_render:
            self.text.text = value
            self._last_render = value
        selection_y = (self.TEXT_Y + (self.FIRST_ROW_LINE + self.selected) *
                       self.ROW_HEIGHT - 2)
        self.selection.position = (12, selection_y, 0)
        self.selection.visible = self.visible

    def _change(self, key, value):
        previous = copy.deepcopy(self.store.values)
        try:
            actual = self.store.set(key, value)
            error = self.on_change(key, actual) if self.on_change else ''
            if error:
                raise ValueError(error)
            self.last_error = ''
        except Exception as exc:
            self.store.values = previous
            # Any failed apply is fail-closed, even if an older config had
            # master input enabled.
            self.store.values['enabled'] = False
            try:
                self.store.save()
            except Exception:
                pass
            self.last_error = str(exc)
            if self.logger is not None:
                self.logger.exception('WOTGP: setting change failed')
        # Keep navigation hold/repeat state while a value is being adjusted.
        self.mapper.settings = self.store.values
        self.render(force=True)

    def _adjust(self, direction):
        spec = SETTING_SPECS[self.selected]
        key = spec['key']
        current = self.store.values[key]
        if spec['kind'] == 'bool':
            self._change(key, not current)
            return
        value = float(current) + float(direction) * float(spec['step'])
        value = max(float(spec['minimum']), min(float(spec['maximum']), value))
        digits = spec.get('digits', 0)
        value = round(value, digits)
        if key == 'poll_interval_ms':
            value = int(round(value))
        self._change(key, value)

    def handle_frame(self, frame, dt):
        if not self.visible:
            return False
        if frame.get('pressed_buttons', 0) & BUTTON_START:
            self.close()
            return True
        pulses = self.mapper.hangar(frame, dt)
        for pulse in pulses:
            if pulse == 'back':
                self.close()
                return True
            if pulse == 'accept':
                spec = SETTING_SPECS[self.selected]
                if spec['kind'] == 'bool':
                    self._adjust(1)
                else:
                    self._adjust(1)
            elif pulse == 'nav_up':
                self.selected = (self.selected - 1) % len(SETTING_SPECS)
            elif pulse == 'nav_down':
                self.selected = (self.selected + 1) % len(SETTING_SPECS)
            elif pulse == 'nav_left':
                self._adjust(-1)
            elif pulse == 'nav_right':
                self._adjust(1)
            self.render()
        return True

    def destroy(self):
        self.close()
        if self._added and self.root is not None:
            try:
                self.gui.delRoot(self.root)
            except Exception:
                if self.logger is not None:
                    self.logger.exception('WOTGP: could not remove panel root')
        self._added = False
        self.root = self.text = self.selection = None
