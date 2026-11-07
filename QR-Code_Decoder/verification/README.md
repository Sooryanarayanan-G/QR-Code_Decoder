# Verification

Everything runs in Bluesim; nothing else is needed besides `g++` and `python3`.

```
cd verification
python3 -m pip install -r requirements.txt     # only for GenerateQR.py (qrcode, pillow), used if software-tests/ is missing
make test                                       # the full run: every stage below
make quick                                      # same stages, smaller corpus / format sweep (a few minutes)
make unit | required | format | corpus | sample # one stage
```

`make test` stops at the first failing stage, prints `ALL STAGES PASSED` at the end, and leaves `results/summary.txt`
(how many tests ran) and `results/coverage.txt` (what the stimulus covered) for the report.
Needs `bsc` on the PATH; a bench that crashes or stops early cannot pass, because `check_sim.sh` requires its
`SUMMARY` line and a passed-count equal to the number of tests that were generated.

## One reference model, one generator, one bench

* **Reference model: `decoder.cpp`** (the C++ decoder, built to `./decoder`). Every expected value comes from it:
  the decoded message where it succeeds, `failed` where it fails.
* **Generator: `gen_vectors.py`** builds the symbols (`qrmodel.py` and `builder.py` are only used to *construct* symbols:
  layout, masks, Reed-Solomon encoder; they never decode). `make_tests.py` does the same for the random-damage corpus.
* **Bench: `TbReg.bsv`** reads `tests.hex`, plays the memory (answers `mem.req` one cycle later), stalls `getByte` randomly,
  decodes many symbols back to back without reset, and checks the bytes, `last`, the byte count, C1 (nothing before
  ready), C2 (`failed`/`done` low after `start`, then exactly one), C3 (no `getByte` after `failed`).
  `TbUnit.bsv` is the exhaustive unit bench; `TbSample.bsv` is the handout's.

Two independent checks keep the generator honest: every symbol is *built* from a known message, so a symbol built to decode must
decode to exactly that message in `./decoder` (otherwise generation stops), and a symbol built to fail must make `./decoder`
fail. The BCH format codewords and the alignment-pattern centres are re-derived in `gen_vectors.py` and compared with
`QRTables.bsv` before anything is written.

## What the spec asks, and where it is tested

| spec | stage | what runs | count |
|---|---|---|---|
| 5.2 GF(2^8) multiplier: all 2^16 pairs | `unit` (`TbUnit`) | `gmul` from `QRDecoder.bsv` against a shift-and-add model | 65,536 |
| 5.2 reader: visiting order, unmasking | `unit` | all 8 `maskInv` masks x 177x177 positions; `isFunc` for every module of versions 1-40; `fmtPos` for 40 versions x 2 copies x 15 bits | 250,632 + 477,320 + 1,200 |
| 5.2 format decoder: all 2^15 inputs | `format` | all 32,768 15-bit values written into both copies of a version-1 symbol, whole decoder. Within 3 of the right codeword must decode to the message, past repair must fail, everything else must do whatever `./decoder` does | 32,768 |
| 5.2 de-interleaver, Reed-Solomon stages, payload parser | `required`, `corpus` | the design is one state machine, so these stages are tested through the whole decoder (see Limits) | see below |
| 5.3 every version, level and mask (not every combination) | `required` | all 160 version x level pairs with rotating masks and modes; all 8 masks at every level for versions 1 and 40 | 224 |
| 5.3 every mode, several segments | `required` | numeric / alphanumeric / byte at the count-width bands (v1, 9, 10, 26, 27, 40); 60 random 2-4 segment messages; zero-length segment followed by data; non-text bytes (0x00, 0xFF, ...) | 224 (24 of them non-text bytes) |
| 5.3 empty message | `required` | versions 1, 2, 7, 10, 27, 40 at every level; also length-0 segments (done, no byte) | 24 |
| 5.3 short final groups | `required` | numeric of 0-8 digits (1 and 2 digit tails), alphanumeric of 0-7 characters (single tail) at the width bands | 102 |
| 5.3 payload that fills the symbol | `required` | byte message of maximal length in all 160 version x level pairs (terminator cut or absent) | 160 |
| 5.3 exactly floor(e/2) damaged bytes in every block | `required` | all 160 pairs, anywhere in the block / only check bytes / only data bytes (1-8 modules flipped per byte) | 400 |
| 5.3 damaged function modules | `required` | 5-40 flipped finder / timing / alignment / version-info / dark modules, together with floor(e/2) damaged bytes | 80 |
| 5.3 up to 3 wrong bits in one or both format copies | `required` | all 16 (a, b) in {0..3}^2, eight symbols each; tie rule: both copies equally far from different codewords, first copy must win | 128 + 36 |
| 5.3 must fail: one damaged byte too many in a block | `required` | floor(e/2)+1 bytes in one block, all 160 pairs | 160 |
| 5.3 must fail: format info past repair | `required` | both copies more than 3 bits from every codeword | 48 |
| 5.3 must fail: bad side length | `required` | 21 random bitmaps with side 0, 1, 16-20, 22-26, 28, ... 255; 6 valid symbols announced with a wrong side | 27 |
| 5.3 must fail: malformed payload | `required` | unknown modes (0011, 0111, 1000, 1111), numeric group 1000 / 2-digit 100 / 1-digit 10, alphanumeric pair 2025 / single 45, byte count past the data | 20 |
| 5.3 unfriendly bench, C1-C5 | all `TbReg` stages, `contract` | `getByte` back-pressure at five levels (0 to 230/256), decodes back to back with no reset; C1, C2, C3 checked on every symbol; C4: the bench answers `mem.req` one cycle later and holds the answer, and flags any request outside the N x N symbol; C5: `make contract` checks the generated Verilog has real `RDY_start`, `RDY_getByte`, `RDY_mem_req` conditions and the source has no `always_ready`/`always_enabled` | |
| extra | `corpus` | `software-tests/` (0 %, 0.5 %, 1.5 % random module flips, 2560 symbols); expected value from `./decoder`; `EVERY=1` runs all | 2560 / EVERY |
| extra | `sample` | `TbSample.bsv` from the handout: `HELLO CAD FOR VLSI`, `last` on the final byte, cycle count | 1 |

Exact numbers for the report: `results/summary.txt` after a run, and `results/coverage.txt` (tests per version, level, mask,
mode, number of segments, damaged bytes per block, format errors per copy, outcome). The `required` suite is reproducible
(`SEED=<n> make required` for another one).

## Bugs the verification found in the reference model (`decoder.cpp`)

Building symbols to decode and running `./decoder` on them showed three bugs in the C++ reference. They are fixed in
`decoder.cpp` here (the unpatched file is `decoder.cpp.orig`; `diff decoder.cpp.orig decoder.cpp` shows all of it), and the
patched decoder gives identical answers on all 2560 corpus symbols.

1. `ReadBits` checked `position + count > bits.size()` inside its loop, after `position` had already moved. A field that ends close to the last data bit was rejected, so every symbol whose payload ends within the last few data bits "failed" (the original rejected all 160 filled-to-capacity symbols of the `required` suite and one more).
2. Alphanumeric values were not range checked: a pair >= 2025 indexed past the character table and a single >= 45 printed a NUL. The spec calls both malformed.
3. A one-digit numeric group of 10..15 was printed as "10".."15" instead of being rejected (the 2- and 3-digit cases only failed by accident, through a `std::string` length error; they are now explicit).

Other behaviour to know: `./decoder` prints some failures as `Error: ...` and still exits 0 (the scripts treat "no
`Decoded message:` line" as a failure), and it prints a debugging line to stderr with uninitialised values. Neither affects results.
Also fill in the team's own list of bugs the tests found in the RTL here, once you have run `make test`:

| bug found in the RTL | caught by | fixed in |
|---|---|---|
| | | |

## Limits

* The decoder is a single state machine, so only its combinational helpers (`gmul`, `maskInv`, `isFunc`, `fmtPos`) can be tested
  on their own without editing the RTL. The de-interleaver, the Reed-Solomon stages and the payload parser are exercised through the
  whole decoder: damage and payload cases are chosen so each of them is the thing that decides the result. If you split the
  design into separate modules later, add a bench per module in the style of `TbUnit.bsv`.
* The C++ decoder prints text, so symbols whose message has non-text bytes (and the "valid symbol announced with a wrong side"
  cases) take their expected value from how they were built / from the spec rule, not from `./decoder`.
* Reed-Solomon with few check bytes can silently miscorrect a block with floor(e/2)+1 errors (about 1/t!). Such a symbol would be
  dropped from the must-fail list (the generator reports the number; it was 0 with the default seed), because a bounded-distance
  decoder is not required to detect it.
* Section 5.4 coverage (Verilator `--coverage`, cocotb-coverage) is not measured: neither tool is part of this flow. `coverage.txt` counts
  what the stimulus contained, not which RTL lines it reached.
* Nothing here covers synthesis, timing or place and route.
* The benches were written and the vector generators run in a session without `bsc`. Run `make test` and read any FAIL line before relying on the numbers.

## Who wrote what (fill in before submitting; the spec wants the model of a unit and its RTL written by different people)

| unit | model / reference | RTL |
|---|---|---|
| format read / BCH | | |
| zigzag walker / unmask | | |
| de-interleave | | |
| Reed-Solomon | | |
| payload parser / output | | |
| `decoder.cpp` (reference model) | | |
| `gen_vectors.py`, `TbReg.bsv`, `TbUnit.bsv` | | |
