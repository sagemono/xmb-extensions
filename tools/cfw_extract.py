#!/usr/bin/env python3
"""Takes single dev_flash files out of a firmware file (PS3UPDAT.PUP). Needs scetool.

usage: cfw_extract.py PUP OUTDIR PATH-END...     copies the files whose path ends like this, and lists all in files.txt
"""
import io
import os
import struct
import sys
import tarfile
import zlib
from concurrent.futures import ThreadPoolExecutor

import sce

PUP_MAGIC = b'SCEUF'
UPDATE_PACKAGES = 0x300  # id of the entry that holds the packages
MAX_ENTRIES = 26
TAR_MAGIC_AT = 257
ZLIB_STARTS = (b'\x78\xda', b'\x78\x9c', b'\x78\x01')


def find_tar(data):
    """the archive inside a decrypted package: it may come after small info sections and be zlib packed"""
    at = data.find(b'ustar')
    if at >= TAR_MAGIC_AT:
        return data[at - TAR_MAGIC_AT:]
    for start in ZLIB_STARTS:
        at = data.find(start)
        while 0 <= at < 0x1000:
            try:
                return find_tar(zlib.decompressobj().decompress(data[at:]))
            except zlib.error:
                at = data.find(start, at + 1)
    return None


def read_packages(pup):
    """[(name, content)] of the encrypted dev_flash packages"""
    with open(pup, 'rb') as f:
        header = f.read(0x400)
        if header[:5] != PUP_MAGIC:
            raise ValueError('this is not a PS3 firmware file (PS3UPDAT.PUP)')
        count = min(struct.unpack_from('>Q', header, 24)[0], MAX_ENTRIES)
        for i in range(count):
            number, offset, size = struct.unpack_from('>QQQ', header, 0x30 + 32 * i)
            if number == UPDATE_PACKAGES:
                break
        else:
            raise ValueError('the firmware file has no update packages')
        f.seek(offset)
        archive = tarfile.open(fileobj=io.BytesIO(f.read(size)))
    return [(member.name, archive.extractfile(member).read()) for member in archive.getmembers()
            if member.isfile() and 'dev_flash' in member.name]


def extract(pup, wanted):
    """wanted(path) says which files to return. Gives ({path: content}, [all paths], [(package, why it could not be read)])"""
    def unpack(package):
        """(package, error, [(path, content or None)])"""
        name, content = package
        try:
            archive = find_tar(sce.decrypt(content))
        except OSError as error:
            return name, str(error), []
        if archive is None:
            return name, 'holds no files', []
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            return name, None, [(member.name, tar.extractfile(member).read() if wanted(member.name) else None)
                                for member in tar if member.isfile()]

    with ThreadPoolExecutor(6) as pool:
        packages = list(pool.map(unpack, read_packages(pup)))
    files = [file for _, _, content in packages for file in content]
    return ({path: data for path, data in files if data is not None},
            sorted(path for path, _ in files),
            [(name, error) for name, error, _ in packages if error])


def main():
    pup, out, endings = sys.argv[1], sys.argv[2], tuple(sys.argv[3:])
    files, paths, unread = extract(pup, lambda path: path.endswith(endings))
    os.makedirs(out, exist_ok=True)
    for path, data in files.items():
        with open(os.path.join(out, os.path.basename(path)), 'wb') as f:
            f.write(data)
        print(path, len(data))
    with open(out + '/files.txt', 'w') as f:
        f.write('\n'.join(paths))
    print(len(paths), 'files listed; not unpacked:', unread[:5], len(unread))


if __name__ == '__main__':
    main()
