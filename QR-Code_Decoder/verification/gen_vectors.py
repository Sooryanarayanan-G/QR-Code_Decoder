#!/usr/bin/env python3
"""gen_vectors.py - the one generator for every test vector the Bluesim benches read.

  gen_vectors.py units  OUTDIR            ROMs for TbUnit: GF multiplier (all 2^16 pairs), masks, function-module map,
                                          format-bit positions
  gen_vectors.py required OUTROOT [SEED]  the spec 5.3 test list -> OUTROOT/required_NN/tests.hex (+ tests.log),
                                          plus OUTROOT/coverage.txt (how many tests hit each version/level/mask/mode/...)
  gen_vectors.py format OUTDIR IDX [STEP] one 120-symbol chunk of the exhaustive format-information test (all 2^15
                                          values written into BOTH copies of format bits); `format-count [STEP]` prints
                                          how many chunks there are
  (the symbol corpus has its own script: make_tests.py)

WHO DECIDES THE EXPECTED RESULT
  * the C++ decoder (./decoder, the team's reference model) is run on every symbol whose message is printable ASCII
    (the decoder prints text) and its answer is the expected value;
  * independently, every symbol here is BUILT from a known message, so a symbol that was built to decode must also decode
    to exactly that message in the C++ decoder (else the generator stops: either the builder or the C++ decoder is wrong),
    and a symbol that was built to fail must make the C++ decoder fail (if it decodes anyway - Reed-Solomon can silently
    miscorrect a block with t+1 errors - the case is dropped and counted, because a bounded-distance decoder is not
    required to detect it);
  * messages with bytes outside printable ASCII, and bad-side-length cases whose bitmap is a valid symbol, cannot be
    given to the C++ decoder; for those the built message / the spec rule is the expectation.
  The format-information codewords are re-derived here from the BCH generator and checked against QRTables.bsv, and the
  alignment-pattern centres are checked against the standard's table, so a typo in the design's tables is caught.
"""
import os, sys, random, subprocess, collections, concurrent.futures as cf

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from qrmodel import BP, FMT, ALIGN, fmt_pos, func_map, data_order, mask_fn, gmul as _gm    # noqa: E402
from builder import build, seg_bits, cw_width, bits_of                                      # noqa: E402


def kpos(p, b, i, check=False):
    """position in the interleaved codeword stream of byte i (data, or check if check=True) of block b."""
    n = p['nb']
    if check: return p['D'] + i * n + b
    return i * n + b if i < p['d1'] else p['d1'] * n + (b - p['n1'])

CPP = os.path.join(HERE, 'decoder')
STRIDE, RW, EXP0, CHUNK = 2048, 6, 4 + 177 * 6, 120
STALLS = [0, 0, 64, 160, 230]
LV = {'L': 1, 'M': 0, 'Q': 3, 'H': 2}
LVN = ['M', 'L', 'H', 'Q']                       # index = 2-bit level code
AL = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:"
PRINT = [chr(c) for c in range(32, 127)]

STD_ALIGN = {2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34], 7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46],
             10: [6, 28, 50], 11: [6, 30, 54], 12: [6, 32, 58], 13: [6, 34, 62], 14: [6, 26, 46, 66], 15: [6, 26, 48, 70],
             16: [6, 26, 50, 74], 17: [6, 30, 54, 78], 18: [6, 30, 56, 82], 19: [6, 30, 58, 86], 20: [6, 34, 62, 90],
             21: [6, 28, 50, 72, 94], 22: [6, 26, 50, 74, 98], 23: [6, 30, 54, 78, 102], 24: [6, 28, 54, 80, 106],
             25: [6, 32, 58, 84, 110], 26: [6, 30, 58, 86, 114], 27: [6, 34, 62, 90, 118], 28: [6, 26, 50, 74, 98, 122],
             29: [6, 30, 54, 78, 102, 126], 30: [6, 26, 52, 78, 104, 130], 31: [6, 30, 56, 82, 108, 134],
             32: [6, 34, 60, 86, 112, 138], 33: [6, 30, 58, 86, 114, 142], 34: [6, 34, 62, 90, 118, 146],
             35: [6, 30, 54, 78, 102, 126, 150], 36: [6, 24, 50, 76, 102, 128, 154], 37: [6, 28, 54, 80, 106, 132, 158],
             38: [6, 32, 58, 84, 110, 136, 162], 39: [6, 26, 54, 82, 110, 138, 166], 40: [6, 30, 58, 86, 114, 142, 170]}
REMAINDER = {**{1: 0}, **{v: 7 for v in range(2, 7)}, **{v: 0 for v in range(7, 14)}, **{v: 3 for v in range(14, 21)},
             **{v: 4 for v in range(21, 28)}, **{v: 3 for v in range(28, 35)}, **{v: 0 for v in range(35, 41)}}


# ---------------------------------------------------------------------------------------------- independent checks
def bch_format(data5):
    """15-bit format codeword of a 5-bit (level<<3 | mask) value: BCH(15,5), generator 10100110111, XOR 101010000010010."""
    g, v = 0b10100110111, data5 << 10
    for i in range(14, 9, -1):
        if (v >> i) & 1:
            v ^= g << (i - 10)
    return ((data5 << 10) | v) ^ 0b101010000010010


def check_tables():
    for k in range(32):
        assert FMT[k] == bch_format(k), f'QRTables.bsv format codeword {k} differs from BCH(15,5): {FMT[k]:015b} vs {bch_format(k):015b}'
    for v in range(2, 41):
        assert ALIGN[v] == STD_ALIGN[v], f'alignment centres of version {v}: table {ALIGN[v]} vs standard {STD_ALIGN[v]}'
    for v in range(1, 41):
        for lv in range(4):
            p = BP[(v, lv)]
            assert p['D'] + p['nb'] * p['e'] == p['total'], (v, lv)
            assert p['n1'] * p['d1'] + (p['nb'] - p['n1']) * (p['d1'] + 1) == p['D'], (v, lv)
            assert len(data_order(v)) == 8 * p['total'] + REMAINDER[v], f'data modules of version {v}'


def dist(a, b):
    return bin(a ^ b).count('1')


# ---------------------------------------------------------------------------------------------- C++ reference
def cpp_run(rows):
    """C++ decoder on a matrix given as strings of 0/1 -> (fail, bytes)."""
    p = subprocess.run([CPP], input='\n'.join(rows) + '\n', capture_output=True, text=True)
    if p.returncode != 0:
        return True, []
    for ln in p.stdout.splitlines():
        if ln.startswith('Decoded message: '):
            return False, list(ln[len('Decoded message: '):].encode('latin-1'))
    return True, []                       # the C++ decoder reports some failures ("Error: ...") and still exits 0


def to_rows(M):
    return [''.join(str(x) for x in r) for r in M]


def pack(N, fail, msg, stall, M):
    w = [0] * STRIDE
    w[0], w[1], w[2], w[3] = N, int(fail), len(msg), stall
    for r, row in enumerate(M):
        for c, x in enumerate(row):
            if x:
                w[4 + r * RW + c // 32] |= 1 << (c % 32)
    for i, b in enumerate(msg):
        w[EXP0 + i // 4] |= b << (8 * (i % 4))
    return w


def write_chunk(d, tests, log):
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, 'tests.hex'), 'w') as f:
        f.write('\n'.join(format(x, '08x') for x in [len(tests)] + [0] * (STRIDE - 1)) + '\n')
        for t in tests:
            f.write('\n'.join(format(x, '08x') for x in t) + '\n')
    with open(os.path.join(d, 'tests.log'), 'w') as f:
        f.write('\n'.join(log) + '\n')


# ---------------------------------------------------------------------------------------------- symbol damage
def damage_bytes(M, v, lvl, per_block, where, rng, hot=None):
    """Flip 1..8 modules in each of `per_block` distinct codeword bytes of every block.
    where: 'any' | 'data' | 'check'.  hot=(block, extra) damages `extra` more bytes in that one block."""
    p = BP[(v, lvl)]; order = data_order(v); M = [r[:] for r in M]
    for b in range(p['nb']):
        d = p['d1'] + (1 if b >= p['n1'] else 0); m = d + p['e']
        cand = {'any': range(m), 'data': range(d), 'check': range(d, m)}[where]
        cnt = per_block + (hot[1] if hot and hot[0] == b else 0)
        for idx in rng.sample(list(cand), min(cnt, len(cand))):
            k = kpos(p, b, idx) if idx < d else kpos(p, b, idx - d, True)
            for bit in rng.sample(range(8), rng.randint(1, 8)):
                r, c = order[8 * k + bit]; M[r][c] ^= 1
    return M


def flip_func(M, v, rng, k):
    M = [r[:] for r in M]; f = func_map(v); N = len(M)
    a, b = fmt_pos(N); skip = set(a + b)
    cells = [(r, c) for r in range(N) for c in range(N) if f[r][c] and (r, c) not in skip]
    for r, c in rng.sample(cells, k):
        M[r][c] ^= 1
    return M


def set_format(M, copy, value):
    M = [r[:] for r in M]; a, b = fmt_pos(len(M))
    for i, (r, c) in enumerate(a if copy == 0 else b):
        M[r][c] = (value >> i) & 1
    return M


def flip_format(M, copy, k, rng):
    M = [r[:] for r in M]; a, b = fmt_pos(len(M))
    for i in rng.sample(range(15), k):
        r, c = (a if copy == 0 else b)[i]; M[r][c] ^= 1
    return M


def wrong(value, k, rng):
    for i in rng.sample(range(15), k):
        value ^= 1 << i
    return value


# ---------------------------------------------------------------------------------------------- payloads
def rtext(rng, mode, n, printable=True):
    if mode == 'N': return ''.join(rng.choice('0123456789') for _ in range(n))
    if mode == 'A': return ''.join(rng.choice(AL) for _ in range(n))
    return ''.join(rng.choice(PRINT) for _ in range(n)) if printable else [rng.randrange(256) for _ in range(n)]


def as_bytes(t):
    return [x if isinstance(x, int) else ord(x) for x in t]


def capacity(v, lvl):
    return BP[(v, lvl)]['D'] * 8


def make_msg(rng, v, lv, kind, lens=(0, 1, 2, 3, 4, 5, 7, 10, 20, 40, 100)):
    """-> (bit string, [(mode, n)...], message bytes) that fits symbol (v, lv); kind N | A | B | M(ulti)."""
    room = capacity(v, LV[lv]) - 4
    nseg = rng.randint(2, 4) if kind == 'M' else 1
    bits, modes, msg = '', [], []
    for _ in range(nseg):
        mode = rng.choice('NAB') if kind == 'M' else kind
        for _try in range(30):
            n = rng.choice(lens)
            t = rtext(rng, mode, n)
            b = seg_bits(v, mode, t)
            if n < (1 << cw_width(v, mode)) and len(bits) + len(b) <= room:
                bits += b; modes.append((mode, n)); msg += as_bytes(t); break
    return bits, modes, msg


# ---------------------------------------------------------------------------------------------- the required suite
class Suite:
    def __init__(self, seed):
        self.rng = random.Random(seed)
        self.items = []                       # dicts: name, N, M, intent('ok'|'fail'|'any'), msg, ascii, tags
        self.cov = collections.Counter()
        self.dropped = collections.Counter()

    def add(self, name, M, intent, msg=None, N=None, ascii_ok=True, **tags):
        self.items.append(dict(name=name, M=M, N=len(M) if N is None else N, intent=intent, msg=msg or [],
                               ascii=ascii_ok and all(32 <= b < 127 for b in (msg or [])), tags=tags))


def build_required(seed):
    S = Suite(seed); rng = S.rng
    combos = [(v, l) for v in range(1, 41) for l in 'LMQH']
    kinds = ['N', 'A', 'B', 'M']

    def sym(v, lv, mk, kind, **kw):
        bits, modes, msg = make_msg(rng, v, lv, kind, **kw)
        M, _, _ = build(v, lv, mk, bits)
        return M, modes, msg

    # 1. every version and level; masks and message modes rotate so every one is hit many times
    for i, (v, lv) in enumerate(combos):
        mk = (i * 3 + v) % 8; kind = kinds[i % 4]
        M, modes, msg = sym(v, lv, mk, kind)
        S.add(f'combo v{v}{lv} m{mk} {kind}', M, 'ok', msg, version=v, level=lv, mask=mk, modes=modes, errs=0, group='combo')
    # 1b. all 8 masks on a small and a large version at every level
    for v in (1, 40):
        for lv in 'LMQH':
            for mk in range(8):
                M, modes, msg = sym(v, lv, mk, 'A')
                S.add(f'mask-sweep v{v}{lv} m{mk}', M, 'ok', msg, version=v, level=lv, mask=mk, modes=modes, errs=0, group='mask')
    # 2. symbols filled to the last bit (byte mode, 0..7 spare bits, terminator truncated or missing)
    for i, (v, lv) in enumerate(combos):
        cw = cw_width(v, 'B'); n = (capacity(v, LV[lv]) - 4 - cw) // 8
        n = min(n, (1 << cw) - 1)
        t = rtext(rng, 'B', n); mk = (i + 5) % 8
        M, _, _ = build(v, lv, mk, seg_bits(v, 'B', t))
        S.add(f'full v{v}{lv} m{mk} {n}B', M, 'ok', as_bytes(t), version=v, level=lv, mask=mk, modes=[('B', n)], errs=0, group='full')
    # 3. exactly floor(e/2) damaged bytes in EVERY block: anywhere / only check bytes / only data bytes
    for i, (v, lv) in enumerate(combos):
        for j, where in enumerate(('any', 'check', 'data')):
            if where == 'data' and i % 2: continue
            mk = (i + j) % 8; M0, modes, msg = sym(v, lv, mk, kinds[(i + j) % 4])
            t = BP[(v, LV[lv])]['e'] // 2
            M = damage_bytes(M0, v, LV[lv], t, where, rng)
            S.add(f'damage {t}/blk {where} v{v}{lv} m{mk}', M, 'ok', msg, version=v, level=lv, mask=mk, modes=modes,
                  errs=t, group='damage-' + where)
    # 4. damaged function modules (finders, timing, alignment, version info, dark module) together with byte damage
    for i, (v, lv) in enumerate(combos):
        if i % 2: continue
        mk = (i + 1) % 8; M0, modes, msg = sym(v, lv, mk, kinds[i % 4])
        t = BP[(v, LV[lv])]['e'] // 2
        M = flip_func(damage_bytes(M0, v, LV[lv], t, 'any', rng), v, rng, rng.randint(5, 40))
        S.add(f'funcdmg+{t}/blk v{v}{lv} m{mk}', M, 'ok', msg, version=v, level=lv, mask=mk, modes=modes, errs=t, group='func-damage')
    # 5. up to 3 wrong bits in one or both copies of the format information (all 16 (a, b) combinations)
    for ka in range(4):
        for kb in range(4):
            for rep in range(8):
                v = rng.choice([1, 2, 6, 7, 10, 20, 27, 40, rng.randint(1, 40)]); lv = rng.choice('LMQH'); mk = rng.randrange(8)
                M0, modes, msg = sym(v, lv, mk, rng.choice(kinds))
                M = flip_format(flip_format(M0, 0, ka, rng), 1, kb, rng)
                S.add(f'fmt errs A={ka} B={kb} v{v}{lv} m{mk}', M, 'ok', msg, version=v, level=lv, mask=mk, modes=modes,
                      fmtA=ka, fmtB=kb, errs=0, group='format')
    # 5b. tie rule: both copies at the same distance from DIFFERENT valid codewords; the first copy must win
    for d in (1, 2, 3):
        for rep in range(6):
            v = rng.choice([1, 3, 8, 15, 30]); lv = rng.choice('LMQH'); mk = rng.randrange(8)
            M0, modes, msg = sym(v, lv, mk, 'A')
            true_k = (LV[lv] << 3) | mk; other = rng.choice([k for k in range(32) if k != true_k])
            for first_true in (True, False):
                a_k, b_k = (true_k, other) if first_true else (other, true_k)
                M = set_format(set_format(M0, 0, wrong(FMT[a_k], d, rng)), 1, wrong(FMT[b_k], d, rng))
                # first copy true -> the symbol decodes; otherwise the decoder reads with the other code: C++ decides
                S.add(f'fmt tie d={d} A={"true" if first_true else "other"} v{v}{lv}', M, 'ok' if first_true else 'any', msg if first_true else None,
                      version=v, level=lv, mask=mk, modes=modes, fmtA=d, fmtB=d, errs=0, group='format-tie')
    # 6. payload modes, short final groups, several segments, empty message, zero-length segment
    for v in (1, 9, 10, 26, 27, 40):                              # count-field width bands: 1-9, 10-26, 27-40
        for n in range(0, 9):
            t = rtext(rng, 'N', n); mk = rng.randrange(8); M, _, _ = build(v, 'M', mk, seg_bits(v, 'N', t))
            S.add(f'numeric len{n} v{v}', M, 'ok', as_bytes(t), version=v, level='M', mask=mk, modes=[('N', n)], errs=0, group='mode-N')
        for n in range(0, 8):
            t = rtext(rng, 'A', n); mk = rng.randrange(8); M, _, _ = build(v, 'Q', mk, seg_bits(v, 'A', t))
            S.add(f'alnum len{n} v{v}', M, 'ok', as_bytes(t), version=v, level='Q', mask=mk, modes=[('A', n)], errs=0, group='mode-A')
        for n in range(0, 6):
            t = rtext(rng, 'B', n); mk = rng.randrange(8); M, _, _ = build(v, 'L', mk, seg_bits(v, 'B', t))
            S.add(f'byte len{n} v{v}', M, 'ok', as_bytes(t), version=v, level='L', mask=mk, modes=[('B', n)], errs=0, group='mode-B')
    for i in range(60):                                           # several segments, random modes and sizes
        v = rng.choice([2, 5, 9, 10, 15, 26, 27, 33, 40]); lv = rng.choice('LMQH'); mk = rng.randrange(8)
        M, modes, msg = sym(v, lv, mk, 'M')
        S.add(f'multi-segment v{v}{lv}', M, 'ok', msg, version=v, level=lv, mask=mk, modes=modes, errs=0, group='multi')
    for v in (1, 2, 7, 10, 27, 40):                               # empty message: no byte, only done
        for lv in 'LMQH':
            mk = rng.randrange(8); M, _, _ = build(v, lv, mk, '')
            S.add(f'empty v{v}{lv}', M, 'ok', [], version=v, level=lv, mask=mk, modes=[], errs=0, group='empty')
    for v in (1, 12):                                             # zero-length segment first, then data
        bits = seg_bits(v, 'B', '') + seg_bits(v, 'N', '42')
        M, _, _ = build(v, 'M', 3, bits)
        S.add(f'zero-length segment then data v{v}', M, 'ok', as_bytes('42'), version=v, level='M', mask=3, modes=[('B', 0), ('N', 2)], errs=0, group='multi')
    for i in range(24):                                           # bytes that are not text (not given to the C++ decoder)
        v = rng.choice([1, 4, 10, 30]); lv = rng.choice('LMQH'); mk = rng.randrange(8)
        t = [0, 255, 0x80, 10, 13] + [rng.randrange(256) for _ in range(rng.randint(0, 12))]
        M, _, _ = build(v, lv, mk, seg_bits(v, 'B', t))
        S.add(f'binary bytes v{v}{lv}', M, 'ok', t, ascii_ok=False, version=v, level=lv, mask=mk, modes=[('B', len(t))], errs=0, group='mode-B')
    # 7. must fail ---------------------------------------------------------------------------------------------
    for i, (v, lv) in enumerate(combos):                          # one damaged byte too many in one block
        mk = (i + 2) % 8; M0, modes, msg = sym(v, lv, mk, kinds[i % 4])
        p = BP[(v, LV[lv])]; t = p['e'] // 2
        blk = rng.randrange(p['nb'])
        M = damage_bytes(M0, v, LV[lv], t, 'any', rng, hot=(blk, 1))
        S.add(f'toomany {t}+1 v{v}{lv} m{mk}', M, 'fail', [], version=v, level=lv, mask=mk, modes=modes, errs=t + 1, group='fail-toomany')
    far = [w for w in range(1 << 15) if min(dist(w, c) for c in FMT) > 3]
    for i in range(48):                                           # format info past repair in BOTH copies
        v = rng.choice([1, 2, 7, 15, 40, rng.randint(1, 40)]); lv = rng.choice('LMQH'); mk = rng.randrange(8)
        M0, modes, msg = sym(v, lv, mk, 'A')
        M = set_format(set_format(M0, 0, rng.choice(far)), 1, rng.choice(far))
        S.add(f'fmt unreadable v{v}{lv}', M, 'fail', [], version=v, level=lv, mask=mk, modes=modes, fmtA=4, fmtB=4, errs=0, group='fail-format')
    bad_n = [0, 1, 2, 16, 17, 18, 19, 20, 22, 23, 24, 25, 26, 28, 100, 175, 176, 178, 181, 200, 255]
    for n in bad_n:                                               # random bitmap with a bad side length
        m = min(n, 177)
        M = [[rng.randrange(2) for _ in range(m)] for _ in range(m)]
        S.add(f'bad side {n}', M, 'fail', [], N=n, ascii_ok=False, version=0, level='-', mask=-1, modes=[], errs=0, group='fail-size')
    for n in (20, 22, 24, 26, 28, 177 + 4):                       # a VALID symbol announced with a wrong side length
        v = 1 if n < 100 else 40
        M, _, _ = build(v, 'M', 2, seg_bits(v, 'A', 'HELLO'))
        S.add(f'valid symbol announced as side {n}', M, 'fail', [], N=n, ascii_ok=False, version=v, level='M', mask=2, modes=[], errs=0, group='fail-size')
    v = 5
    malformed = {
        'unknown mode 0011': '0011' + '0' * 20, 'unknown mode 0111 (ECI)': '0111' + '0' * 20,
        'unknown mode 1000': '1000' + '0' * 20, 'unknown mode 1111': '1111' + '0' * 20,
        'numeric group 1000': '0001' + bits_of(3, cw_width(v, 'N')) + bits_of(1000, 10),
        'numeric 2-digit group 100': '0001' + bits_of(2, cw_width(v, 'N')) + bits_of(100, 7),
        'numeric 1-digit group 10': '0001' + bits_of(1, cw_width(v, 'N')) + bits_of(10, 4),
        'alnum pair 2025': '0010' + bits_of(2, cw_width(v, 'A')) + bits_of(2025, 11),
        'alnum single 45': '0010' + bits_of(1, cw_width(v, 'A')) + bits_of(45, 6),
        'byte count runs past the data': '0100' + bits_of(200, 8) + '1' * 24,
    }
    for name, bits in malformed.items():
        for lv in ('L', 'H'):
            M, _, _ = build(v, lv, 4, bits, terminate=False if 'past' in name else True)
            S.add(f'malformed: {name} ({lv})', M, 'fail', [], version=v, level=lv, mask=4, modes=[], errs=0, group='fail-payload')
    return S


def finish_required(S, outroot):
    """Fix expected values with the C++ decoder, drop what the spec does not promise, write chunks + coverage."""
    cpp_items = [it for it in S.items if it['ascii'] and it['N'] == len(it['M'])]
    with cf.ProcessPoolExecutor() as ex:
        res = list(ex.map(cpp_run, [to_rows(it['M']) for it in cpp_items], chunksize=8))
    ref = {id(it): r for it, r in zip(cpp_items, res)}
    keep, problems = [], []
    for it in S.items:
        r = ref.get(id(it))
        if r is None:                                       # not given to the C++ decoder: built / spec expectation
            keep.append((it, it['intent'] == 'fail', it['msg'])); continue
        fail, out = r
        if it['intent'] == 'ok':
            if fail or out != it['msg']:
                problems.append(f"{it['name']}: built to decode {bytes(it['msg'])[:20]!r} but C++ decoder says "
                                f"{'FAIL' if fail else repr(bytes(out)[:20])}")
                continue
            keep.append((it, False, out))
        elif it['intent'] == 'fail':
            if not fail:
                S.dropped[it['tags']['group']] += 1; continue   # RS miscorrection: not promised to be detected
            keep.append((it, True, []))
        else:                                               # 'any': the C++ decoder decides
            keep.append((it, fail, [] if fail else out))
    if problems:
        print('\n'.join(['PROBLEMS: the builder and the C++ decoder disagree on symbols built to decode:'] + problems[:30]))
        sys.exit(1)
    os.makedirs(outroot, exist_ok=True)
    nch = 0
    for ci in range(0, len(keep), CHUNK):
        part = keep[ci:ci + CHUNK]; tests, log = [], []
        for k, (it, fail, msg) in enumerate(part):
            tests.append(pack(it['N'], fail, msg, STALLS[(ci + k) % len(STALLS)], it['M']))
            log.append(f'{k} {it["name"].replace(" ", "_")} {"fail" if fail else "ok"} len={len(msg)}')
        write_chunk(os.path.join(outroot, f'required_{nch:02d}'), tests, log); nch += 1
    write_coverage(keep, S.dropped, outroot)
    nfail = sum(1 for _, f, _ in keep if f)
    print(f'required: {len(keep)} symbols ({nfail} expected-fail) in {nch} chunk(s); '
          f'{sum(S.dropped.values())} must-fail cases dropped because the C++ decoder miscorrected them {dict(S.dropped)}')
    return len(keep)


def write_coverage(keep, dropped, outroot):
    c = collections.defaultdict(collections.Counter)
    for it, fail, msg in keep:
        t = it['tags']
        if t.get('version', 0): c['version'][t['version']] += 1
        if t.get('level', '-') != '-': c['level'][t['level']] += 1
        if t.get('mask', -1) >= 0: c['mask'][t['mask']] += 1
        for m in {m for m, _ in t.get('modes', [])}: c['mode'][m] += 1
        if len(t.get('modes', [])) > 1: c['multi-segment'][len(t['modes'])] += 1
        if 'errs' in t and not fail: c['damaged bytes per block (decoders must correct)'][t['errs']] += 1
        if 'fmtA' in t: c['format errors in copy A'][t['fmtA']] += 1
        if 'fmtB' in t: c['format errors in copy B'][t['fmtB']] += 1
        c['outcome']['expect fail' if fail else 'expect decode'] += 1
        c['group'][t['group']] += 1
        if not fail and not msg: c['empty message']['yes'] += 1
    with open(os.path.join(outroot, 'coverage.txt'), 'w') as f:
        f.write(f'{len(keep)} symbols in the required suite\n')
        for k, cnt in c.items():
            f.write(f'\n{k}\n')
            for key in sorted(cnt, key=str):
                f.write(f'  {key!s:>28}: {cnt[key]}\n')
        if dropped:
            f.write(f'\nmust-fail cases dropped (C++ decoder miscorrected them): {dict(dropped)}\n')


# ---------------------------------------------------------------------------------------------- unit ROMs
def gf_mul_ref(a, b):
    """shift-and-add multiply modulo x^8+x^4+x^3+x^2+1 (0x11D): a different route from the log/exp tables."""
    p = 0
    for _ in range(8):
        if b & 1: p ^= a
        b >>= 1
        a <<= 1
        if a & 0x100: a ^= 0x11D
    return p


def make_units(outdir):
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, 'rom_gmul.hex'), 'w') as f:               # index = {a, b}
        for a in range(256):
            for b in range(256):
                x = gf_mul_ref(a, b); assert x == _gm(a, b)
                f.write(f'{x:02x}\n')
    with open(os.path.join(outdir, 'rom_mask.hex'), 'w') as f:               # index = (m*177 + r)*177 + c
        for m in range(8):
            for r in range(177):
                for c in range(177):
                    f.write('1\n' if mask_fn(m, r, c) else '0\n')
    n_func = 0
    with open(os.path.join(outdir, 'rom_func.hex'), 'w') as f:               # versions 1..40 in turn, row-major N x N
        for v in range(1, 41):
            fm = func_map(v)
            for r in range(17 + 4 * v):
                for c in range(17 + 4 * v):
                    f.write('1\n' if fm[r][c] else '0\n'); n_func += 1
    with open(os.path.join(outdir, 'rom_fmtpos.hex'), 'w') as f:             # v 1..40, copy 0/1, bit 0..14: {row, col}
        for v in range(1, 41):
            for pos in fmt_pos(17 + 4 * v):
                for r, c in pos:
                    f.write(f'{r:02x}{c:02x}\n')
    with open(os.path.join(outdir, 'tests.log'), 'w') as f:
        f.write('gmul\nmask\nfunc\nfmtpos\n')                               # four unit tests; TbUnit prints SUMMARY
    print(f'units: gmul 65536 pairs, mask {8 * 177 * 177}, function map {n_func}, format positions 1200 -> {outdir}')


# ---------------------------------------------------------------------------------------------- exhaustive format test
def format_values(step):
    return list(range(0, 1 << 15, step))


def make_format_chunk(outdir, idx, step):
    vals = format_values(step)[idx * CHUNK:(idx + 1) * CHUNK]
    if not vals: sys.exit('chunk out of range')
    bits = seg_bits(1, 'A', 'HELLO')
    base, _, _ = build(1, 'M', 2, bits)
    rows = []
    for w in vals:
        M = set_format(set_format(base, 0, w), 1, w)
        rows.append(M)
    with cf.ProcessPoolExecutor() as ex:
        res = list(ex.map(cpp_run, [to_rows(M) for M in rows], chunksize=8))
    tests, log = [], []
    true_k = (LV['M'] << 3) | 2
    for k, (w, M, (fail, out)) in enumerate(zip(vals, rows, res)):
        near = [c for c in range(32) if dist(w, FMT[c]) <= 3]            # BCH(15,5) has distance 7: at most one
        assert len(near) <= 1
        if near == [true_k]:
            assert not fail and out == as_bytes('HELLO'), f'format value {w:015b} within 3 of the true code must decode (C++ says {fail} {out})'
        if not near:
            assert fail, f'format value {w:015b} is past repair but the C++ decoder decoded it'
        tests.append(pack(21, fail, out, STALLS[k % len(STALLS)], M))
        log.append(f'{k} fmt={w:015b} {"fail" if fail else "ok"} len={len(out)}')
    write_chunk(outdir, tests, log)


# ---------------------------------------------------------------------------------------------- main
def main(argv):
    if not argv: sys.exit(__doc__)
    cmd = argv[0]
    if cmd == 'format-count':
        step = int(argv[1]) if len(argv) > 1 else 1
        print((len(format_values(step)) + CHUNK - 1) // CHUNK); return
    check_tables()
    if cmd == 'units':
        make_units(argv[1])
    elif cmd == 'required':
        if not os.path.exists(CPP): sys.exit('decoder binary missing: run `make decoder` first')
        finish_required(build_required(int(argv[2]) if len(argv) > 2 else 2026), argv[1])
    elif cmd == 'format':
        if not os.path.exists(CPP): sys.exit('decoder binary missing: run `make decoder` first')
        make_format_chunk(argv[1], int(argv[2]), int(argv[3]) if len(argv) > 3 else 1)
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
