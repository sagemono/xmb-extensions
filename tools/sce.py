"""Decrypts and signs PS3 modules with scetool.

scetool is looked for in $SCETOOL (the program) and $SCETOOL_DIR (the folder that holds data/keys), then on the PATH and
in ~/ps3-toolchains/scetool.
"""
import os
import shutil
import subprocess
import sys
import tempfile

HOME = os.path.expanduser('~/ps3-toolchains/scetool')

# The same ids and flags as Sony's xmb_plugin and explore_plugin.
# Key revision 0A is the newest with a usable signing key (Sony's own files use 1C)
SIGN_OPTIONS = [
    '--category=SELF',
    '--compress-data=TRUE',
    '--skip-sections=FALSE',
    '--self-add-shdrs=FALSE',
    '--key-revision=0A',
    '--program-auth-id=1070000052000001',
    '--program-vender-id=01000002',
    '--program-type=APP',
    '--self-app-version=0004009300000000',
    '--self-fw-version=0000000000000000',
    '--self-ctrl-flags=4000000000000000000000000000000000000000000000000000000000000000',
    '--self-cap-flags=00000000000000000000000000000000000000000000007B0000000100020000',
    '--encrypt',
]


def find():
    """returns (the program, the folder with its keys)"""
    program = os.environ.get('SCETOOL') or shutil.which('scetool')
    if not program:
        program = next((p for p in (HOME + '/src/scetool', HOME + '/scetool') if os.path.isfile(p)), None)
    if not program:
        sys.exit('scetool was not found. Put its full path into the environment variable SCETOOL.')
    program = os.path.abspath(program)

    folders = [d for d in (os.environ.get('SCETOOL_DIR'), os.path.dirname(program), HOME + '/PS3', HOME) if d]
    for folder in folders:
        if os.path.isfile(folder + '/data/keys'):
            return program, os.path.abspath(folder)
    sys.exit('scetool has no keys: no file data/keys in ' + ' or '.join(folders)
             + '. Put the folder that has it into the environment variable SCETOOL_DIR.')


def run(data, options, purpose):
    program, folder = find()
    with tempfile.TemporaryDirectory() as temporary:
        source = os.path.join(temporary, 'in')
        result = os.path.join(temporary, 'out')
        with open(source, 'wb') as f:
            f.write(data)
        process = subprocess.run([program, *options, source, result], cwd=folder, capture_output=True, text=True,
                                 errors='replace')
        if not os.path.isfile(result) or not os.path.getsize(result):
            message = (process.stdout + process.stderr).strip()[-400:]
            raise OSError(f'scetool could not {purpose}: {message}')
        with open(result, 'rb') as f:
            return f.read()


def decrypt(data):
    return run(data, ['--decrypt'], 'decrypt the file (are the 4.93 keys in data/keys?)')


def sign(module):
    """returns the signed module; it is decrypted again and has to come out identical"""
    signed = run(module, SIGN_OPTIONS, 'sign the module')
    if decrypt(signed) != module:
        raise OSError('the signed module does not decrypt back to the same file')
    return signed
