import random
from gen import *
def kpos(p, b, i, check=False):
    n = p['nb']
    if check: return p['D'] + i * n + b
    return i * n + b if i < p['d1'] else p['d1'] * n + (b - p['n1'])
def damage(M, v, lvl, per_block_extra, rng):
    p = BP[(v, lvl)]; order = data_order(v); N = len(M)
    M = [r[:] for r in M]; n = p['nb']
    for b in range(n):
        d = p['d1'] + (1 if b >= p['n1'] else 0); m = d + p['e']
        cnt = min(p['e'] // 2 + per_block_extra, m) if per_block_extra >= 0 else 0
        for idx in rng.sample(range(m), cnt):
            k = kpos(p, b, idx) if idx < d else kpos(p, b, idx - d, True)
            for bit in rng.sample(range(8), rng.randint(1, 8)):
                r, c = order[8 * k + bit]; M[r][c] ^= 1
    return M
if __name__ == '__main__':
    rng = random.Random(5); ok = bad = 0
    for t in range(300):
        v = rng.randint(1, 40); lv = rng.choice('LMQH'); mk = rng.randrange(8)
        txt = ''.join(rng.choice('ABCDEF0123 ') for _ in range(rng.randint(0, 20)))
        try: M, q = matrix(txt, v, lv, mk)
        except Exception: continue
        lvl = {'L': 1, 'M': 0, 'Q': 3, 'H': 2}[lv]
        D = damage(M, v, lvl, 0, rng)
        st, out, _ = decode(D, len(D))
        if st == 'ok' and bytes(out).decode() == txt: ok += 1
        else: bad += 1; print('BAD corr', v, lv, st)
        D = damage(M, v, lvl, 1, rng)
        st, out, _ = decode(D, len(D))
        if st != 'fail': bad += 1; print('BAD should-fail', v, lv, st)
    print('ok', ok, 'bad', bad)
