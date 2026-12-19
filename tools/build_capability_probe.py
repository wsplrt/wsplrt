#!/usr/bin/env python3
"""Build the separate non-invasive client capability probe deterministically."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile


ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / 'diagnostics' / 'capability'
ENTRY = 'res/scripts/client/gui/mods/mod_wsplrt_capability.pyc'
VERSION = '0.1.0'

IMPORT_CHECK = r'''
from __future__ import print_function
import imp, json, os, shutil, sys, tempfile, zipfile
temporary = tempfile.mkdtemp(prefix='wotgp-capability-import-')
original_cwd = os.getcwd()
try:
    with zipfile.ZipFile(sys.argv[1], 'r') as package:
        names = package.namelist()
        assert len(names) == 2, names
        assert not [name for name in names if name.lower().endswith(
            ('.dll', '.pyd', '.exe', '.so'))], names
        package.extractall(temporary)
    entry_directory = os.path.join(
        temporary, 'res', 'scripts', 'client', 'gui', 'mods')
    sys.path.insert(0, entry_directory)
    import mod_wsplrt_capability as probe
    assert callable(probe.init) and callable(probe.fini)
    print('[PASS] capability PYC imported; no native files')

    game_root = os.path.join(temporary, 'game')
    os.makedirs(os.path.join(game_root, 'win64'))
    for path in (os.path.join(game_root, 'version.xml'),
                 os.path.join(game_root, 'win64', 'Tanki.exe')):
        with open(path, 'wb') as handle:
            handle.write(b'')
    try:
        import builtins
    except ImportError:
        import __builtin__ as builtins
    original_import = builtins.__import__
    original_find_module = imp.find_module
    def guarded_import(name, *args, **kwargs):
        if name.split('.')[0] in probe.MODULE_NAMES:
            raise AssertionError('target module imported: ' + name)
        return original_import(name, *args, **kwargs)
    def simulated_find_module(name, *args):
        if name in ('_ctypes', '_socket', '_subprocess'):
            raise ImportError('simulated missing native module')
        return original_find_module(name, *args)
    builtins.__import__ = guarded_import
    imp.find_module = simulated_find_module
    os.chdir(game_root)
    try:
        probe.init()
        probe.fini()
    finally:
        builtins.__import__ = original_import
        imp.find_module = original_find_module
        os.chdir(original_cwd)

    report_path = os.path.join(
        game_root, *probe.REPORT_RELATIVE_PATH.split('/'))
    with open(report_path, 'rb') as handle:
        raw = handle.read()
    assert game_root not in raw.decode('utf-8')
    report = json.loads(raw.decode('utf-8'))
    for name in ('_ctypes', '_socket', '_subprocess'):
        assert report['modules'][name]['origin'] == 'missing', name
    for key in ('target_modules_imported', 'native_code_loaded',
                'process_started', 'controller_polled', 'input_dispatched',
                'network_used'):
        assert not report['design'][key], key
    print('[PASS] packaged full init/fini; import guard; sanitized report')
finally:
    os.chdir(original_cwd)
    shutil.rmtree(temporary)
'''


def sha256(path):
    digest = hashlib.sha256()
    with open(str(path), 'rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def zip_info(name):
    info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_STORED
    info.external_attr = 0o100644 << 16
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python27', default='python2.7')
    parser.add_argument('--output', type=Path, default=ROOT / 'dist')
    args = parser.parse_args()
    python27 = (str(Path(args.python27).resolve())
                if os.path.sep in args.python27 else args.python27)

    release = ROOT / 'build' / 'capability-probe'
    bytecode = release / 'bytecode'
    if release.exists():
        shutil.rmtree(str(release))
    bytecode.mkdir(parents=True)
    args.output.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env['PYTHONHASHSEED'] = '0'
    subprocess.run([python27, str(ROOT / 'tools' / 'py27_compile.py'),
                    str(SOURCE), str(bytecode)], check=True, env=env)

    meta = ET.Element('root')
    for key, value in (
            ('id', 'wsplrt.capability'),
            ('name', 'WOTGP non-invasive capability probe'),
            ('description', 'No native loading, controller polling, input dispatch, process launch or network'),
            ('version', VERSION)):
        ET.SubElement(meta, key).text = value
    ET.indent(meta)
    entries = {
        'meta.xml': ET.tostring(meta, encoding='utf-8', xml_declaration=True),
        ENTRY: (bytecode / 'mod_wsplrt_capability.pyc').read_bytes(),
    }

    package_path = args.output / ('wsplrt-capability_%s.mtmod' % VERSION)
    with zipfile.ZipFile(str(package_path), 'w') as package:
        for name in sorted(entries):
            package.writestr(zip_info(name), entries[name])
    with zipfile.ZipFile(str(package_path), 'r') as package:
        assert package.namelist() == sorted(entries)
        assert package.read(ENTRY) == entries[ENTRY]

    manifest = {
        'schema': 1,
        'id': 'wsplrt.capability',
        'version': VERSION,
        'package': package_path.name,
        'package_sha256': sha256(package_path),
        'python': '2.7',
        'python_magic': entries[ENTRY][:4].hex(),
        'entry': ENTRY,
        'files': [
            {'path': name, 'sha256': hashlib.sha256(data).hexdigest(),
             'size': len(data)}
            for name, data in sorted(entries.items())
        ],
        'design_limits': {
            'native_code_loaded': False,
            'controller_polled': False,
            'input_dispatched': False,
            'process_started': False,
            'network_used': False,
            'main_wotgp_package_included': False,
        },
        'verification': 'offline tests only; not Windows/client acceptance',
    }
    manifest_path = args.output / ('wsplrt-capability_%s-manifest.json' % VERSION)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2,
                                       sort_keys=True) + '\n', encoding='utf-8')
    subprocess.run([python27, '-c', IMPORT_CHECK, str(package_path)],
                   check=True, env=env)
    print('Built:', package_path)
    print('Manifest:', manifest_path)
    print('Package SHA-256:', manifest['package_sha256'])
    print('Manifest SHA-256:', sha256(manifest_path))


if __name__ == '__main__':
    main()
