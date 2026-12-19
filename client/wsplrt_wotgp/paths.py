# -*- coding: utf-8 -*-
"""Local game/mod paths; no network or account-data access."""

import os


def find_game_root(start=None):
    """Find the x64 game root, never guess a writable fallback directory.

    The collector identified the game executable as ``win64/Tanki.exe``. The
    similarly named root executable is deliberately not used as a substitute.
    """
    current = os.path.abspath(start or os.getcwd())
    candidate = current
    for _ in range(6):
        if (os.path.isfile(os.path.join(candidate, 'version.xml')) and
                os.path.isfile(os.path.join(candidate, 'win64', 'Tanki.exe'))):
            return candidate
        parent = os.path.dirname(candidate)
        if parent == candidate:
            break
        candidate = parent
    raise RuntimeError('could not locate version.xml and win64/Tanki.exe; '
                       'refusing to write mod files outside the game root')


def config_directory(root):
    return os.path.join(root, 'mods', 'configs', 'wotgp')


def native_candidates(root):
    override = os.environ.get('WOTGP_DLL')
    candidates = []
    if override:
        candidates.append(override)
    for mod_root in ('mods', 'res_mods'):
        candidates.append(os.path.join(root, mod_root, 'wotgp', 'native',
                                       'wotgp_x64.dll'))
        candidates.append(os.path.join(root, mod_root, '1.47', 'wotgp',
                                       'native', 'wotgp_x64.dll'))
    candidates.append(os.path.join(root, 'wotgp', 'native', 'wotgp_x64.dll'))
    return candidates


def find_native_dll(root):
    candidates = native_candidates(root)
    for path in candidates:
        if os.path.isfile(path):
            return path
    return candidates[0] if candidates else os.path.join(
        root, 'mods', 'wotgp', 'native', 'wotgp_x64.dll')
