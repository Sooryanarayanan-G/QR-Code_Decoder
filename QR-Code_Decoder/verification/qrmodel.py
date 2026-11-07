"""Reference model for the CS6230 QR decoder (pure Python).
decode(matrix) -> (status, bytes, debug)   status in {'ok','fail'}
"""
import re, os, sys

def _load_tables():
    bsv_dir = os.environ.get('QR_BSV') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bsv')
    src = open(os.path.join(bsv_dir, 'QRTables.bsv')).read()
    bp = {}
    for m in re.finditer(r"8'd(\d+): p = BlockParams \{ ecLen: (\d+), n1: (\d+), d1: (\d+), n2: (\d+), nb: (\d+), totalData: (\d+), total: (\d+) \}", src):
        k, e, n1, d1, n2, nb, td, tot = map(int, m.groups())
        bp[(k >> 2, k & 3)] = dict(e=e, n1=n1, d1=d1, n2=n2, nb=nb, D=td, total=tot)
    t = re.search(r"Integer t\[32\] = \{([^}]*)\}", src).group(1)
    fmt = [int(x) for x in t.split(',')]
    al = {}
    for m in re.finditer(r"(\d+): begin n = \d+; p = 56'h[0-9a-f]+; end\s+// \[([^\]]*)\]", src):
        al[int(m.group(1))] = [int(x) for x in m.group(2).split(',') if x.strip()]
    return bp, fmt, al
BP, FMT, ALIGN = _load_tables()

# ---- GF(256) ----
EXP = [0] * 512; LOG = [0] * 256
x = 1
for i in range(255):
    EXP[i] = x; LOG[x] = i
    x <<= 1
    if x & 0x100: x ^= 0x11D
for i in range(255, 512): EXP[i] = EXP[i - 255]
def gmul(a, b): return 0 if a == 0 or b == 0 else EXP[LOG[a] + LOG[b]]
def ginv(a): return 0 if a == 0 else EXP[255 - LOG[a]]

# ---- layout ----
def func_map(v):
    N = 17 + 4 * v
    f = [[False] * N for _ in range(N)]
    def box(r0, r1, c0, c1):
        for r in range(r0, r1 + 1):
            for c in range(c0, c1 + 1):
                if 0 <= r < N and 0 <= c < N: f[r][c] = True
    box(0, 8, 0, 8); box(0, 8, N - 8, N - 1); box(N - 8, N - 1, 0, 8)
    for i in range(N): f[6][i] = True; f[i][6] = True
    if v >= 2:
        p = ALIGN[v]
        for i, r in enumerate(p):
            for j, c in enumerate(p):
                if (i == 0 and j == 0) or (i == 0 and j == len(p) - 1) or (i == len(p) - 1 and j == 0): continue
                box(r - 2, r + 2, c - 2, c + 2)
    if v >= 7:
        box(0, 5, N - 11, N - 9); box(N - 11, N - 9, 0, 5)
    return f

def fmt_pos(N):
    a, b = [], []
    for i in range(15):
        if i <= 5: a.append((i, 8)); b.append((8, N - 1 - i))
        elif i == 6: a.append((7, 8)); b.append((8, N - 7))
        elif i == 7: a.append((8, 8)); b.append((8, N - 8))
        elif i == 8: a.append((8, 7)); b.append((N - 7, 8))
        else: a.append((8, 14 - i)); b.append((N - 15 + i, 8))
    return a, b

def mask_fn(m, r, c):
    return [(r + c) % 2 == 0, r % 2 == 0, c % 3 == 0, (r + c) % 3 == 0,
            (r // 2 + c // 3) % 2 == 0, (r * c) % 2 + (r * c) % 3 == 0,
            ((r * c) % 2 + (r * c) % 3) % 2 == 0, (((r + c) % 2) + (r * c) % 3) % 2 == 0][m]

def popc(x): return bin(x).count('1')

def read_format(M, N):
    a, b = fmt_pos(N)
    def val(pos): return sum(M[r][c] << i for i, (r, c) in enumerate(pos))
    best = []
    for pos in (a, b):
        v = val(pos)
        d, k = min((popc(v ^ cw), k) for k, cw in enumerate(FMT))
        best.append((d, k))
    d, k = best[0] if best[0][0] <= best[1][0] else best[1]
    if d > 3: return None
    # FMT index k: data bits d4..d0 = k (level<<3 | mask)
    return k >> 3, k & 7

def data_order(v):
    N = 17 + 4 * v; f = func_map(v); out = []
    c = N - 1; up = True
    while c > 0:
        if c == 6: c -= 1
        rows = range(N - 1, -1, -1) if up else range(N)
        for r in rows:
            for cc in (c, c - 1):
                if not f[r][cc]: out.append((r, cc))
        up = not up; c -= 2
    return out

def rs_correct(blk, e):
    m = len(blk)
    S = []
    for j in range(e):
        s = 0
        for b in blk: s = gmul(s, EXP[j]) ^ b
        S.append(s)
    if not any(S): return blk, 0
    # Berlekamp-Massey
    lam = [1] + [0] * e; B = [1] + [0] * e; L = 0; k = 1; bb = 1
    for n in range(e):
        d = S[n]
        for i in range(1, L + 1): d ^= gmul(lam[i], S[n - i])
        if d == 0: k += 1; continue
        T = lam[:]
        coef = gmul(d, ginv(bb))
        for i in range(e + 1 - k):
            lam[i + k] ^= gmul(coef, B[i])
        if 2 * L <= n:
            L = n + 1 - L; B = T; bb = d; k = 1
        else: k += 1
    if L > e // 2: return None, L
    pos = [p for p in range(m) if sum(gmul(lam[i], EXP[(255 - p * i % 255) % 255]) for i in range(0)) == 0 and _ev(lam, p) == 0]
    if len(pos) != L: return None, L
    # Omega
    om = [0] * e
    for i in range(e):
        for j in range(i + 1):
            om[i] ^= gmul(S[j], lam[i - j])
    out = blk[:]
    for p in pos:
        xi = EXP[(255 - p) % 255]  # X^-1 = alpha^-p
        num = 0
        for i in range(e): num ^= gmul(om[i], EXP[(i * (255 - p)) % 255])
        den = 0
        for i in range(1, e + 1, 2): den ^= gmul(lam[i], EXP[((i - 1) * (255 - p)) % 255])
        if den == 0: return None, L
        y = gmul(gmul(EXP[p], num), ginv(den))
        out[m - 1 - p] ^= y
    # verify
    for j in range(e):
        s = 0
        for b in out: s = gmul(s, EXP[j]) ^ b
        if s: return None, L
    return out, L

def _ev(lam, p):
    s = 0
    for i, c in enumerate(lam): s ^= gmul(c, EXP[(i * (255 - p)) % 255])
    return s

def parse_payload(data, v):
    bits = ''.join(f'{b:08b}' for b in data); i = 0; out = []
    cw = lambda w: w[0 if v <= 9 else 1 if v <= 26 else 2]
    AL = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:"
    while len(bits) - i >= 4:
        mode = bits[i:i + 4]; i += 4
        if mode == '0000': break
        if mode == '0001': w = cw((10, 12, 14))
        elif mode == '0010': w = cw((9, 11, 13))
        elif mode == '0100': w = cw((8, 16, 16))
        else: return None
        if len(bits) - i < w: return None
        n = int(bits[i:i + w], 2); i += w
        if mode == '0001':
            while n > 0:
                g = min(n, 3); nb = {3: 10, 2: 7, 1: 4}[g]
                if len(bits) - i < nb: return None
                val = int(bits[i:i + nb], 2); i += nb
                if val >= 10 ** g: return None
                out += [ord(ch) for ch in str(val).zfill(g)]; n -= g
        elif mode == '0010':
            while n > 0:
                g = min(n, 2); nb = 11 if g == 2 else 6
                if len(bits) - i < nb: return None
                val = int(bits[i:i + nb], 2); i += nb
                if g == 2:
                    if val >= 45 * 45: return None
                    out += [ord(AL[val // 45]), ord(AL[val % 45])]
                else:
                    if val >= 45: return None
                    out.append(ord(AL[val]))
                n -= g
        else:
            for _ in range(n):
                if len(bits) - i < 8: return None
                out.append(int(bits[i:i + 8], 2)); i += 8
    return out

def decode(M, N):
    dbg = {}
    if N < 21 or N > 177 or (N - 17) % 4: return 'fail', [], dbg
    v = (N - 17) // 4
    f = read_format(M, N)
    if f is None: return 'fail', [], dbg
    lvl, mk = f; dbg['fmt'] = f
    p = BP[(v, lvl)]
    order = data_order(v)
    bits = [M[r][c] ^ (1 if mask_fn(mk, r, c) else 0) for r, c in order]
    cws = [int(''.join(map(str, bits[8 * i:8 * i + 8])), 2) for i in range(p['total'])]
    n = p['nb']; blocks = []
    for b in range(n):
        d = p['d1'] + (1 if b >= p['n1'] else 0)
        blk = []
        for i in range(d):
            k = i * n + b if i < p['d1'] else p['d1'] * n + (b - p['n1'])
            blk.append(cws[k])
        for j in range(p['e']): blk.append(cws[p['D'] + j * n + b])
        blocks.append(blk)
    data = []
    for blk in blocks:
        c, L = rs_correct(blk, p['e'])
        if c is None: return 'fail', [], dbg
        data += c[:len(c) - p['e']]
    out = parse_payload(data, v)
    if out is None: return 'fail', [], dbg
    return 'ok', out, dbg
