# Verification

Run everything: `cd verification && make test`  (needs `bsc` on PATH, Python 3 with `segno`: `pip install segno`).

* `qrmodel.py`   Python reference decoder (format, zigzag reader, de-interleave, RS via Berlekamp-Massey/Chien/Forney, payload parser).
* `builder.py`   Symbol builder for payloads segno cannot make (multi-segment, empty, malformed, tight-fit); RS encoder.
* `gen.py`, `errtest.py`  Model checks: clean symbols from segno (independent of the model's layout code) and
                  exact floor(e/2) / floor(e/2)+1 damaged bytes per block.
* `gen_tests.py` Writes `tests.hex`: bitmap + expected bytes + fail flag per test, expected values come from the model
                  (clean cases are additionally asserted against the original text).
* `TbReg.bsv`    Bluesim bench: 1-cycle memory latency, random getByte back-pressure, back-to-back decodes without reset,
                  checks C1 (order, last flag, count), C2 (failed/done low after start, exactly one rises), C3 (no getByte after failed).
* Suites: 6 random mixed suites x 100 tests + 3 version x level sweep suites (all 160 combinations, rotating masks/modes/damage).

Mixed suites include: all modes, multi-segment, empty message, short final groups, terminator truncated/absent,
floor(e/2) damaged bytes in every block (data and check bytes), damaged function modules, up to 3 wrong bits in each
format copy, and must-fail cases (one byte too many, format past repair, bad side length, malformed payloads).
