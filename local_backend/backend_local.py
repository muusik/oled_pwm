# SPDX-License-Identifier: MIT
# Copyright 2026 Johannes Dahl
"""The local backend of upstream/binary_backend.py: a small PE reader and x86_64_decode.py,
no libraries. The package installs both next to extract_panel_prop.py, which uses them where
pefile and capstone are not installed; compare_backends.py checks them against those."""
import struct

from binary_backend import Unsupported
from x86_64_decode import Decoder


def open_image(data):
    pe = PE(data)
    return pe, Decoder(pe.read)


class PE:
    def __init__(self, data):
        self.d = data
        if data[:2] != b"MZ":
            raise Unsupported("not a PE file")
        pe = struct.unpack_from("<I", data, 0x3C)[0]
        if data[pe:pe + 4] != b"PE\0\0":
            raise Unsupported("not a PE file")
        machine, nsec = struct.unpack_from("<HH", data, pe + 4)
        if machine != 0x8664:
            raise Unsupported("not an x86-64 driver")
        optsz = struct.unpack_from("<H", data, pe + 20)[0]
        opt = pe + 24
        if struct.unpack_from("<H", data, opt)[0] != 0x20B:
            raise Unsupported("not a PE32+ file")
        self.base = struct.unpack_from("<Q", data, opt + 24)[0]
        self.dirs = [struct.unpack_from("<II", data, opt + 112 + 8 * i) for i in range(16)]
        self.secs = []
        for i in range(nsec):
            o = opt + optsz + 40 * i
            name, vsz, va, rsz, rptr, _, _, _, _, chars = struct.unpack_from("<8sIIIIIIHHI", data, o)
            self.secs.append((name.rstrip(b"\0").decode("latin-1"), va, max(vsz, rsz), rptr, rsz, chars))

    def read(self, rva, n):
        for _, va, size, rptr, rsz, _ in self.secs:
            if va <= rva < va + size:
                o = rva - va
                b = self.d[rptr + o:rptr + min(o + n, rsz)] if o < rsz else b""
                return b + bytes(n - len(b))
        raise Unsupported(f"RVA {rva:#x} outside the image")

    def functions(self):
        """Start RVAs of the functions in the exception table, in executable sections."""
        rva, size = self.dirs[3]
        starts = set()
        for i in range(0, size - size % 12, 12):
            begin, end, _ = struct.unpack_from("<III", self.read(rva + i, 12))
            if any(va <= begin < va + sz and chars & 0x20000000
                   for _, va, sz, _, _, chars in self.secs):
                starts.add(begin)
        return sorted(starts)
