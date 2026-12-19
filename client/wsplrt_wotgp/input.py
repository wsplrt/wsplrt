# -*- coding: utf-8 -*-
"""Synthetic BigWorld events with scoped held-key support and release-all."""

try:
    INTEGER_TYPES = (int, long)
except NameError:
    INTEGER_TYPES = (int,)


class InputError(Exception):
    pass


class KeyBindings(object):
    """Resolve actions through the player's current CommandMapping."""

    def __init__(self, command_mapping, keys, logger=None):
        self.command_mapping = command_mapping
        self.keys = keys
        self.logger = logger
        self.values = {}
        self.missing = []

    def _candidates(self, preferred):
        values = set([preferred])
        for name in dir(self.keys):
            if not name.startswith('KEY_'):
                continue
            try:
                value = getattr(self.keys, name)
            except Exception:
                continue
            if isinstance(value, INTEGER_TYPES) and 0 < value < 2048:
                values.add(value)
        return sorted(values, key=lambda item: (item != preferred, item))

    def _find(self, commands, preferred):
        mapping = self.command_mapping.g_instance
        if mapping is None:
            return None
        candidates = self._candidates(preferred)
        for command in commands:
            if command is None:
                continue
            for key in candidates:
                try:
                    if mapping.isFired(command, key):
                        return key
                except Exception:
                    return None
        return None

    def resolve(self):
        cm = self.command_mapping
        keys = self.keys
        specs = {
            'forward': ((cm.CMD_MOVE_FORWARD, cm.CMD_MOVE_FORWARD_SPEC), keys.KEY_W),
            'backward': ((cm.CMD_MOVE_BACKWARD,), keys.KEY_S),
            'left': ((cm.CMD_ROTATE_LEFT,), keys.KEY_A),
            'right': ((cm.CMD_ROTATE_RIGHT,), keys.KEY_D),
            'fire': ((cm.CMD_CM_SHOOT,), keys.KEY_LEFTMOUSE),
            'handbrake': ((cm.CMD_BLOCK_TRACKS,), keys.KEY_SPACE),
            'alternate': ((cm.CMD_CM_ALTERNATE_MODE,), keys.KEY_LSHIFT),
            'zoom_in': ((cm.CMD_CM_INCREASE_ZOOM,), keys.KEY_PGDN),
            'zoom_out': ((cm.CMD_CM_DECREASE_ZOOM,), keys.KEY_PGUP),
        }
        resolved = {}
        missing = []
        for action, (commands, preferred) in specs.items():
            key = self._find(commands, preferred)
            if key is None:
                missing.append(action)
            else:
                resolved[action] = key
        self.values = resolved
        self.missing = missing
        if missing and self.logger is not None:
            self.logger.warning('WOTGP: actions without a primary key binding: %s',
                                ','.join(sorted(missing)))
        return resolved


class InputDispatcher(object):
    def __init__(self, bigworld, game, keys, math_module, gui,
                 command_mapping, logger=None):
        self.bigworld = bigworld
        self.game = game
        self.keys = keys
        self.math = math_module
        self.gui = gui
        self.command_mapping = command_mapping
        self.logger = logger
        self.last_error = ''
        self._virtual_down = set()
        self._sent_down = set()
        self._cm = None
        self._cm_had_own = False
        self._cm_own_value = None
        self._original_is_active = None
        self._original_is_fired = None
        self._installed_is_active = None
        self.probe_error = self._probe()

    def _log_exception(self, message):
        self.last_error = message
        if self.logger is not None:
            self.logger.exception('WOTGP: %s', message)

    def _cursor(self):
        try:
            return self.gui.mcursor().position
        except Exception:
            return self.math.Vector2(0.0, 0.0)

    def _probe(self):
        """Construct only; never dispatch a probe event into the game."""
        try:
            cursor = self.math.Vector2(0.0, 0.0)
            event = self.bigworld.KeyEvent(self.keys.KEY_NONE, -1, 0, None, cursor)
            event.isKeyDown()
            event.isKeyUp()
            event.isRepeatedEvent()
            event.isMouseButton()
            event.isShiftDown()
            event.isCtrlDown()
            event.isAltDown()
            event.isModifierDown()
            event.key, event.modifiers, event.repeatCount
            event.character, event.cursorPosition
            mouse = self.bigworld.MouseEvent(0, 0, 0, cursor)
            mouse.dx, mouse.dy, mouse.dz, mouse.cursorPosition
            return ''
        except Exception as exc:
            return '%s: %s' % (type(exc).__name__, exc)

    @property
    def available(self):
        return not self.probe_error

    @property
    def virtual_keys(self):
        return tuple(sorted(self._virtual_down))

    def _send_key(self, key, down):
        try:
            event = self.bigworld.KeyEvent(
                key, 0 if down else -1, 0, None, self._cursor())
            self.game.handleKeyEvent(event)
        except Exception as exc:
            self._log_exception('key dispatch failed for %s: %s' % (key, exc))
            raise InputError(str(exc))

    def _physical_down(self, key):
        try:
            return bool(self.bigworld.isKeyDown(key))
        except Exception as exc:
            self._log_exception('isKeyDown failed for %s: %s' % (key, exc))
            raise InputError(str(exc))

    def set_key(self, key, down):
        if down:
            if key in self._virtual_down:
                return
            physical = self._physical_down(key)
            self._virtual_down.add(key)
            # Do not generate a second down for a physically held key.
            if not physical:
                self._sent_down.add(key)
                self._send_key(key, True)
            return

        if key not in self._virtual_down:
            return
        was_sent = key in self._sent_down
        physical = self._physical_down(key) if was_sent else False
        self._virtual_down.discard(key)
        if was_sent and not physical:
            # Keep the key logically down if the up call fails, so release_all
            # can make another best-effort attempt instead of forgetting it.
            try:
                self._send_key(key, False)
            except Exception:
                self._virtual_down.add(key)
                raise
        self._sent_down.discard(key)

    def pulse(self, key):
        self.set_key(key, True)
        self.set_key(key, False)

    def apply_actions(self, actions, bindings):
        self._ensure_command_mapping()
        desired = set()
        for action in actions:
            key = bindings.get(action)
            if key is not None:
                desired.add(key)
        # Releases first prevent opposite movement directions being held during
        # a transition. New presses then follow the normal game key path.
        for key in sorted(self._virtual_down - desired, reverse=True):
            self.set_key(key, False)
        for key in sorted(desired - self._virtual_down):
            self.set_key(key, True)

    def mouse(self, dx, dy, dz=0):
        dx, dy, dz = int(dx), int(dy), int(dz)
        if not (dx or dy or dz):
            return
        try:
            event = self.bigworld.MouseEvent(dx, dy, dz, self._cursor())
            self.game.handleMouseEvent(event)
        except Exception as exc:
            self._log_exception('mouse dispatch failed: %s' % exc)
            raise InputError(str(exc))

    def _is_active(self, command, original_active=None, original_fired=None):
        # The installed closure supplies its original methods as defaults.
        # They remain valid even if another mod wraps our wrapper later.
        active = (self._original_is_active if original_active is None
                  else original_active)
        fired = self._original_is_fired if original_fired is None else original_fired
        try:
            if active is not None and active(command):
                return True
            if fired is not None:
                for key in tuple(self._virtual_down):
                    if fired(command, key):
                        return True
        except Exception as exc:
            # Do not throw into Avatar's own update loop. Latch the error so
            # the next WOTGP tick fails closed; this lookup returns False for
            # the current game frame instead of reporting movement active.
            self._log_exception('scoped isActive failed: %s' % exc)
        return False

    def _restore_command_mapping(self):
        mapping = self._cm
        self._cm = None
        if mapping is None:
            return
        try:
            current = mapping.__dict__.get('isActive')
            if current == self._installed_is_active:
                if self._cm_had_own:
                    mapping.isActive = self._cm_own_value
                else:
                    del mapping.isActive
            elif self.logger is not None:
                self.logger.warning('WOTGP: another mod wrapped isActive; left it untouched')
        except Exception as exc:
            self._log_exception('could not restore CommandMapping: %s' % exc)
        # If a foreign wrapper remains, its call chain still references our
        # closure. That closure captured the original methods below, so physical
        # keyboard input keeps working after our virtual-key set is cleared.
        self._installed_is_active = None
        self._original_is_active = None
        self._original_is_fired = None

    def _ensure_command_mapping(self):
        mapping = self.command_mapping.g_instance
        if mapping is self._cm:
            return
        self._restore_command_mapping()
        if mapping is None:
            return
        self._cm = mapping
        self._cm_had_own = 'isActive' in mapping.__dict__
        self._cm_own_value = mapping.__dict__.get('isActive')
        self._original_is_active = mapping.isActive
        self._original_is_fired = mapping.isFired
        original_active = self._original_is_active
        original_fired = self._original_is_fired
        dispatcher = self

        def wrapped(command, _active=original_active, _fired=original_fired):
            return dispatcher._is_active(command, _active, _fired)

        self._installed_is_active = wrapped
        mapping.isActive = wrapped

    def release_all(self):
        error = None
        for key in sorted(self._virtual_down, reverse=True):
            try:
                self.set_key(key, False)
            except Exception as exc:
                error = exc
        # A failed client must never retain logical key state and resume later.
        self._virtual_down.clear()
        self._sent_down.clear()
        self._restore_command_mapping()
        if error is not None:
            self.last_error = str(error)
        return error

    def close(self):
        self.release_all()
