#!/usr/bin/env python3
"""Validate the .mtmod container, bytecode headers, resources and optional DLL."""
import argparse
import hashlib
import json
import struct
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

REQUIRED = {
    'meta.xml',
    'res/scripts/client/gui/mods/mod_wsplrt_wotgp.pyc',
    'res/scripts/client/wsplrt_wotgp/runtime.pyc',
    'res/scripts/client/wsplrt_wotgp/input.pyc',
    'res/system/fonts/wotgp/settings.font',
    'res/system/fonts/wotgp/settings.dds',
    'res/system/fonts/wotgp/LICENSE-DejaVu.txt',
    'res/gui/maps/wotgp/panel.dds',
    'res/gui/maps/wotgp/selection.dds',
}


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def check_dll(path):
    data = path.read_bytes()
    if data[:2] != b'MZ':
        raise ValueError('native DLL has no MZ header')
    pe = struct.unpack_from('<I', data, 0x3C)[0]
    if data[pe:pe + 4] != b'PE\0\0':
        raise ValueError('native DLL has no PE header')
    machine = struct.unpack_from('<H', data, pe + 4)[0]
    magic = struct.unpack_from('<H', data, pe + 24)[0]
    if machine != 0x8664 or magic != 0x20B:
        raise ValueError('native DLL is not x64 PE32+')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package', type=Path)
    parser.add_argument('--manifest', type=Path)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding='utf-8')) if args.manifest else {}
    if args.manifest:
        abi = manifest.get('native_abi')
        if (manifest.get('schema') != 2 or isinstance(abi, bool) or
                not isinstance(abi, int) or abi < 1):
            raise ValueError('manifest schema/native ABI is invalid')
    expected_magic = bytes.fromhex(manifest.get('python_magic', '03f30d0a'))
    with zipfile.ZipFile(str(args.package)) as package:
        names = set(package.namelist())
        missing = REQUIRED - names
        if missing:
            raise ValueError('missing package entries: %s' % sorted(missing))
        for info in package.infolist():
            name = info.filename
            if (name.startswith('/') or '\\' in name or
                    '..' in Path(name).parts):
                raise ValueError('unsafe package path: ' + name)
            if info.compress_type != zipfile.ZIP_STORED:
                raise ValueError('package entry is compressed: ' + name)
            if name.endswith(('.py', '.exe', '.pkg', '.dll', '.pyd')):
                raise ValueError('forbidden package payload: ' + name)
            if name.endswith('.pyc') and package.read(name)[:4] != expected_magic:
                raise ValueError('wrong Python 2.7 magic: ' + name)
        for name in ('res/system/fonts/wotgp/settings.dds',
                     'res/gui/maps/wotgp/panel.dds',
                     'res/gui/maps/wotgp/selection.dds'):
            if package.read(name)[:4] != b'DDS ':
                raise ValueError('invalid DDS: ' + name)
        meta = ET.fromstring(package.read('meta.xml'))
        if meta.findtext('id') != 'wsplrt.wotgp':
            raise ValueError('wrong meta.xml id')
        if meta.findtext('version') != manifest.get('version', meta.findtext('version')):
            raise ValueError('version mismatch')
        runtime = package.read('res/scripts/client/wsplrt_wotgp/runtime.pyc')
        if b'BigWorld' not in runtime:
            raise ValueError('runtime bytecode failed sanity check')
    default_path = args.package.parent / 'settings.default.json'
    default = json.loads(default_path.read_text(encoding='utf-8'))
    if default.get('enabled') is not False:
        raise ValueError('default settings must be fail-closed')
    if manifest.get('package_sha256') != sha256(args.package):
        raise ValueError('package SHA-256 mismatch')
    dll = args.package.parent / 'wotgp_x64.dll'
    if manifest.get('native_dll_sha256') and not dll.exists():
        raise ValueError('manifest is bound to a native DLL, but the DLL is missing')
    if dll.exists():
        check_dll(dll)
        if manifest.get('native_dll_sha256') != sha256(dll):
            raise ValueError('native DLL SHA-256 mismatch')
    print('[PASS] release: %s files, Python magic %s, SHA-256 %s' %
          (len(names), expected_magic.hex(), sha256(args.package)))
    print('[PASS] default input is disabled; no EXE/PKG/DLL/PYD inside .mtmod')
    if dll.exists():
        print('[PASS] external native DLL is x64 PE32+')


if __name__ == '__main__':
    main()
