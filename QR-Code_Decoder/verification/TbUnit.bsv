// Exhaustive unit tests of the combinational helper functions in QRDecoder.bsv (spec section 5.2).
// The expected values are ROM files written by `gen_vectors.py units` from independent Python code
// (shift-and-add GF multiply, the mask formulas of the standard, a function-module map built from the standard's
// alignment table, the format-bit positions of the standard) - never from the design's own functions.
//
//   gmul     : all 2^16 operand pairs
//   maskInv  : 8 masks x (177 x 177) positions
//   isFunc   : every module of every version 1..40  (477,320 modules)
//   fmtPos   : 40 versions x 2 copies x 15 bits
//
// The bench prints one line per unit and a SUMMARY line in the same format as TbReg (check_sim.sh reads it).
package TbUnit;
import RegFile::*;
import QRTypes::*;
import QRDecoder::*;

(* synthesize *)
module mkTbUnit(Empty);
   RegFile#(UInt#(16), Bit#(8))  romGm <- mkRegFileLoad("rom_gmul.hex",   0, 65535);
   RegFile#(UInt#(18), Bit#(1))  romMk <- mkRegFileLoad("rom_mask.hex",   0, 250631);
   RegFile#(UInt#(19), Bit#(1))  romFn <- mkRegFileLoad("rom_func.hex",   0, 477319);
   RegFile#(UInt#(11), Bit#(16)) romPs <- mkRegFileLoad("rom_fmtpos.hex", 0, 1199);

   Reg#(UInt#(3))  ph    <- mkReg(0);        // 0 gmul, 1 mask, 2 func, 3 fmtPos, 4 report

   // ---- gmul
   Reg#(UInt#(17)) gi    <- mkReg(0);
   Reg#(UInt#(32)) gErr  <- mkReg(0);

   // ---- maskInv
   Reg#(UInt#(18)) mIdx  <- mkReg(0);
   Reg#(UInt#(4))  mM    <- mkReg(0);
   Reg#(Coord)     mR    <- mkReg(0);
   Reg#(Coord)     mC    <- mkReg(0);
   Reg#(UInt#(32)) mErr  <- mkReg(0);

   // ---- isFunc
   Reg#(UInt#(19)) fIdx  <- mkReg(0);
   Reg#(UInt#(6))  fV    <- mkReg(1);
   Reg#(Coord)     fR    <- mkReg(0);
   Reg#(Coord)     fC    <- mkReg(0);
   Reg#(UInt#(32)) fErr  <- mkReg(0);

   // ---- fmtPos
   Reg#(UInt#(11)) pIdx  <- mkReg(0);
   Reg#(UInt#(6))  pV    <- mkReg(1);
   Reg#(Bool)      pSec  <- mkReg(False);
   Reg#(UInt#(4))  pI    <- mkReg(0);
   Reg#(UInt#(32)) pErr  <- mkReg(0);

   rule doGmul (ph == 0);
      Bit#(16) ab = truncate(pack(gi));
      Bit#(8) got = gmul(ab[15:8], ab[7:0]);
      Bit#(8) exp = romGm.sub(truncate(gi));
      if (got != exp) begin
         if (gErr < 5) $display("  gmul(%02h, %02h) = %02h, expected %02h", ab[15:8], ab[7:0], got, exp);
         gErr <= gErr + 1;
      end
      if (gi == 65535) ph <= 1; else gi <= gi + 1;
   endrule

   rule doMask (ph == 1);
      Bit#(3) m = truncate(pack(mM));
      Bit#(1) got = pack(maskInv(m, mR, mC));
      Bit#(1) exp = romMk.sub(mIdx);
      if (got != exp) begin
         if (mErr < 5) $display("  maskInv(mask %0d, row %0d, col %0d) = %0d, expected %0d", mM, mR, mC, got, exp);
         mErr <= mErr + 1;
      end
      mIdx <= mIdx + 1;
      if (mC == 176) begin
         mC <= 0;
         if (mR == 176) begin
            mR <= 0;
            if (mM == 7) ph <= 2; else mM <= mM + 1;
         end
         else mR <= mR + 1;
      end
      else mC <= mC + 1;
   endrule

   rule doFunc (ph == 2);
      Coord n = 17 + 4 * zeroExtend(fV);
      Bit#(1) got = pack(isFunc(fV, n, fR, fC));
      Bit#(1) exp = romFn.sub(fIdx);
      if (got != exp) begin
         if (fErr < 5) $display("  isFunc(version %0d, row %0d, col %0d) = %0d, expected %0d", fV, fR, fC, got, exp);
         fErr <= fErr + 1;
      end
      fIdx <= fIdx + 1;
      if (fC == n - 1) begin
         fC <= 0;
         if (fR == n - 1) begin
            fR <= 0;
            if (fV == 40) ph <= 3; else fV <= fV + 1;
         end
         else fR <= fR + 1;
      end
      else fC <= fC + 1;
   endrule

   rule doPos (ph == 3);
      Coord n = 17 + 4 * zeroExtend(pV);
      match {.r, .c} = fmtPos(n, pSec, pI);
      Bit#(16) got = {pack(r), pack(c)};
      Bit#(16) exp = romPs.sub(pIdx);
      if (got != exp) begin
         if (pErr < 5) $display("  fmtPos(version %0d, copy %0d, bit %0d) = (%0d,%0d), expected (%0d,%0d)",
                                pV, pack(pSec), pI, r, c, exp[15:8], exp[7:0]);
         pErr <= pErr + 1;
      end
      pIdx <= pIdx + 1;
      if (pI == 14) begin
         pI <= 0;
         if (pSec) begin
            pSec <= False;
            if (pV == 40) ph <= 4; else pV <= pV + 1;
         end
         else pSec <= True;
      end
      else pI <= pI + 1;
   endrule

   rule report (ph == 4);
      $display("unit gmul   : %s  (65536 operand pairs, %0d wrong)",  gErr == 0 ? "PASS" : "FAIL", gErr);
      $display("unit mask   : %s  (250632 positions, %0d wrong)",     mErr == 0 ? "PASS" : "FAIL", mErr);
      $display("unit isFunc : %s  (477320 modules, %0d wrong)",       fErr == 0 ? "PASS" : "FAIL", fErr);
      $display("unit fmtPos : %s  (1200 positions, %0d wrong)",       pErr == 0 ? "PASS" : "FAIL", pErr);
      UInt#(8) nBad = (gErr == 0 ? 0 : 1) + (mErr == 0 ? 0 : 1) + (fErr == 0 ? 0 : 1) + (pErr == 0 ? 0 : 1);
      $display("SUMMARY: %0d passed, %0d failed, max latency 0 cycles", 4 - nBad, nBad);
      $finish(nBad == 0 ? 0 : 1);
   endrule
endmodule
endpackage
