#!/usr/bin/env python3
"""Build a deterministic, uncompressed Lesta .mtmod alpha package."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parent.parent


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def version():
    text = (ROOT / 'client' / 'wsplrt_wotgp' / '__init__.py').read_text(encoding='utf-8')
    return re.search(r"VERSION = '([^']+)'", text).group(1)


def native_abi():
    text = (ROOT / 'client' / 'wsplrt_wotgp' / 'constants.py').read_text(encoding='utf-8')
    match = re.search(r'^NATIVE_ABI = (\d+)$', text, re.MULTILINE)
    if not match:
        raise ValueError('NATIVE_ABI is missing from constants.py')
    return int(match.group(1))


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
    python27 = str(Path(args.python27).resolve()) if os.path.sep in args.python27 else args.python27
    release = ROOT / 'build' / 'release'
    bytecode = release / 'bytecode'
    if release.exists():
        shutil.rmtree(str(release))
    bytecode.mkdir(parents=True)
    args.output.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env['PYTHONHASHSEED'] = '0'
    subprocess.run([python27, str(ROOT / 'tools' / 'py27_compile.py'),
                    str(ROOT / 'client'), str(bytecode)], check=True, env=env)

    ver = version()
    package_path = args.output / ('wsplrt.wotgp_%s.mtmod' % ver)
    meta = ET.Element('root')
    for key, value in [('id', 'wsplrt.wotgp'), ('name', 'WOTGP Xbox controller alpha'),
                       ('description', 'Manual XInput controller bridge for Lesta RU 1.47; untested alpha'),
                       ('version', ver)]:
        ET.SubElement(meta, key).text = value
    ET.indent(meta)
    meta_bytes = ET.tostring(meta, encoding='utf-8', xml_declaration=True)
    entries = {'meta.xml': meta_bytes}
    for path in sorted(bytecode.rglob('*.pyc')):
        relative = path.relative_to(bytecode).as_posix()
        if '/' not in relative and relative.startswith('mod_'):
            arcname = 'res/scripts/client/gui/mods/' + relative
        else:
            arcname = 'res/scripts/client/' + relative
        entries[arcname] = path.read_bytes()
    for path in sorted((ROOT / 'resources').rglob('*')):
        if path.is_file():
            entries['res/' + path.relative_to(ROOT / 'resources').as_posix()] = path.read_bytes()
    with zipfile.ZipFile(str(package_path), 'w') as package:
        for name in sorted(entries):
            package.writestr(zip_info(name), entries[name])
    shutil.copy2(str(ROOT / 'config' / 'settings.default.json'),
                 str(args.output / 'settings.default.json'))

    magic = entries['res/scripts/client/wsplrt_wotgp/runtime.pyc'][:4].hex()
    manifest = {
        'schema': 2,
        'id': 'wsplrt.wotgp',
        'native_abi': native_abi(),
        'version': ver,
        'package': package_path.name,
        'package_sha256': sha256(package_path),
        'python': '2.7',
        'python_magic': magic,
        'entry': 'res/scripts/client/gui/mods/mod_wsplrt_wotgp.pyc',
        'files': [{'path': name, 'sha256': hashlib.sha256(data).hexdigest(),
                   'size': len(data)} for name, data in sorted(entries.items())],
    }
    dll = args.output / 'wotgp_x64.dll'
    if dll.exists():
        manifest['native_dll'] = dll.name
        manifest['native_dll_sha256'] = sha256(dll)
    manifest_path = args.output / ('wsplrt.wotgp_%s-manifest.json' % ver)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2,
                                       sort_keys=True) + '\n', encoding='utf-8')
    subprocess.run([sys.executable, str(ROOT / 'tools' / 'check_release.py'),
                    str(package_path), '--manifest', str(manifest_path)], check=True)
    subprocess.run([python27, str(ROOT / 'tools' / 'py27_import_check.py'),
                    str(package_path)], check=True, env=env)
    print('Built:', package_path)
    print('Manifest:', manifest_path)
    if not dll.exists():
        print('NOTE: offline test package only. Build wotgp_x64.dll into dist and rerun '
              'this release before installation; Install-Wotgp.ps1 refuses an unbound DLL.')


if __name__ == '__main__':
    main()
