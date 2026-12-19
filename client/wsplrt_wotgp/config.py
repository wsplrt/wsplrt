# -*- coding: utf-8 -*-
"""Small, defensive JSON settings store for the game client."""

import copy
import io
import json
import math
import os
import shutil
import sys

from wsplrt_wotgp.constants import DEFAULT_SETTINGS, SPEC_BY_KEY

try:
    INTEGER_TYPES = (int, long)
    TEXT_TYPE = unicode
except NameError:
    INTEGER_TYPES = (int,)
    TEXT_TYPE = str


def _number(value, fallback, minimum, maximum):
    if isinstance(value, bool) or not isinstance(value, INTEGER_TYPES + (float,)):
        return fallback
    value = float(value)
    if math.isnan(value) or math.isinf(value):
        return fallback
    return max(minimum, min(maximum, value))


def validated_settings(value):
    """Return only known settings, clamped to their documented ranges."""
    source = value if isinstance(value, dict) else {}
    result = copy.deepcopy(DEFAULT_SETTINGS)
    for key, spec in SPEC_BY_KEY.items():
        if key not in source:
            continue
        candidate = source[key]
        if spec['kind'] == 'bool':
            if isinstance(candidate, bool):
                result[key] = candidate
        else:
            result[key] = _number(candidate, result[key], spec['minimum'],
                                  spec['maximum'])
    # These two values are advanced JSON settings, not separate panel rows.
    result['move_release'] = _number(source.get('move_release'),
        result['move_release'], 0.05, result['move_press'])
    result['navigation_repeat_delay'] = _number(
        source.get('navigation_repeat_delay'), result['navigation_repeat_delay'],
        0.15, 2.0)
    result['navigation_repeat_interval'] = _number(
        source.get('navigation_repeat_interval'),
        result['navigation_repeat_interval'], 0.05, 1.0)
    result['poll_interval_ms'] = int(round(result['poll_interval_ms']))
    return result


def default_settings():
    return copy.deepcopy(DEFAULT_SETTINGS)


def _path_text(value):
    if isinstance(value, TEXT_TYPE):
        return value
    encoding = sys.getfilesystemencoding() or 'utf-8'
    try:
        return value.decode(encoding, 'replace')
    except AttributeError:
        return TEXT_TYPE(value)


def _atomic_replace(source, destination):
    if hasattr(os, 'replace'):
        os.replace(source, destination)
        return
    if os.name == 'nt':
        import ctypes
        move = ctypes.windll.kernel32.MoveFileExW
        move.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_ulong]
        move.restype = ctypes.c_int
        # MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH
        if not move(_path_text(source), _path_text(destination), 0x1 | 0x8):
            if hasattr(ctypes, 'get_last_error'):
                error_code = ctypes.get_last_error()
            else:
                error_code = ctypes.GetLastError()
            raise OSError('MoveFileExW failed: %s' % error_code)
        return
    os.rename(source, destination)


class ConfigStore(object):
    def __init__(self, path, logger=None):
        self.path = path
        self.logger = logger
        self.values = default_settings()
        self.last_error = ''
        self.load_failed = False

    def _log(self, message):
        if self.logger is not None:
            self.logger.warning(message)

    def load(self):
        self.last_error = ''
        self.load_failed = False
        if not os.path.isfile(self.path):
            self.values = default_settings()
            return self.values
        try:
            with io.open(self.path, 'r', encoding='utf-8') as handle:
                raw = json.load(handle)
            if not isinstance(raw, dict):
                raise ValueError('settings root is not an object')
            self.values = validated_settings(raw)
        except Exception as exc:
            # Never overwrite a corrupt/user-edited file during load.
            self.last_error = str(exc)
            self.load_failed = True
            self.values = default_settings()
            self._log('WOTGP: could not load settings: %s' % exc)
        return self.values

    def save(self, force=False):
        if self.load_failed and not force:
            raise RuntimeError('refusing to overwrite unreadable settings; '
                               'use an explicit panel change to replace them')
        self.values = validated_settings(self.values)
        directory = os.path.dirname(self.path)
        if directory and not os.path.isdir(directory):
            os.makedirs(directory)
        temporary = '%s.tmp-%s' % (self.path, os.getpid())
        try:
            data = json.dumps(self.values, ensure_ascii=False, indent=2,
                              sort_keys=True)
            if isinstance(data, TEXT_TYPE):
                data = data.encode('utf-8')
            with open(temporary, 'wb') as handle:
                handle.write(data)
                handle.write(b'\n')
                handle.flush()
                os.fsync(handle.fileno())
            if os.path.isfile(self.path):
                shutil.copy2(self.path, self.path + '.bak')
            _atomic_replace(temporary, self.path)
        except Exception:
            try:
                if os.path.isfile(temporary):
                    os.remove(temporary)
            except OSError:
                pass
            raise
        self.load_failed = False
        self.last_error = ''
        return self.values

    def set(self, key, value):
        if key not in SPEC_BY_KEY:
            raise KeyError(key)
        candidate = dict(self.values)
        candidate[key] = value
        self.values = validated_settings(candidate)
        # This method is called only by an explicit panel edit. Automatic
        # fail-closed cleanup uses save() and therefore cannot replace a
        # corrupt/user-edited file without that explicit action.
        self.save(force=True)
        return self.values[key]
