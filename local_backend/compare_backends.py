#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright 2026 Johannes Dahl
"""Check the local backend against the library one (upstream/binary_backend.py) on a driver.

Needs pefile and capstone (the binary-analysis toolset in a bread_ladder session). Compares the function lists, and decodes every function the
exception table (.pdata) names, from its start to its end, with both decoders, instruction
by instruction. Instructions the local decoder does not know are counted, not errors: the
extractor stops at them on either backend's output as Unsupported. Exits 1 on any
difference.

Usage: compare_backends.py PanelDriver.sys
"""
import os
import sys

here = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [here, os.path.join(here, "..", "upstream")]  # also under python3 -I
sys.dont_write_bytecode = True
from binary_backend import Imm, Mem, Reg, Unsupported, open_image  # noqa: E402

MASK = {1: 0xFF, 2: 0xFFFF, 4: 0xFFFFFFFF, 8: 0xFFFFFFFFFFFFFFFF}


def norm(ins):
    """An Ins as a tuple, immediates masked to the width of the operand they go with."""
    w = next((a.w for a in ins.args if not isinstance(a, Imm)), 8)
    out = []
    for a in ins.args:
        if isinstance(a, Reg):
            out.append(("reg", a.n, a.w, a.hi))
        elif isinstance(a, Mem):
            out.append(("mem", a.base, a.index, a.scale if a.index is not None else 1,
                        a.disp & MASK[8], a.w))
        else:
            out.append(("imm", a.v & MASK[w]))
    return ins.op, ins.cc, ins.end, tuple(out)


def show(ins):
    return f"{ins.op}{'' if ins.cc is None else ins.cc} {norm(ins)[3]}"


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__.strip().splitlines()[-1])
    data = open(sys.argv[1], "rb").read()
    limg, ldec = open_image(data, "local")
    img, dec = open_image(data, "lib")
    bad = 0
    if limg.functions() != img.functions():
        print("function lists differ")
        bad += 1
    ranges = sorted({(e.struct.BeginAddress, e.struct.EndAddress)
                     for e in img.pe.DIRECTORY_ENTRY_EXCEPTION
                     if e.struct.BeginAddress in set(img.functions())})
    same = local_only = lib_only = neither = 0
    unknown = {}
    for begin, end in ranges:
        if limg.read(begin, end - begin) != img.read(begin, end - begin):
            print(f"{begin:#x}: bytes read differ")
            bad += 1
        addr = begin
        while addr < end:
            try:
                b = dec.decode(addr)
            except Unsupported:
                b = None
            try:
                a = ldec.decode(addr)
            except (Unsupported, IndexError):
                a = None
            if a and b:
                if norm(a) == norm(b):
                    same += 1
                else:
                    bad += 1
                    print(f"{addr:#x}: local {show(a)} | lib {show(b)}")
            elif b:
                lib_only += 1
                unknown[b.op] = unknown.get(b.op, 0) + 1
            elif a:
                local_only += 1
                print(f"{addr:#x}: only local decodes it: {show(a)}")
            else:
                neither += 1
                break  # data or padding: the rest of the range is not code we can follow
            addr = (b or a).end
    print(f"{len(ranges)} functions; {same} instructions the same, {bad} differences; "
          f"{lib_only} only the library decodes, {local_only} only local, {neither} neither")
    if unknown:
        print("only the library: " + ", ".join(f"{k} {v}" for k, v in sorted(unknown.items())))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
