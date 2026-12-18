#!/usr/bin/env python3
"""Find which CRC a Mac puts on its ThunderboltIP frames.

Load the module with `rx_raw=1 crc_debug=20`, let the Mac send a few frames (it sends ARP and mDNS on its own), then:
    sudo dmesg | python3 tools/identify-frame-crc.py
It reassembles the raw packets into frames (PDF 1 starts a frame, PDF 2 ends it; the last 4 bytes are the CRC) and tests
common CRC-32 variants over the header plus data and over the data alone. Apple M5 / macOS 26 matched CRC-32C, LE.
"""
import re
import sys
import zlib


def crc32c(data, init=0xFFFFFFFF, xorout=0xFFFFFFFF):
    crc = init
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0x82F63B78 if crc & 1 else 0)
    return crc ^ xorout


def crc32_msb(data, init=0xFFFFFFFF, xorout=0xFFFFFFFF):
    crc = init
    for byte in data:
        crc ^= byte << 24
        for _ in range(8):
            crc = ((crc << 1) ^ 0x04C11DB7) & 0xFFFFFFFF if crc & 0x80000000 else (crc << 1) & 0xFFFFFFFF
    return crc ^ xorout


VARIANTS = {
    "CRC-32 (zlib)": lambda d: zlib.crc32(d) & 0xFFFFFFFF,
    "CRC-32C": crc32c,
    "CRC-32C, no final xor": lambda d: crc32c(d, xorout=0),
    "CRC-32/BZIP2": crc32_msb,
    "CRC-32/MPEG-2": lambda d: crc32_msb(d, xorout=0),
}


def frames(lines):
    packets, current = [], None
    for line in lines:
        head = re.search(r"raw frame: flags=\S+ eof=(\S+) sof=\S+ size=(\d+)", line)
        if head:
            current = {"pdf": int(head[1], 16), "size": int(head[2]), "data": b""}
            packets.append(current)
            continue
        hexline = re.search(r"tbnet raw: [0-9a-f]{8}: ((?:[0-9a-f]{2} ?)+)", line)
        if hexline and current is not None:
            current["data"] += bytes.fromhex(hexline[1].replace(" ", ""))
    out, buf = [], None
    for p in packets:
        data = p["data"][: p["size"]]
        if len(data) < p["size"]:
            buf = None
        elif p["pdf"] == 1:
            buf = data
        elif p["pdf"] == 2:
            out.append((buf or b"") + data)
            buf = None
    return out


def main():
    found = frames(sys.stdin.read().splitlines())
    if not found:
        sys.exit("No raw frames found: load the module with rx_raw=1 crc_debug=20 and pipe dmesg in.")
    for frame in found:
        body, tail = frame[:-4], frame[-4:]
        want = {int.from_bytes(tail, "little"): "little-endian", int.from_bytes(tail, "big"): "big-endian"}
        hits = [f"{name} over {cover}, {want[fn(data)]}" for cover, data in (("header+data", body), ("data only", body[12:]))
                for name, fn in VARIANTS.items() if fn(data) in want]
        print(f"{len(frame):5d} bytes  crc {tail.hex()}  ->  {'; '.join(hits) or 'no match'}")


if __name__ == "__main__":
    main()
