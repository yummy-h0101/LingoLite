"""Bounded reader for unencrypted MDX 2.x text dictionaries (raw/zlib blocks).

The binary layout is an interchange format; this implementation uses only the
Python standard library. LZO, encrypted indexes and media resources are unsupported.
"""
import struct
import xml.etree.ElementTree as ET
import zlib

LIMIT = 256 * 1024**2


def exact(file, length):
    if length > LIMIT:
        raise ValueError("MDX 数据块过大。")
    value = file.read(length)
    if len(value) != length:
        raise ValueError("MDX 文件不完整。")
    return value


def number(file, width=8):
    return int.from_bytes(exact(file, width), "big")


def unpack_block(value, expected=None):
    if len(value) < 8:
        raise ValueError("MDX 压缩块不完整。")
    kind, checksum = value[:4], int.from_bytes(value[4:8], "big")
    if kind == b"\0\0\0\0":
        raw = value[8:]
    elif kind == b"\x02\0\0\0":
        decoder = zlib.decompressobj()
        raw = decoder.decompress(value[8:], LIMIT+1)
        if len(raw) > LIMIT or not decoder.eof:
            raise ValueError("MDX 解压数据过大或不完整。")
    else:
        raise ValueError("当前不支持此 MDX 压缩类型（如旧版 LZO）。可导入 StarDict 格式。")
    if zlib.adler32(raw) != checksum or (expected is not None and len(raw) != expected):
        raise ValueError("MDX 数据校验失败。")
    return raw


def entries(path):
    from io import BytesIO
    with open(path, "rb") as file:
        header = exact(file, number(file, 4))
        if int.from_bytes(exact(file, 4), "little") != zlib.adler32(header):
            raise ValueError("MDX 文件头校验失败。")
        meta = ET.fromstring(header.decode("utf-16").rstrip("\0")).attrib
        version = float(meta.get("GeneratedByEngineVersion", "0"))
        if not 2 <= version < 3:
            raise ValueError("当前支持 MDX 2.x；旧版词库可转为 StarDict 后导入。")
        if meta.get("Encrypted", "No") not in {"No", "0"}:
            raise ValueError("该 MDX 使用加密或受保护的索引，当前无法直接导入；可使用可读取的 StarDict / MDX 2.x 词库。")
        encoding = meta.get("Encoding", "UTF-8")
        if encoding.upper() in {"GBK", "GB2312"}:
            encoding = "GB18030"
        utf16 = encoding.upper().replace("-", "") == "UTF16"
        raw_counts = exact(file, 40)
        if number(file, 4) != zlib.adler32(raw_counts):
            raise ValueError("MDX 索引校验失败。")
        blocks, total, info_size, packed_info_size, all_keys_size = struct.unpack(">5Q", raw_counts)
        if total > 3000000 or blocks > 3000000:
            raise ValueError("MDX 索引条目数量过大。")
        info = BytesIO(unpack_block(exact(file, packed_info_size), info_size))
        keys, key_bytes = [], 0
        for _ in range(blocks):
            block_count = number(info)
            for _ in range(2):
                length = number(info, 2)
                exact(info, (length+1) * (2 if utf16 else 1))
            packed, original = number(info), number(info)
            key_bytes += packed
            key_data = unpack_block(exact(file, packed), original)
            cursor = 0
            for _ in range(block_count):
                if cursor + 8 > len(key_data):
                    raise ValueError("MDX 词头索引不完整。")
                offset = int.from_bytes(key_data[cursor:cursor+8], "big")
                start = cursor = cursor + 8
                step = 2 if utf16 else 1
                while cursor + step <= len(key_data) and key_data[cursor:cursor+step] != b"\0" * step:
                    cursor += step
                if cursor + step > len(key_data):
                    raise ValueError("MDX 词头缺少结束标记。")
                word = key_data[start:cursor].decode(encoding)
                keys.append((offset, word))
                cursor += step
        if len(keys) != total or key_bytes != all_keys_size:
            raise ValueError("MDX 索引数量不匹配。")
        if keys and (keys[0][0] != 0 or any(left[0] > right[0] for left, right in zip(keys, keys[1:]))):
            raise ValueError("MDX 词条顺序不正确。")
        record_blocks, record_count, record_info_size, total_record_size = [number(file) for _ in range(4)]
        if record_count != total or record_blocks > 3000000 or record_info_size != record_blocks * 16:
            raise ValueError("MDX 正文索引不匹配。")
        sizes = [(number(file), number(file)) for _ in range(record_blocks)]
        if sum(pair[0] for pair in sizes) != total_record_size:
            raise ValueError("MDX 正文大小不匹配。")
        # A record may span blocks. Keep only unread data instead of the entire dictionary.
        buffer, base, current = bytearray(), 0, 0
        for packed, original in sizes:
            buffer.extend(unpack_block(exact(file, packed), original))
            while current + 1 < len(keys) and keys[current+1][0] <= base + len(buffer):
                begin, word = keys[current]
                end = keys[current+1][0]
                if begin < base or end < begin:
                    raise ValueError("MDX 词条偏移错误。")
                yield word, bytes(buffer[begin-base:end-base]).decode(encoding).rstrip("\0")
                current += 1
            if current < len(keys):
                consumed = keys[current][0] - base
                if consumed > 0:
                    del buffer[:consumed]
                    base += consumed
            if len(buffer) > LIMIT:
                raise ValueError("MDX 单条内容过大。")
        if current < len(keys):
            begin, word = keys[current]
            if current != len(keys)-1 or begin < base or begin-base > len(buffer):
                raise ValueError("MDX 词条内容不完整。")
            yield word, bytes(buffer[begin-base:]).decode(encoding).rstrip("\0")
