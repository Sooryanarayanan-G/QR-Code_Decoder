"""Independent-ish QR symbol builder for exotic payloads (multi-segment, malformed, empty)."""
import random
from qrmodel import *

def rs_encode(data, e):
    g = [1]
    for i in range(e):
        ng = [0] * (len(g) + 1)
        for k, c in enumerate(g):
            ng[k] ^= c
            ng[k + 1] ^= gmul(c, EXP[i])
        g = ng
    rem = list(data) + [0] * e
    for i in range(len(data)):
        c = rem[i]
        if c:
            for k in range(1, e + 1): rem[i + k] ^= gmul(g[k], c)
    return rem[len(data):]

def bits_of(val, w): return format(val, '0%db' % w)

def cw_width(v, mode):
    i = 0 if v <= 9 else 1 if v <= 26 else 2
    return {'N': (10, 12, 14), 'A': (9, 11, 13), 'B': (8, 16, 16)}[mode][i]

def seg_bits(v, mode, text):
    AL = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:"
    s = {'N': '0001', 'A': '0010', 'B': '0100'}[mode] + bits_of(len(text), cw_width(v, mode))
    if mode == 'N':
        for i in range(0, len(text), 3):
            g = text[i:i + 3]; s += bits_of(int(g), {3: 10, 2: 7, 1: 4}[len(g)])
    elif mode == 'A':
        for i in range(0, len(text), 2):
            g = text[i:i + 2]
            s += bits_of(45 * AL.index(g[0]) + AL.index(g[1]), 11) if len(g) == 2 else bits_of(AL.index(g), 6)
    else:
        for ch in text: s += bits_of(ch if isinstance(ch, int) else ord(ch), 8)
    return s

def pad_to(bitstr, D, terminate=True):
    s = bitstr
    if terminate: s += '0000'[:max(0, min(4, D * 8 - len(s)))]
    s += '0' * (-len(s) % 8)
    data = [int(s[i:i + 8], 2) for i in range(0, len(s), 8)]
    pads = [0xEC, 0x11]; k = 0
    while len(data) < D: data.append(pads[k % 2]); k += 1
    return data[:D]

def build(v, lvlname, mask, bitstr, terminate=True, fmt_data=None):
    lvl = {'L': 1, 'M': 0, 'Q': 3, 'H': 2}[lvlname]
    p = BP[(v, lvl)]; N = 17 + 4 * v
    data = pad_to(bitstr, p['D'], terminate)
    n = p['nb']; blocks = []; pos = 0
    for b in range(n):
        d = p['d1'] + (1 if b >= p['n1'] else 0)
        blk = data[pos:pos + d]; pos += d
        blocks.append((blk, rs_encode(blk, p['e'])))
    cws = [0] * p['total']
    for b, (dat, chk) in enumerate(blocks):
        for i, x in enumerate(dat):
            k = i * n + b if i < p['d1'] else p['d1'] * n + (b - p['n1'])
            cws[k] = x
        for j, x in enumerate(chk): cws[p['D'] + j * n + b] = x
    M = [[0] * N for _ in range(N)]
    order = data_order(v)
    bits = ''.join(format(x, '08b') for x in cws)
    for i, (r, c) in enumerate(order):
        bit = int(bits[i]) if i < len(bits) else 0
        M[r][c] = bit ^ (1 if mask_fn(mask, r, c) else 0)
    fd = (lvl << 3) | mask if fmt_data is None else fmt_data
    fv = FMT[fd]
    a, bpos = fmt_pos(N)
    for i in range(15):
        M[a[i][0]][a[i][1]] = (fv >> i) & 1
        M[bpos[i][0]][bpos[i][1]] = (fv >> i) & 1
    return M, cws, p
