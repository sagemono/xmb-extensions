"""Compiles the parts of src/ (NAME.c + NAME_stub.S) to plain machine code that can be added to a module.

usage: scancode.py [name...]     after every change in src/: compiles (all) parts again and writes blobs/NAME.json

The files in blobs/ are there so that nobody needs the compiler (powerpc64-linux-gnu-gcc) to install. One counts only
while it belongs to the sources as they are; otherwise the part is compiled.
"""
import glob
import hashlib
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMPILER = 'powerpc64-linux-gnu-'
MACHINE = ['-m64', '-mbig-endian', '-mabi=elfv2', '-mcpu=cell']
# No library, no data segment, no table of contents (TOC): the code runs at any address inside Sony's module
C_OPTIONS = ['-mno-altivec', '-msoft-float', '-Os', '-ffreestanding', '-fno-builtin',
             '-fno-tree-loop-distribute-patterns', '-fno-stack-protector', '-fno-asynchronous-unwind-tables', '-fno-pic',
             '-fcf-protection=none', '-Wall', '-Werror']


def source_hash(name):
    """of everything that the code of a part is made from"""
    files = [*sorted(glob.glob(ROOT + '/src/*.h')), f'{ROOT}/src/{name}.c', f'{ROOT}/src/{name}_stub.S']
    content = b''
    for path in files:
        if os.path.exists(path):
            with open(path, 'rb') as f:
                content += f.read().replace(b'\r\n', b'\n')
    return hashlib.sha256(content).hexdigest()


def load(name):
    """returns (machine code, {label: offset in it})"""
    path = f'{ROOT}/blobs/{name}.json'
    if not os.environ.get('XMB_CFLAGS') and os.path.exists(path):
        with open(path) as f:
            stored = json.load(f)
        if stored['source'] == source_hash(name):
            return bytes.fromhex(stored['code']), stored['names']
    return build(name)


def build(name):
    """compiles a part. XMB_CFLAGS in the environment: more options for the C compiler"""
    def tool(program, *arguments):
        return subprocess.run([COMPILER + program, *arguments], check=True, capture_output=program != 'gcc', text=True).stdout

    source = f'{ROOT}/src/{name}'
    extra = os.environ.get('XMB_CFLAGS', '').split()
    with tempfile.TemporaryDirectory() as folder:
        tool('gcc', *MACHINE, *C_OPTIONS, *extra, '-S', source + '.c', '-o', folder + '/code.s')
        tool('gcc', *MACHINE, '-c', folder + '/code.s', '-o', folder + '/code.o')
        tool('gcc', *MACHINE, '-c', source + '_stub.S', '-o', folder + '/stub.o')

        relocations = tool('readelf', '-rW', folder + '/code.o')
        assert 'R_PPC64_TOC' not in relocations and 'R_PPC64_ADDR' not in relocations, relocations

        linked = folder + '/linked'
        tool('ld', '-EB', '-Ttext=0', '-e', 'stub', '-o', linked, folder + '/stub.o', folder + '/code.o')
        tool('objcopy', '-O', 'binary', '-j', '.text', linked, folder + '/code.bin')
        labels = {}
        for line in tool('nm', linked).splitlines():
            address, _, label = line.split()[:3]
            labels[label] = int(address, 16)
        with open(folder + '/code.bin', 'rb') as f:
            code = f.read()
        return code + bytes(-len(code) % 4), labels


def main():
    os.makedirs(ROOT + '/blobs', exist_ok=True)
    parts = sorted(os.path.basename(path).removesuffix('_stub.S') for path in glob.glob(ROOT + '/src/*_stub.S'))
    for name in sys.argv[1:] or parts:
        code, labels = build(name)
        with open(f'{ROOT}/blobs/{name}.json', 'w') as f:
            json.dump({'source': source_hash(name), 'names': labels, 'code': code.hex()}, f, indent=0)
        print(name, len(code), 'bytes')


if __name__ == '__main__':
    main()
