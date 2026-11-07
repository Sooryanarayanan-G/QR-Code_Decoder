// File-driven regression bench for mkQRDecoder (Bluesim).  Reads tests.hex (see gen_tests.py).
package TbReg;
import RegFile::*;
import QRTypes::*;
import QRDecoder::*;

typedef 2048 Stride;
typedef 130  TMax;

(* synthesize *)
module mkTbReg(Empty);
   Integer stride = valueOf(Stride);
   RegFile#(UInt#(20), Bit#(32)) mem <- mkRegFileLoad("tests.hex", 0, fromInteger((valueOf(TMax) + 1) * valueOf(Stride) - 1));
   RegFile#(UInt#(20), Bit#(32)) memH2 <- mkRegFileLoad("tests.hex", 0, fromInteger((valueOf(TMax) + 1) * valueOf(Stride) - 1));
   RegFile#(UInt#(20), Bit#(32)) memB <- mkRegFileLoad("tests.hex", 0, fromInteger((valueOf(TMax) + 1) * valueOf(Stride) - 1));
   RegFile#(UInt#(20), Bit#(32)) memE <- mkRegFileLoad("tests.hex", 0, fromInteger((valueOf(TMax) + 1) * valueOf(Stride) - 1));
   QRDecoder dut <- mkQRDecoder;

   Reg#(UInt#(32)) cycle   <- mkReg(0);
   Reg#(UInt#(32)) startAt <- mkReg(0);
   Reg#(UInt#(32)) rng     <- mkReg(32'h1234567);
   Reg#(UInt#(8))  tIdx    <- mkReg(0);
   Reg#(UInt#(8))  nTests  <- mkReg(0);
   Reg#(UInt#(2))  phase   <- mkReg(0);   // 0 start, 1 run, 2 verdict
   Reg#(Bool)      loaded  <- mkReg(False);
   Reg#(UInt#(12)) nGot    <- mkReg(0);
   Reg#(Bool)      bad     <- mkReg(False);   // written by get
   Reg#(Bool)      badM    <- mkReg(False);   // written by mon
   Reg#(Bool)      badR    <- mkReg(False);   // written by serve_req (C4: request outside the symbol)
   Reg#(Bool)      sawFail <- mkReg(False);
   Reg#(Bool)      timedOut <- mkReg(False);
   Reg#(UInt#(8))  nPass   <- mkReg(0);
   Reg#(UInt#(8))  nFail   <- mkReg(0);
   Reg#(Bit#(1))   answer  <- mkReg(0);
   Reg#(Bool)      firstCyc <- mkReg(False);
   Reg#(UInt#(32)) maxCyc  <- mkReg(0);

   function UInt#(20) base(UInt#(8) t) = (zeroExtend(t) + 1) * fromInteger(stride);

   rule tick; cycle <= cycle + 1; rng <= rng * 1664525 + 1013904223; endrule

   rule load (!loaded);
      nTests <= truncate(unpack(mem.sub(0)));
      loaded <= True;
   endrule

   rule go (loaded && phase == 0 && tIdx < nTests);
      UInt#(20) b = base(tIdx);
      Coord n = truncate(unpack(mem.sub(b)));
      dut.start(n);
      startAt <= cycle; nGot <= 0; bad <= False; badM <= False; badR <= False; sawFail <= False; timedOut <= False;
      firstCyc <= True; phase <= 1;
   endrule

   rule allDone (loaded && phase == 0 && tIdx == nTests);
      $display("SUMMARY: %0d passed, %0d failed, max latency %0d cycles", nPass, nFail, maxCyc);
      $finish(nFail == 0 ? 0 : 1);
   endrule

   rule serve_req;
      match {.r, .c} <- dut.mem.req;
      UInt#(20) b = base(tIdx);
      Bit#(1) v = 0;
      UInt#(32) n32 = unpack(mem.sub(b));
      // C4: a module of the symbol is asked for; a request outside the N x N bitmap has no defined answer
      if (!(zeroExtend(r) < n32 && zeroExtend(c) < n32)) begin
         $display("  [C4] mem.req outside the %0dx%0d symbol: (%0d,%0d)", n32, n32, r, c);
         badR <= True;
      end
      if (zeroExtend(r) < n32 && zeroExtend(c) < n32 && r < 177 && c < 177) begin
         Bit#(32) w = memB.sub(b + 4 + zeroExtend(r) * 6 + zeroExtend(c >> 5));
         v = w[c & 31];
      end
      answer <= v;
   endrule

   (* fire_when_enabled, no_implicit_conditions *)
   rule serve_resp; dut.mem.resp(answer); endrule

   // C1/C3: only take bytes when the stall generator allows; verify them
   rule get (phase == 1 && pack(rng)[15:8] >= truncate(mem.sub(base(tIdx) + 3)));
      let o <- dut.getByte;
      UInt#(20) b = base(tIdx);
      UInt#(32) expLen = unpack(memH2.sub(b + 2));
      Bit#(32) ew = memE.sub(b + 1066 + zeroExtend(nGot >> 2));
      Bit#(8) eb = ew[8 * (nGot & 3) + 7 : 8 * (nGot & 3)];
      Bool isLast = (zeroExtend(nGot) + 1 == expLen);
      Bool expFail = memH2.sub(b + 1) == 1;
      Bool bg = bad;
      if (dut.failed || dut.done) begin
         $display("  [C3] getByte fired while failed/done is high"); bg = True;
      end
      if (!expFail && (o.data != eb || o.last != isLast || zeroExtend(nGot) >= expLen)) begin
         $display("  byte %0d: got %02h last=%b expected %02h last=%b", nGot, o.data, o.last, eb, isLast); bg = True;
      end
      bad <= bg;
      nGot <= nGot + 1;
   endrule

   // C2: failed/done low right after start, then exactly one rises
   rule mon (phase == 1);
      firstCyc <= False;
      Bool expFail = memH2.sub(base(tIdx) + 1) == 1;
      UInt#(32) expLen = unpack(memH2.sub(base(tIdx) + 2));
      Bool bm = badM;
      UInt#(2) ph = 1;
      if (firstCyc && (dut.failed || dut.done)) begin
         $display("  [C2] failed/done not low in the cycle after start"); bm = True;
      end
      if (dut.failed && dut.done) begin $display("  [C2] both failed and done"); bm = True; ph = 2; end
      else if (dut.failed) begin
         if (!expFail) begin $display("  unexpected failed"); bm = True; end
         ph = 2;
      end
      else if (dut.done) begin
         if (expFail) begin $display("  expected failed, got done"); bm = True; end
         else if (zeroExtend(nGot) != expLen) begin $display("  done after %0d bytes, expected %0d", nGot, expLen); bm = True; end
         ph = 2;
      end
      else if (cycle - startAt > 400000) begin $display("  timeout"); bm = True; ph = 2; end
      badM <= bm; phase <= ph;
   endrule

   // after the verdict, watch for C3 violations for a few cycles, then next test
   Reg#(UInt#(4)) hold <- mkReg(0);
   rule verdict (phase == 2);
      Bool isBad = bad || badM || badR;
      if (hold == 0) begin
         $display("test %0d: %s  (%0d cycles)", tIdx, isBad ? "FAIL" : "PASS", cycle - startAt);
         if (isBad) nFail <= nFail + 1; else nPass <= nPass + 1;
         if (cycle - startAt > maxCyc) maxCyc <= cycle - startAt;
      end
      if (hold == 3) begin hold <= 0; tIdx <= tIdx + 1; phase <= 0; end
      else hold <= hold + 1;
   endrule
endmodule
endpackage
