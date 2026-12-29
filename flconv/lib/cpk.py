"""Reads the database out of the CPK files of the game (stock Football Life 2027 has no loose Player.bin): download/data*.cpk -> common/etc/pesdb/*"""
import glob
import os
import struct


def _utf(buf):
    d = bytearray(buf)
    if d[:4] != b'@UTF':   # CRI's XOR obfuscation
        m = 0x655f
        for i in range(len(d)):
            d[i] ^= m & 0xff
            m = m * 0x4115 & 0xffffffff
    if d[:4] != b'@UTF':
        raise ValueError('not a CPK table')
    b = bytes(d[8:8 + struct.unpack('>I', d[4:8])[0]])
    rows_off, str_off, _, _, ncol, rowlen, nrow = struct.unpack('>IIIIHHI', b[:24])

    def text(o):
        return b[str_off + o:b.index(b'\0', str_off + o)].decode('utf-8', 'replace')

    fmt = {0: 'B', 1: 'b', 2: 'H', 3: 'h', 4: 'I', 5: 'i', 6: 'Q', 7: 'q', 8: 'f', 10: 'I', 11: 'II'}

    def val(t, p):
        f = '>' + fmt[t]
        v = struct.unpack_from(f, b, p)
        return (text(v[0]) if t == 10 else v[0]), struct.calcsize(f)

    cols, p = [], 24
    for _ in range(ncol):
        flag = b[p]
        name = text(struct.unpack_from('>I', b, p + 1)[0])
        p += 5
        kind, t, const = flag & 0xf0, flag & 0x0f, None
        if kind in (0x30, 0x70):
            const, n = val(t, p)
            p += n
        cols.append((name, kind, t, const))
    out = []
    for r in range(nrow):
        q, row = rows_off + r * rowlen, {}
        for name, kind, t, const in cols:
            if kind == 0x50:
                row[name], n = val(t, q)
                q += n
            else:
                row[name] = const
        out.append(row)
    return out


def _table(f, off):
    f.seek(off)
    head = f.read(16)
    return _utf(f.read(struct.unpack('<Q', head[8:16])[0]))


def pesdb(game):
    """{file name: bytes} of common/etc/pesdb; the CPKs in the order of their names, a later update replaces an earlier file
    (shortcut: the order of DpFileList.bin is not read, the official data_s* names sort in update order)"""
    out = {}
    for path in sorted(glob.glob(os.path.join(glob.escape(game), 'download', 'data*.cpk'))):
        with open(path, 'rb') as f:
            try:
                head = _table(f, 0)[0]
                base = min(head['TocOffset'], head.get('ContentOffset') or head['TocOffset'])
                rows = _table(f, head['TocOffset'])
            except (ValueError, KeyError, IndexError, struct.error):
                continue   # an empty placeholder CPK
            for r in rows:
                if not (r['DirName'] or '').lower().endswith('common/etc/pesdb'):
                    continue
                if r['FileSize'] != r['ExtractSize']:
                    raise ValueError('%s in %s is compressed: unpack it with a CPK tool' % (r['FileName'], os.path.basename(path)))
                f.seek(base + r['FileOffset'])
                out[os.path.basename(r['FileName'])] = f.read(r['FileSize'])
    return out
