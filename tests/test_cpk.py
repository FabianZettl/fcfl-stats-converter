"""the database is read out of CPK files (a later one wins) and set up in the game folder once, without touching what is there   python3 tests/test_cpk.py"""
import glob
import os
import struct
import sys
import tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'flconv'))
sys.path.insert(0, os.path.join(HERE, '..', 'flconv', 'lib'))
import server  # noqa: E402


def utf(cols, rows):
    """a CRI @UTF table: cols = [(name, type 'Q' | 's')]"""
    strings = bytearray()

    def s(t):
        o = len(strings)
        strings.extend(t.encode() + b'\0')
        return o

    head = b''.join(struct.pack('>BI', 0x50 | (7 if t == 'Q' else 10), s(n)) for n, t in cols)
    body = b''.join(struct.pack('>Q', r[n]) if t == 'Q' else struct.pack('>I', s(r[n])) for r in rows for n, t in cols)
    rows_off = 24 + len(head)
    str_off = rows_off + len(body)
    t = struct.pack('>IIIIHHI', rows_off, str_off, str_off + len(strings), 0, len(cols), len(body) // len(rows), len(rows)) + head + body + bytes(strings)
    return b'@UTF' + struct.pack('>I', len(t)) + t


def cpk_file(path, files):
    def chunk(tag, t):
        return tag + struct.pack('<IQ', 255, len(t)) + t

    def build(toc_off):
        head = chunk(b'CPK ', utf([('TocOffset', 'Q'), ('ContentOffset', 'Q')], [dict(TocOffset=toc_off, ContentOffset=data_off)]))
        rows, at = [], 0
        for n, b in files.items():
            rows.append(dict(DirName='common/etc/pesdb', FileName=n, FileSize=len(b), ExtractSize=len(b), FileOffset=data_off + at - min(toc_off, data_off)))
            at += len(b)
        return head, chunk(b'TOC ', utf([('DirName', 's'), ('FileName', 's'), ('FileSize', 'Q'), ('ExtractSize', 'Q'), ('FileOffset', 'Q')], rows))

    data_off, toc_off = 2048, 4096
    head, toc = build(toc_off)
    blob = head.ljust(data_off, b'\0') + b''.join(files.values()).ljust(toc_off - data_off, b'\0') + toc
    open(path, 'wb').write(blob)


game = tempfile.mkdtemp()
os.makedirs(os.path.join(game, 'download'))
os.makedirs(os.path.join(game, 'SiderAddons', 'livecpk'))
ini = os.path.join(game, 'SiderAddons', 'sider.ini')
old = '[sider]\r\n;cpk.root = ".\\livecpk\\off"\r\ncpk.root = ".\\livecpk\\other"\r\n'
open(ini, 'w', newline='').write(old)
cpk_file(os.path.join(game, 'download', 'data_s2627.cpk'), {'Player.bin': b'old', 'Team.bin': b'teams'})
cpk_file(os.path.join(game, 'download', 'data_s26271.cpk'), {'Player.bin': b'new'})
open(os.path.join(game, 'download', 'data_empty.cpk'), 'wb').write(b'\0' * 64)

assert server.is_game(game) and not server.is_game(os.path.join(game, 'download'))
assert server.game_db(game) == (None, 'ask') and open(ini, newline='').read() == old   # nothing without the OK
db, why = server.game_db(game, True)
assert why == '' and open(os.path.join(db, 'Player.bin'), 'rb').read() == b'new' and open(os.path.join(db, 'Team.bin'), 'rb').read() == b'teams'
text = open(ini, newline='').read()
assert text == old.replace('cpk.root = ".\\livecpk\\other"', 'cpk.root = ".\\livecpk\\FCFL-Database"\r\ncpk.root = ".\\livecpk\\other"')
assert len(glob.glob(ini + '.bak-fcfl-*')) == 1
open(os.path.join(db, 'Player.bin'), 'wb').write(b'converted')
assert server.game_db(game) == (db, '') and open(ini, newline='').read() == text and open(os.path.join(db, 'Player.bin'), 'rb').read() == b'converted'
print('ok')
