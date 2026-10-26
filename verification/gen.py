import segno, random, io
from qrmodel import *
def matrix(text, version, level, mask, mode=None, encoding=None):
    q = segno.make(text, version=version, error=level, mask=mask, mode=mode, boost_error=False, encoding=encoding)
    return [[int(x) for x in row] for row in q.matrix], q
if __name__ == '__main__':
    random.seed(1); bad = 0; n = 0
    for v in list(range(1, 41)):
        for lv in 'LMQH':
            mk = random.randrange(8)
            txt = ''.join(random.choice('ABC123 $') for _ in range(random.randint(1, 12)))
            try: M, q = matrix(txt, v, lv, mk)
            except Exception as e: continue
            N = len(M)
            st, out, dbg = decode(M, N); n += 1
            if st != 'ok' or bytes(out).decode() != txt: bad += 1; print('BAD', v, lv, mk, txt, st, bytes(out))
    print('clean tests', n, 'bad', bad)
