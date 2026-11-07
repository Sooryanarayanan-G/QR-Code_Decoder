"""Make test vectors (tests.hex) for the Bluesim bench TbReg.bsv.  Python standard library only.

usage: make_tests.py OUTROOT [CORPUS_DIR ...] [--every K]

Reference model = the C++ decoder (./decoder, built from decoder.cpp).  For every symbol file
(software-tests/*/txts/*.txt, made by GenerateQR.py) it runs the decoder:
  - decoder succeeds -> the bench expects exactly that message, `last` on the final byte
  - decoder fails    -> the bench expects `failed`
Output: OUTROOT/corpus_NN/tests.hex and tests.log, at most 120 symbols per chunk (TbReg limit).

tests.hex layout: word 0 = number of tests, then one 2048-word slot per test:
  [N, expectFail, expLen, stall] [bitmap: 177 rows x 6 words, bit c%32 of word c//32] [expected bytes, 4 per word]
"""
import os, sys, glob, subprocess, concurrent.futures as cf

HERE = os.path.dirname(os.path.abspath(__file__))
CPP = os.path.join(HERE, 'decoder')
STRIDE, RW, EXP0, CHUNK = 2048, 6, 4 + 177 * 6, 120
STALLS = [0, 0, 64, 160, 230]          # getByte back-pressure level per test (0 = take every byte at once)


def read_rows(path):
    return [ln.strip() for ln in open(path) if ln.strip()]


def reference(path):
    """C++ decoder on one file -> (fail, message bytes)."""
    p = subprocess.run([CPP], input=open(path).read(), capture_output=True, text=True)
    if p.returncode != 0:
        return True, []
    for ln in p.stdout.splitlines():
        if ln.startswith('Decoded message: '):
            return False, list(ln[len('Decoded message: '):].encode('latin-1'))
    return True, []                    # some failures are reported as "Error: ..." with exit status 0


def pack(rows, fail, msg, stall):
    w = [0] * STRIDE
    w[0], w[1], w[2], w[3] = len(rows), int(fail), len(msg), stall
    for r, row in enumerate(rows):
        for c, ch in enumerate(row):
            if ch == '1':
                w[4 + r * RW + c // 32] |= 1 << (c % 32)
    for i, b in enumerate(msg):
        w[EXP0 + i // 4] |= b << (8 * (i % 4))
    return w


def main(argv):
    every = 1
    if '--every' in argv:
        i = argv.index('--every'); every = int(argv[i + 1]); del argv[i:i + 2]
    if not os.path.exists(CPP):
        sys.exit('decoder binary missing: run `make decoder` first')
    outroot = argv[0]
    dirs = argv[1:] or sorted(glob.glob(os.path.join(HERE, 'software-tests', 'test-error-percent-*')))
    files = []
    for d in dirs:
        files += sorted(glob.glob(os.path.join(d, 'txts', '*.txt')))
    files = files[::every]
    if not files:
        sys.exit('no symbol files found (software-tests/*/txts/*.txt); run ./generate_corpus.sh')
    with cf.ProcessPoolExecutor() as ex:
        refs = list(ex.map(reference, files, chunksize=8))
    nfail = sum(1 for f, _ in refs if f)
    for ci in range(0, len(files), CHUNK):
        d = os.path.join(outroot, f'corpus_{ci // CHUNK:02d}'); os.makedirs(d, exist_ok=True)
        tests, log = [], []
        for k in range(ci, min(ci + CHUNK, len(files))):
            rows = read_rows(files[k]); fail, msg = refs[k]
            tests.append(pack(rows, fail, msg, STALLS[k % len(STALLS)]))
            log.append(f'{k - ci} {os.path.basename(files[k])} {"fail" if fail else "ok"} len={len(msg)}')
        with open(os.path.join(d, 'tests.hex'), 'w') as f:
            f.write('\n'.join(format(x, '08x') for x in [len(tests)] + [0] * (STRIDE - 1)) + '\n')
            for t in tests:
                f.write('\n'.join(format(x, '08x') for x in t) + '\n')
        with open(os.path.join(d, 'tests.log'), 'w') as f:
            f.write('\n'.join(log) + '\n')
    print(f'make_tests: {len(files)} symbols ({nfail} expected-fail) -> {(len(files) + CHUNK - 1) // CHUNK} chunk(s) in {outroot}')


if __name__ == '__main__':
    main(sys.argv[1:])
