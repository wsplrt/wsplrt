# -*- coding: utf-8 -*-
"""Deterministic Python 2.7 bytecode compiler for the WOTGP package.

Usage: python2.7 tools/py27_compile.py SOURCE_DIR OUTPUT_DIR
"""
from __future__ import print_function

import imp
import marshal
import os
import struct
import sys
import types


def repack_filename(code, filename):
    constants = []
    for value in code.co_consts:
        if isinstance(value, types.CodeType):
            value = repack_filename(value, filename)
        constants.append(value)
    return types.CodeType(
        code.co_argcount, code.co_nlocals, code.co_stacksize, code.co_flags,
        code.co_code, tuple(constants), code.co_names, code.co_varnames,
        filename, code.co_name, code.co_firstlineno, code.co_lnotab,
        code.co_freevars, code.co_cellvars)


def main():
    if len(sys.argv) != 3:
        raise SystemExit('usage: py27_compile.py SOURCE_DIR OUTPUT_DIR')
    source_root = os.path.abspath(sys.argv[1])
    output_root = os.path.abspath(sys.argv[2])
    if not os.path.isdir(output_root):
        os.makedirs(output_root)
    compiled = []
    for directory, dirnames, filenames in os.walk(source_root):
        dirnames[:] = sorted(name for name in dirnames if name != '__pycache__')
        for name in sorted(filenames):
            if not name.endswith('.py'):
                continue
            path = os.path.join(directory, name)
            relative = os.path.relpath(path, source_root).replace(os.sep, '/')
            if '/' not in relative and name.startswith('mod_'):
                arcname = 'res/scripts/client/gui/mods/' + relative
            else:
                arcname = 'res/scripts/client/' + relative
            output = os.path.join(output_root, relative[:-3] + '.pyc')
            parent = os.path.dirname(output)
            if not os.path.isdir(parent):
                os.makedirs(parent)
            with open(path, 'rb') as handle:
                source = handle.read()
            code = compile(source, arcname, 'exec')
            code = repack_filename(code, arcname)
            data = imp.get_magic() + struct.pack('<I', 0) + marshal.dumps(code)
            with open(output, 'wb') as handle:
                handle.write(data)
            # Validate the exact bytes that will be packaged.
            with open(output, 'rb') as handle:
                packaged = handle.read()
            if packaged[:4] != imp.get_magic():
                raise RuntimeError('magic mismatch: ' + relative)
            marshal.loads(packaged[8:])
            compiled.append((arcname[:-3] + '.pyc', output))
    for arcname, path in sorted(compiled):
        print('%s -> %s' % (arcname, path))
    print('Python %s; magic %s; compiled %s files' % (
        sys.version.split()[0], imp.get_magic().encode('hex'), len(compiled)))


if __name__ == '__main__':
    main()
