"""Small original public-sample dictionaries in real file formats; no publisher data."""
import struct
import zlib


def stardict(path, entries, html=True):
    data, index = bytearray(), bytearray()
    for word, value in sorted(entries.items()):
        raw = value.encode("utf-8")
        index.extend(word.encode() + b"\0" + struct.pack(">II", len(data), len(raw)))
        data.extend(raw)
    path.with_suffix(".idx").write_bytes(index)
    path.with_suffix(".dict").write_bytes(data)
    path.write_text("StarDict's dict ifo file\nversion=2.4.2\nbookname=Public sample\nwordcount=" + str(len(entries)) +
                    "\nidxfilesize=" + str(len(index)) + "\nsametypesequence=" + ("h" if html else "m") + "\n", encoding="utf-8")
    return path


def mdx(path, entries, chunk_size=None):
    def q(*values):
        return struct.pack(">" + "Q" * len(values), *values)
    def block(raw):
        return b"\x02\0\0\0" + struct.pack(">I", zlib.adler32(raw)) + zlib.compress(raw)
    items = sorted(entries.items())
    records, keys = bytearray(), bytearray()
    for word, value in items:
        keys.extend(q(len(records)) + word.encode() + b"\0")
        records.extend(value.encode() + b"\0")
    first, last = items[0][0].encode(), items[-1][0].encode()
    kb = block(keys)
    chunks = [records[i:i+chunk_size] for i in range(0, len(records), chunk_size)] if chunk_size else [records]
    packed_records = [block(chunk) for chunk in chunks]
    info = q(len(items)) + struct.pack(">H", len(first)) + first + b"\0" + struct.pack(">H", len(last)) + last + b"\0" + q(len(kb), len(keys))
    ib = block(info)
    header = ('<Dictionary GeneratedByEngineVersion="2.0" RequiredEngineVersion="2.0" Encoding="UTF-8" Encrypted="No" Title="Public sample" Description="Original test fixture"/>\0').encode("utf-16")
    numbers = q(1, len(items), len(info), len(ib), len(kb))
    content = struct.pack(">I", len(header)) + header + struct.pack("<I", zlib.adler32(header))
    content += numbers + struct.pack(">I", zlib.adler32(numbers)) + ib + kb
    content += q(len(chunks), len(items), 16 * len(chunks), sum(map(len, packed_records)))
    content += b"".join(q(len(packed), len(raw)) for packed, raw in zip(packed_records, chunks)) + b"".join(packed_records)
    path.write_bytes(content)
    return path
