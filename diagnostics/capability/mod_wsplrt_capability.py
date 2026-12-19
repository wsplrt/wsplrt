# -*- coding: utf-8 -*-
"""Non-invasive Python capability report for the identified game client.

The probe never imports the modules it inspects, loads native code, starts a
process, polls a controller, dispatches input, or accesses the network.  Its
only write is mods/configs/wotgp-capability/capability.json inside the game
root.  Absolute paths, sys.path, environment values and account data are
intentionally excluded from the report.
"""
from __future__ import print_function

import json
import os
import sys


PROBE_ID = 'wsplrt.capability'
PROBE_VERSION = '0.1.0'
REPORT_RELATIVE_PATH = 'mods/configs/wotgp-capability/capability.json'
MODULE_NAMES = (
    '_ctypes', 'ctypes', '_socket', 'socket', '_subprocess', 'subprocess',
    'msvcrt', 'nt', 'mmap', '_struct', 'struct', 'win32api', 'pythoncom',
    '_winreg',
)
FILE_CANDIDATES = (
    ('python27.dll',),
    ('win64', 'python27.dll'),
    ('win64', '_ctypes.pyd'),
    ('DLLs', '_ctypes.pyd'),
    ('win64', 'DLLs', '_ctypes.pyd'),
    ('scripts', 'common', 'Lib', '_ctypes.pyd'),
    ('scripts', 'common', 'DLLs', '_ctypes.pyd'),
    ('res', 'scripts', 'common', 'Lib', '_ctypes.pyd'),
)

try:
    TEXT_TYPE = unicode
except NameError:
    TEXT_TYPE = str


def _text(value):
    if isinstance(value, TEXT_TYPE):
        return value
    if isinstance(value, bytes):
        return value.decode('utf-8', 'replace')
    return TEXT_TYPE(value)


def _hex_bytes(value):
    return ''.join('%02x' % byte for byte in bytearray(value))


def _error_type(exc):
    return exc.__class__.__name__


def _find_game_root(start=None):
    current = os.path.abspath(start or os.getcwd())
    for _ in range(6):
        if (os.path.isfile(os.path.join(current, 'version.xml')) and
                os.path.isfile(os.path.join(current, 'win64', 'Tanki.exe'))):
            return current
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    return None


def _sys_capabilities(sys_module=None, imp_module=None):
    sys_module = sys_module or sys
    result = {
        'version': _text(sys_module.version),
        'hexversion': hex(sys_module.hexversion),
        'platform': _text(sys_module.platform),
        'byteorder': _text(getattr(sys_module, 'byteorder', 'unknown')),
        'maxint': str(getattr(sys_module, 'maxint',
                              getattr(sys_module, 'maxsize', 'unknown'))),
        'magic': 'unavailable',
    }
    if imp_module is not None:
        try:
            result['magic'] = _hex_bytes(imp_module.get_magic())
        except Exception as exc:
            result['magic_error'] = _error_type(exc)
    return result


def _module_capability(imp_module, name):
    result = {
        'loaded': name in sys.modules,
        'found': False,
        'origin': 'missing',
        'suffix': '',
    }
    try:
        handle, _pathname, description = imp_module.find_module(name)
        try:
            suffix, _mode, kind = description
            origins = {
                imp_module.PY_SOURCE: 'source',
                imp_module.PY_COMPILED: 'bytecode',
                imp_module.C_EXTENSION: 'extension',
                imp_module.PKG_DIRECTORY: 'package',
                imp_module.PY_BUILTIN: 'builtin',
            }
            result['found'] = True
            result['origin'] = origins.get(kind, 'unknown')
            result['suffix'] = _text(suffix)
        finally:
            if handle is not None:
                try:
                    handle.close()
                except Exception:
                    pass
    except ImportError:
        pass
    except Exception as exc:
        # Do not report exception text: finder errors can contain absolute paths.
        result['origin'] = 'error:' + _error_type(exc)
    return result


def _os_capabilities(os_module=None):
    os_module = os_module or os
    return {
        'name': _text(getattr(os_module, 'name', 'unknown')),
        'spawnv_present': hasattr(os_module, 'spawnv'),
        'P_NOWAIT_present': hasattr(os_module, 'P_NOWAIT'),
        'system_present': hasattr(os_module, 'system'),
        'popen_present': hasattr(os_module, 'popen'),
        'note': 'presence only; none of these process APIs was called',
    }


def _filesystem_capabilities(root):
    result = {'root_found': root is not None, 'candidates': {}}
    if root is None:
        return result
    for parts in FILE_CANDIDATES:
        relative = '/'.join(parts)
        result['candidates'][relative] = os.path.isfile(
            os.path.join(root, *parts))
    result['note'] = 'filesystem only; VFS/PKG contents were not inspected'
    return result


def collect_report(imp_module=None):
    if imp_module is None:
        try:
            import imp as imp_module
        except Exception as exc:
            imp_module = None
            import_error = _error_type(exc)
        else:
            import_error = ''
    else:
        import_error = ''

    root = _find_game_root()
    report = {
        'schema': 1,
        'id': PROBE_ID,
        'version': PROBE_VERSION,
        'sys': _sys_capabilities(imp_module=imp_module),
        'os': _os_capabilities(),
        'modules': {},
        'filesystem': _filesystem_capabilities(root),
        'design': {
            'target_modules_imported': False,
            'native_code_loaded': False,
            'process_started': False,
            'controller_polled': False,
            'input_dispatched': False,
            'network_used': False,
            'absolute_paths_included': False,
        },
        'design_note': 'Code-structure declarations; offline import-guard tests are separate evidence, not runtime measurements.',
        'notes': (
            'Module discovery uses imp.find_module without executing modules.',
            'Bytecode magic compatibility does not prove Python C ABI compatibility.',
            'A missing filesystem candidate does not prove absence inside VFS/PKG.',
        ),
    }
    if imp_module is None:
        report['modules_error'] = import_error
    else:
        for name in MODULE_NAMES:
            report['modules'][name] = _module_capability(imp_module, name)
    return report, root


def write_report(report, root):
    data = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True)
    if isinstance(data, TEXT_TYPE):
        data = data.encode('utf-8')
    data += b'\n'
    if root is not None:
        destination = os.path.join(root, *REPORT_RELATIVE_PATH.split('/'))
        directory = os.path.dirname(destination)
        if not os.path.isdir(directory):
            os.makedirs(directory)
        with open(destination, 'wb') as handle:
            handle.write(data)
        print('WOTGP_CAPABILITY report=' + REPORT_RELATIVE_PATH)
        return REPORT_RELATIVE_PATH
    print('WOTGP_CAPABILITY_JSON ' + data.decode('utf-8'))
    return None


def init():
    try:
        report, root = collect_report()
        try:
            write_report(report, root)
        except Exception as exc:
            # Fallback avoids leaking absolute paths from filesystem errors.
            print('WOTGP_CAPABILITY report_write_error=' + _error_type(exc))
            print('WOTGP_CAPABILITY_JSON ' + json.dumps(
                report, ensure_ascii=False, sort_keys=True))
    except Exception as exc:
        # Never propagate a diagnostic failure into the game's mod loader.
        print('WOTGP_CAPABILITY contained_error=' + _error_type(exc))


def fini():
    return None
