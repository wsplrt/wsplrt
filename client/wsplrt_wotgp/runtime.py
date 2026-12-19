# -*- coding: utf-8 -*-
"""Game-client composition root and fail-closed polling loop."""

import logging
import logging.handlers
import os
import time
import traceback

from wsplrt_wotgp import MOD_ID, VERSION
from wsplrt_wotgp.config import ConfigStore
from wsplrt_wotgp.constants import (
    BUTTON_BACK, BUTTON_START, CONTEXT_BATTLE, CONTEXT_HANGAR, CONTEXT_NONE,
)
from wsplrt_wotgp.input import InputDispatcher, KeyBindings
from wsplrt_wotgp.mapping import ControllerMapper, is_neutral
from wsplrt_wotgp.native import NativeBridge
from wsplrt_wotgp.panel import SettingsPanel
from wsplrt_wotgp.paths import config_directory, find_game_root, find_native_dll


class WotgpClient(object):
    def __init__(self):
        self.initialized = False
        self.failed = False
        self.root = None
        self.store = None
        self.native = None
        self.dispatcher = None
        self.panel = None
        self.bindings = None
        self.mapper = None
        self.logger = None
        self._log_handler = None
        self.bigworld = None
        self.game = None
        self.keys = None
        self._callback_id = None
        self._last_time = 0.0
        self._previous_buttons = 0
        self._was_connected = False
        self._controller_index = None
        self._was_focused = True
        self._awaiting_neutral = True
        self._context = CONTEXT_NONE
        self._last_binding_resolve = 0.0
        self._hangar_keys = {}

    def _make_logger(self, directory):
        logger = logging.getLogger('wsplrt_wotgp')
        logger.setLevel(logging.INFO)
        logger.propagate = False
        handler = logging.handlers.RotatingFileHandler(
            os.path.join(directory, 'wotgp.log'), maxBytes=1000000,
            backupCount=2, encoding='utf-8')
        handler.setFormatter(logging.Formatter(
            '%(asctime)s %(levelname)s %(message)s'))
        logger.addHandler(handler)
        self._log_handler = handler
        return logger

    def init(self):
        if self.initialized or self.failed:
            return
        try:
            self.root = find_game_root()
            directory = config_directory(self.root)
            if not os.path.isdir(directory):
                os.makedirs(directory)
            self.logger = self._make_logger(directory)
            self.logger.info('WOTGP %s initializing (%s); root=%s; cwd=%s',
                             VERSION, MOD_ID, self.root, os.getcwd())
            self.store = ConfigStore(os.path.join(directory, 'settings.json'),
                                     self.logger)
            settings = self.store.load()

            # Imports are deliberately inside init: pure mapping/config modules
            # remain offline-testable without BigWorld.
            import BigWorld
            import CommandMapping
            import GUI
            import Keys
            import Math
            import game
            self.bigworld = BigWorld
            self.game = game
            self.keys = Keys
            self._command_mapping = CommandMapping

            self.native = NativeBridge(find_native_dll(self.root))
            self.native.load(settings)
            self.dispatcher = InputDispatcher(
                BigWorld, game, Keys, Math, GUI, CommandMapping, self.logger)
            if self.dispatcher.probe_error:
                settings['enabled'] = False
                self.store.values = settings
                if not self.store.load_failed:
                    self.store.save()
                else:
                    self.logger.error('WOTGP: preserving unreadable settings file')
                self.logger.error('WOTGP: synthetic-event probe failed: %s',
                                  self.dispatcher.probe_error)
            self.bindings = KeyBindings(CommandMapping, Keys, self.logger)
            self.mapper = ControllerMapper(settings)
            self._hangar_keys = {
                'nav_up': Keys.KEY_UPARROW,
                'nav_down': Keys.KEY_DOWNARROW,
                'nav_left': Keys.KEY_LEFTARROW,
                'nav_right': Keys.KEY_RIGHTARROW,
                'accept': Keys.KEY_RETURN,
                'back': Keys.KEY_ESCAPE,
            }
            self.panel = SettingsPanel(GUI, self.store,
                                       self._setting_changed, self.logger)
            self.panel.init()
            self.initialized = True
            self.failed = False
            self._awaiting_neutral = True
            self._last_time = time.time()
            self._schedule()
            self.logger.info('WOTGP: ready; DLL=%s (%s); input enabled=%s; probe=%s',
                             self.native.library_name, self.native.library_path,
                             settings.get('enabled'),
                             self.dispatcher.probe_error or 'ok')
        except Exception as exc:
            self._fail(exc)

    def _schedule(self):
        if not self.initialized or self.failed or self._callback_id is not None:
            return
        seconds = max(0.01, min(0.10,
            float(self.store.values['poll_interval_ms']) / 1000.0))
        self._callback_id = self.bigworld.callback(seconds, self._tick)

    def _detect_context(self):
        player = self.bigworld.player()
        if player is not None and bool(getattr(player, 'isOnArena', False)):
            return CONTEXT_BATTLE
        try:
            from helpers import dependency
            from skeletons.gui.app_loader import IAppLoader
            loader = dependency.instance(IAppLoader)
            if loader.getDefBattleApp() is not None:
                return CONTEXT_BATTLE
            if loader.getDefLobbyApp() is not None:
                return CONTEXT_HANGAR
        except Exception:
            # During login/space transitions no controller input is safest.
            return CONTEXT_NONE
        return CONTEXT_NONE

    def _battle_ready(self):
        player = self.bigworld.player()
        if player is None or getattr(player, 'inputHandler', None) is None:
            return False
        replay = getattr(self.game, 'g_replayCtrl', None)
        if replay is not None and bool(getattr(replay, 'isPlaying', False)):
            return False
        try:
            if not player.userSeesWorld():
                return False
            if player.isObserver():
                return False
            # CURSOR_DETACHED is zero; every other flag represents a GUI or
            # disabled-control mode, not just the cursor-attached subset.
            if player.getForcedGuiControlModeFlags():
                return False
        except Exception:
            return False
        return True

    def _status(self, frame=None):
        error = ''
        if self.dispatcher is not None:
            error = self.dispatcher.probe_error or self.dispatcher.last_error
        if not error and self.store is not None:
            error = self.store.last_error
        return {
            'connected': bool(frame and frame.get('connected')),
            'focused': bool(frame.get('focused', True)) if frame else False,
            'controller_index': (int(frame.get('controller_index', -1))
                                 if frame and frame.get('connected') else -1),
            'context': self._context,
            'library': self.native.library_name if self.native else 'unavailable',
            'keys': self.dispatcher.virtual_keys if self.dispatcher else (),
            'error': error,
        }

    def _toggle_panel(self):
        if self.dispatcher is not None:
            self.dispatcher.release_all()
        if self.mapper is not None:
            self.mapper.reset()
        if self.panel.visible:
            self.panel.close()
        else:
            self.panel.open()
        self._awaiting_neutral = True

    def _process(self, frame, dt, now):
        # Native focus is sampled on the same main-thread poll as XInput. A
        # foreground window owned by another process blocks all game input;
        # regaining focus always requires a fresh neutral frame.
        focused = bool(frame.get('focused', True))
        if not focused:
            if self._was_focused:
                self.logger.info('WOTGP: client focus lost; releasing input')
                self._was_focused = False
                self._awaiting_neutral = True
                self.dispatcher.release_all()
                self.native.reset()
                self.mapper.reset()
                self.panel.mapper.reset()
                self.panel.close()
            elif self.dispatcher.virtual_keys:
                self.dispatcher.release_all()
            self._context = CONTEXT_NONE
            self.panel.set_status(self._status(frame))
            return
        if not self._was_focused:
            self.logger.info('WOTGP: client focus restored; neutral required')
            self._was_focused = True
            self._awaiting_neutral = True
            self.dispatcher.release_all()
            self.native.reset()
            self.mapper.reset()
            self.panel.mapper.reset()

        connected = bool(frame.get('connected'))
        controller_index = int(frame.get('controller_index', 0))
        slot_changed = (connected and self._was_connected and
                        controller_index != self._controller_index)
        if connected != self._was_connected or slot_changed:
            self.logger.info('WOTGP: controller %s%s',
                             'connected' if connected else 'disconnected',
                             ' (XInput slot changed)' if slot_changed else '')
            self._was_connected = connected
            self._controller_index = controller_index if connected else None
            self._awaiting_neutral = True
            self.dispatcher.release_all()
            self.native.reset()
            self.mapper.reset()
            self.panel.mapper.reset()
        if not connected:
            self._context = CONTEXT_NONE
            self.panel.set_status(self._status(frame))
            return
        if self._awaiting_neutral:
            if self.dispatcher.virtual_keys:
                self.dispatcher.release_all()
            if is_neutral(frame):
                self._awaiting_neutral = False
                self.mapper.reset()
                self.panel.mapper.reset()
                self.logger.info('WOTGP: controller neutral; input gate open')
            self.panel.set_status(self._status(frame))
            return

        buttons = int(frame.get('buttons', 0))
        chord = BUTTON_BACK | BUTTON_START
        chord_pressed = ((buttons & chord) == chord and
                         (self._previous_buttons & chord) != chord)
        if chord_pressed:
            self._toggle_panel()
            self.panel.set_status(self._status(frame))
            return
        if self.panel.visible:
            self.panel.handle_frame(frame, dt)
            if not self.panel.visible:
                self.dispatcher.release_all()
                self.mapper.reset()
                self._awaiting_neutral = True
            self.panel.set_status(self._status(frame))
            return
        if (not self.store.values.get('enabled') or
                not self.dispatcher.available):
            if self.dispatcher.virtual_keys:
                self.dispatcher.release_all()
            self.mapper.reset()
            self.panel.set_status(self._status(frame))
            return

        context = self._detect_context()
        if context != self._context:
            self.logger.info('WOTGP: context %s -> %s', self._context, context)
            self.dispatcher.release_all()
            self.mapper.reset()
            self._context = context
            self._last_binding_resolve = 0.0
        if context == CONTEXT_BATTLE:
            if not self._battle_ready():
                if self.dispatcher.virtual_keys:
                    self.dispatcher.release_all()
                self.mapper.reset()
            else:
                if now - self._last_binding_resolve >= 5.0:
                    self.bindings.resolve()
                    self._last_binding_resolve = now
                mapped = self.mapper.battle(frame, dt)
                self.dispatcher.apply_actions(mapped['actions'],
                                              self.bindings.values)
                self.dispatcher.mouse(*mapped['mouse'])
        elif context == CONTEXT_HANGAR:
            for pulse in self.mapper.hangar(frame, dt):
                key = self._hangar_keys.get(pulse)
                if key is not None:
                    self.dispatcher.pulse(key)
        else:
            if self.dispatcher.virtual_keys:
                self.dispatcher.release_all()
            self.mapper.reset()
        self.panel.set_status(self._status(frame))

    def _tick(self):
        self._callback_id = None
        if not self.initialized or self.failed:
            return
        frame = None
        try:
            now = time.time()
            dt = min(0.10, max(0.0, now - self._last_time))
            self._last_time = now
            frame = self.native.poll()
            if self.dispatcher.last_error:
                raise RuntimeError(self.dispatcher.last_error)
            self._process(frame, dt, now)
        except Exception as exc:
            self._fail(exc)
        finally:
            if frame is not None:
                self._previous_buttons = int(frame.get('buttons', 0))
            self._schedule()

    def _setting_changed(self, key, value):
        if key == 'enabled' and value:
            if self.failed or self.native is None:
                return 'native runtime failed; restart the client'
            if not self.dispatcher.available:
                return self.dispatcher.probe_error
        try:
            self.native.configure(self.store.values)
        except Exception as exc:
            self.dispatcher.release_all()
            return str(exc)
        self.mapper.configure(self.store.values)
        if key == 'enabled':
            self.dispatcher.release_all()
            self._awaiting_neutral = True
            self.logger.info('WOTGP: master input %s',
                             'enabled' if value else 'disabled')
        return ''

    def _fail(self, exc):
        if self.failed:
            return
        self.failed = True
        if self.logger is not None:
            self.logger.error('WOTGP: fail-closed shutdown: %s', exc,
                              exc_info=True)
        else:
            # Root discovery fails before a file logger can be created. Keep a
            # diagnostic in the client's normal Python error output instead of
            # silently swallowing the initialization error.
            traceback.print_exc()
        if self._callback_id is not None and self.bigworld is not None:
            try:
                self.bigworld.cancelCallback(self._callback_id)
            except Exception:
                pass
            self._callback_id = None
        if self.dispatcher is not None:
            try:
                self.dispatcher.release_all()
            except Exception:
                pass
        if self.store is not None:
            try:
                self.store.values['enabled'] = False
                self.store.save()
            except Exception:
                pass
        if self.panel is not None:
            try:
                self.panel.last_error = str(exc)
                if self.initialized:
                    self.panel.close()
                else:
                    # init() may have added a root before raising; do not leak
                    # a partially constructed overlay into the client.
                    self.panel.destroy()
            except Exception:
                pass
        if not self.initialized and self.native is not None:
            self.native.close()

    def fini(self):
        self.initialized = False
        if self._callback_id is not None and self.bigworld is not None:
            try:
                self.bigworld.cancelCallback(self._callback_id)
            except Exception:
                pass
            self._callback_id = None
        if self.dispatcher is not None:
            try:
                self.dispatcher.close()
            except Exception:
                pass
        if self.panel is not None:
            try:
                self.panel.destroy()
            except Exception:
                pass
        if self.native is not None:
            self.native.close()
        if self.logger is not None:
            self.logger.info('WOTGP: fini')
        if self._log_handler is not None:
            self.logger.removeHandler(self._log_handler)
            self._log_handler.close()
            self._log_handler = None


_CLIENT = WotgpClient()


def get_client():
    return _CLIENT
