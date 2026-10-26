"""Generate tests.hex for the Bluesim bench.  usage: gen_tests.py SEED NTESTS OUTDIR [suite]
Each test occupies STRIDE words: [N, expectFail, expLen, stallP] [bitmap rows x 6 words] [expected bytes, 4/word]
Expected results come from the Python model (qrmodel.decode); clean symbols are also checked against the
original text so the model itself is validated."""
import sys, random, os
from gen import *; from builder import *; from errtest import damage, kpos
STRIDE = 2048; RW = 6; EXP0 = 4 + 177 * RW
AL = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:"
LV = {'L': 1, 'M': 0, 'Q': 3, 'H': 2}

def flip_format(M, N, rng, ncopy_a, ncopy_b):
    M = [r[:] for r in M]; a, b = fmt_pos(N)
    for pos, k in ((a, ncopy_a), (b, ncopy_b)):
        for i in rng.sample(range(15), k): r, c = pos[i]; M[r][c] ^= 1
    return M

def flip_func(M, v, rng, k):
    M = [r[:] for r in M]; f = func_map(v); N = len(M)
    cells = [(r, c) for r in range(N) for c in range(N) if f[r][c]]
    a, b = fmt_pos(N); skip = set(a + b)
    for r, c in rng.sample([x for x in cells if x not in skip], min(k, len(cells) - 30)): M[r][c] ^= 1
    return M

def rnd_text(rng, mode, n):
    if mode == 'N': return ''.join(rng.choice('0123456789') for _ in range(n))
    if mode == 'A': return ''.join(rng.choice(AL) for _ in range(n))
    return [rng.randrange(256) for _ in range(n)]

def capacity_bits(v, lvl): return BP[(v, lvl)]['D'] * 8

def make_payload(rng, v, lvlname, kind):
    """returns (bitstring, expected bytes or None)"""
    lvl = LV[lvlname]; room = capacity_bits(v, lvl) - 4
    segs = []; used = 0; exp = []
    nseg = 1 if kind != 'multi' else rng.randint(2, 4)
    for s in range(nseg):
        mode = rng.choice('NAB') if kind in ('multi',) else kind
        for _ in range(20):
            n = rng.choice([0, 1, 2, 3, 4, 5, 7, 10, 20, 40, 100])
            if kind == 'maxfill': n = 10 ** 6
            t = rnd_text(rng, mode, n)
            if mode == 'B':
                bits = seg_bits(v, mode, t)
            else: bits = seg_bits(v, mode, t)
            cwid = cw_width(v, mode)
            if len(t) < (1 << cwid) and used + len(bits) <= room: break
            t = None
        if t is None: continue
        if kind == 'maxfill': pass
        used += len(bits); segs.append(bits)
        exp += [x if isinstance(x, int) else ord(x) for x in t]
    return ''.join(segs), exp

def pack_test(N, fail, exp, stall, M):
    w = [0] * STRIDE
    w[0] = N; w[1] = 1 if fail else 0; w[2] = len(exp); w[3] = stall
    for r in range(len(M)):
        for c in range(len(M[r])):
            if M[r][c]: w[4 + r * RW + c // 32] |= 1 << (c % 32)
    for i, b in enumerate(exp): w[EXP0 + i // 4] |= b << (8 * (i % 4))
    return w

def main(seed, ntests, outdir, suite='mix'):
    rng = random.Random(seed); tests = []; log = []
    def add(M, what, force_fail=None, N=None, expect_text=None):
        N = len(M) if N is None else N
        st, out, _ = decode(M, N) if N == len(M) else ('fail', [], {})
        if expect_text is not None and st == 'ok': assert out == expect_text, ('model mismatch', what)
        if force_fail is True: assert st == 'fail', ('expected fail', what)
        if force_fail is False: assert st == 'ok', ('expected ok', what, st)
        tests.append(pack_test(N, st == 'fail', out if st == 'ok' else [], rng.choice([0, 0, 64, 160, 230]), M))
        log.append((what, st, len(out)))
    if suite.startswith('sweep'):
        part = int(suite[5:] or 0); combos = [(v, l) for v in range(1, 41) for l in 'LMQH']
        for idx, (v, lv) in enumerate(combos[part * ntests:(part + 1) * ntests]):
            gi = part * ntests + idx; mk = gi % 8; lvl = LV[lv]
            kind = ['N', 'A', 'B', 'multi'][gi % 4]
            bits, exp = make_payload(rng, v, lv, kind)
            M, _, _ = build(v, lv, mk, bits)
            if gi % 3 == 1: M = damage(M, v, lvl, 0, rng)
            if gi % 3 == 2: M = flip_format(flip_func(damage(M, v, lvl, 0, rng), v, rng, 10), len(M), rng, 3, 3)
            add(M, f'sweep v{v}{lv} m{mk} {kind}', False, expect_text=exp)
        ntests = 0
    tries = 0
    while len(tests) < ntests and tries < 100000:
        tries += 1
        kind = rng.choice(['N', 'A', 'B', 'multi', 'multi', 'clean', 'err', 'err', 'errfn', 'fmt', 'fail', 'fail', 'badfmt', 'badN', 'malformed', 'empty', 'tight', 'tight'])
        v = rng.choice([1, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 14, 20, 26, 27, 33, 39, 40, rng.randint(1, 40)])
        lv = rng.choice('LMQH'); mk = rng.randrange(8); lvl = LV[lv]
        p = BP[(v, lvl)]
        if kind in ('N', 'A', 'B', 'multi'):
            bits, exp = make_payload(rng, v, lv, kind)
            M, _, _ = build(v, lv, mk, bits); add(M, f'clean-{kind} v{v}{lv} m{mk}', False, expect_text=exp)
        elif kind == 'clean':     # independent: segno
            t = ''.join(rng.choice(AL) for _ in range(rng.randint(1, 30)))
            try: M, q = matrix(t, v, lv, mk)
            except Exception: continue
            add(M, f'segno v{v}{lv} m{mk}', False, expect_text=[ord(c) for c in t])
        elif kind in ('err', 'errfn', 'fmt'):
            bits, exp = make_payload(rng, v, lv, rng.choice(['N', 'A', 'B', 'multi']))
            M, _, _ = build(v, lv, mk, bits)
            M = damage(M, v, lvl, 0, rng)
            if kind == 'errfn': M = flip_func(M, v, rng, rng.randint(1, 40))
            if kind == 'fmt': M = flip_format(M, len(M), rng, rng.randint(0, 3), rng.randint(0, 3))
            add(M, f'{kind} v{v}{lv} m{mk}', False, expect_text=exp)
        elif kind == 'fail':      # one byte too many in one block
            bits, exp = make_payload(rng, v, lv, 'B')
            M, _, _ = build(v, lv, mk, bits)
            M = damage(M, v, lvl, 0, rng)
            # add one more damaged byte in a random block
            order = data_order(v); b = rng.randrange(p['nb']); d = p['d1'] + (1 if b >= p['n1'] else 0)
            m = d + p['e']; hit = set()
            # find a byte not yet damaged: recompute by comparing with the clean symbol
            M0, _, _ = build(v, lv, mk, bits)
            N = len(M)
            for idx in rng.sample(range(m), m):
                k = kpos(p, b, idx) if idx < d else kpos(p, b, idx - d, True)
                if all(M[order[8 * k + j][0]][order[8 * k + j][1]] == M0[order[8 * k + j][0]][order[8 * k + j][1]] for j in range(8)):
                    r, c = order[8 * k + rng.randrange(8)]; M[r][c] ^= 1; break
            add(M, f'toomany v{v}{lv} m{mk}')   # model decides (A5: must fail)
        elif kind == 'badfmt':
            bits, exp = make_payload(rng, v, lv, 'A'); M, _, _ = build(v, lv, mk, bits)
            M = flip_format(M, len(M), rng, rng.randint(4, 8), rng.randint(4, 8))
            add(M, f'badfmt v{v}{lv}')
        elif kind == 'badN':
            n = rng.choice([0, 1, 20, 22, 23, 24, 25, 26, 178, 179, 180, 181, 200, 255, 17, 16])
            M = [[rng.randrange(2) for _ in range(min(n, 177))] for _ in range(min(n, 177))]
            tests.append(pack_test(n, True, [], 0, M)); log.append((f'badN {n}', 'fail', 0))
        elif kind == 'malformed':
            AB = {'bad_mode': '1111' + '0' * 20, 'overrun': seg_bits(v, 'B', [65] * 3)[:-9], 'num1000': '0001' + bits_of(3, cw_width(v, 'N')) + bits_of(1000, 10),
                  'al2025': '0010' + bits_of(2, cw_width(v, 'A')) + bits_of(2025, 11), 'al45': '0010' + bits_of(1, cw_width(v, 'A')) + bits_of(45, 6),
                  'num2d': '0001' + bits_of(2, cw_width(v, 'N')) + bits_of(100, 7), 'num1d': '0001' + bits_of(1, cw_width(v, 'N')) + bits_of(10, 4),
                  'mode3': '0011' + '0' * 20, 'mode8': '1000' + '0' * 20}
            name = rng.choice(list(AB)); bits = AB[name]
            if name == 'overrun':   # count says 3, data ends early: fill the symbol so no room remains
                bits = '0100' + bits_of(250 if v >= 10 else 200, cw_width(v, 'B')) + '1' * 8 * 3
                if len(bits) > capacity_bits(v, lvl): continue
                M, _, _ = build(v, lv, mk, bits, terminate=False)
                # force the segment to run past the data: only valid when count*8 exceeds capacity
                if 4 + cw_width(v, 'B') + 8 * (250 if v >= 10 else 200) <= capacity_bits(v, lvl): continue
            else:
                if len(bits) > capacity_bits(v, lvl): continue
                M, _, _ = build(v, lv, mk, bits)
            add(M, f'malformed {name} v{v}{lv}', True)
        elif kind == 'tight':     # terminator truncated or absent: 0..3 spare bits
            mode = rng.choice('NAB'); cap = capacity_bits(v, lvl); done_ = False
            for n in range(1, 400):
                if len(seg_bits(v, mode, rnd_text(rng, mode, n))) > cap: break
                t = rnd_text(rng, mode, n); b = seg_bits(v, mode, t)
                if 0 <= cap - len(b) < 4 and n < (1 << cw_width(v, mode)):
                    M, _, _ = build(v, lv, mk, b); done_ = True
                    add(M, f'tight v{v}{lv} {mode} spare={cap-len(b)}', False, expect_text=[x if isinstance(x, int) else ord(x) for x in t]); break
            if not done_: continue
        elif kind == 'empty':
            M, _, _ = build(v, lv, mk, ''); add(M, f'empty v{v}{lv}', False, expect_text=[])
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, 'tests.hex'), 'w') as f:
        f.write('\n'.join(format(x, '08x') for x in [len(tests)] + [0] * (STRIDE - 1)) + '\n')   # header slot (test 0 base = STRIDE)
        for t in tests: f.write('\n'.join(format(x, '08x') for x in t) + '\n')
    with open(os.path.join(outdir, 'tests.log'), 'w') as f:
        for i, l in enumerate(log): f.write(f'{i} {l[0]} {l[1]} len={l[2]}\n')
    print('wrote', len(tests), 'tests', sum(1 for l in log if l[1] == 'fail'), 'must-fail')
if __name__ == '__main__':
    main(int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else 'mix')
