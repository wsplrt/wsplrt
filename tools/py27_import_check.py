# -*- coding: utf-8 -*-
"""Import the exact packaged PYC files with Python 2.7, without starting init."""
from __future__ import print_function

import os
import shutil
import sys
import tempfile
import zipfile


def main():
    if len(sys.argv) != 2:
        raise SystemExit('usage: py27_import_check.py PACKAGE.mtmod')
    temporary = tempfile.mkdtemp(prefix='wotgp-import-')
    try:
        with zipfile.ZipFile(sys.argv[1], 'r') as package:
            package.extractall(temporary)
        client = os.path.join(temporary, 'res', 'scripts', 'client')
        entry_directory = os.path.join(client, 'gui', 'mods')
        sys.path.insert(0, client)
        sys.path.insert(0, entry_directory)
        import mod_wsplrt_wotgp
        if not callable(mod_wsplrt_wotgp.init) or not callable(mod_wsplrt_wotgp.fini):
            raise RuntimeError('entry init/fini are not callable')
        for name in ('config', 'constants', 'input', 'mapping', 'native',
                     'panel', 'paths', 'runtime'):
            __import__('wsplrt_wotgp.' + name)
        print('[PASS] Python 2.7 imported entry and 8 packaged client modules')
        print('[PASS] init/fini were not called; no DLL or synthetic input was used')
    finally:
        shutil.rmtree(temporary)


if __name__ == '__main__':
    main()
