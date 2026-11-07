package QRDecoder;

import Vector  :: *;
import RegFile :: *;
import QRTypes  :: *;
import QRTables :: *;

// ---------------------------------------------------------------- helpers
// GF(256) multiply, polynomial 0x11D (shift and add).
function Bit#(8) gmul(Bit#(8) a, Bit#(8) b);
   Bit#(8) p = 0;
   Bit#(8) x = a;
   for (Integer i = 0; i < 8; i = i + 1) begin
      if (b[i] == 1) p = p ^ x;
      x = {x[6:0], 1'b0} ^ ((x[7] == 1) ? 8'h1D : 8'h00);
   end
   return p;
endfunction

// True for modules that are not data modules.
function Bool isFunc(UInt#(6) v, Coord n, Coord r, Coord c);
   Bool f = (r <= 8 && c <= 8) || (r <= 8 && c + 8 >= n) || (r + 8 >= n && c <= 8);
   f = f || r == 6 || c == 6;
   if (v >= 7)
      f = f || (r <= 5 && c + 11 >= n && c + 9 <= n)
            || (c <= 5 && r + 11 >= n && r + 9 <= n);
   AlignParams ap = alignParams(v);
   for (Integer i = 0; i < 7; i = i + 1)
      for (Integer j = 0; j < 7; j = j + 1) begin
         Bool valid = fromInteger(i) < ap.count && fromInteger(j) < ap.count
                      && !(i == 0 && j == 0)
                      && !(i == 0 && fromInteger(j) + 1 == ap.count)
                      && !(j == 0 && fromInteger(i) + 1 == ap.count);
         Bool rn = r + 2 >= ap.pos[i] && r <= ap.pos[i] + 2;
         Bool cn = c + 2 >= ap.pos[j] && c <= ap.pos[j] + 2;
         f = f || (valid && rn && cn);
      end
   return f;
endfunction

// True if the mask inverts module (r, c).
// x mod 3 for an 8-bit value: 4 = 1 (mod 3), so add the four base-4 digits (0..12) and reduce.
function UInt#(4) mod3(Bit#(8) x);
   UInt#(4) s = unpack(zeroExtend(x[1:0])) + unpack(zeroExtend(x[3:2]))
              + unpack(zeroExtend(x[5:4])) + unpack(zeroExtend(x[7:6]));
   return (s >= 12) ? 0 : (s >= 9) ? s - 9 : (s >= 6) ? s - 6 : (s >= 3) ? s - 3 : s;
endfunction

// Same function as the textbook masks, computed from the residues of r and c
// (no multiplier, no dividers): (r*c)%2 = r0&c0, (r*c)%3 = (r%3 * c%3)%3,
// (c/3)%2 = c0 ^ (c%3)%2 because 3q and q have the same parity.
function Bool maskInv(Bit#(3) m, Coord r, Coord c);
   Bit#(8)  rb = pack(r);
   Bit#(8)  cb = pack(c);
   Bit#(1)  r0 = rb[0];
   Bit#(1)  c0 = cb[0];
   UInt#(4) r3 = mod3(rb);
   UInt#(4) c3 = mod3(cb);
   UInt#(4) t  = r3 + c3;
   UInt#(4) s3 = (t >= 3) ? t - 3 : t;               // (r + c) % 3
   UInt#(4) p  = r3 * c3;
   UInt#(4) q3 = (p >= 3) ? p - 3 : p;               // (r * c) % 3
   Bit#(1)  rc0 = r0 & c0;                           // (r * c) % 2
   Bit#(4)  c3b = pack(c3);
   Bit#(4)  q3b = pack(q3);
   Bit#(1)  q30 = q3b[0];
   case (m)
      0: return r0 == c0;
      1: return r0 == 0;
      2: return c3 == 0;
      3: return s3 == 0;
      4: return (rb[1] ^ c0 ^ c3b[0]) == 0;
      5: return rc0 == 0 && q3 == 0;
      6: return (rc0 ^ q30) == 0;
      default: return ((r0 ^ c0) ^ q30) == 0;
   endcase
endfunction

// Position of format bit i (0..14) of copy 0 or 1.
function Tuple2#(Coord, Coord) fmtPos(Coord n, Bool second, UInt#(4) i);
   Coord r = 0; Coord c = 0;
   Coord ii = zeroExtend(i);
   if (!second) begin
      if (i <= 5)      begin r = ii;      c = 8; end
      else if (i == 6) begin r = 7;       c = 8; end
      else if (i == 7) begin r = 8;       c = 8; end
      else if (i == 8) begin r = 8;       c = 7; end
      else             begin r = 8;       c = 14 - ii; end
   end
   else begin
      if (i <= 7)      begin r = 8;       c = n - 1 - ii; end
      else if (i == 8) begin r = n - 7;   c = 8; end
      else             begin r = n - 15 + ii; c = 8; end
   end
   return tuple2(r, c);
endfunction

typedef enum { Idle, Chk, FmtRd, FmtSrch, FmtDec, Rd, BInit, Syn, BmInit,
               BmD, BmU0, BmU, Om, Chn, Cor, Fin } St deriving (Bits, Eq, FShow);

typedef enum { PMode, PCnt, PGi, PGrp } PSt deriving (Bits, Eq, FShow);

// Characters in the next payload group and the number of bits they take, from the
// characters still to come: numeric 3/2/1 chars = 10/7/4 bits, alphanumeric 2/1 = 11/6, byte 1 = 8.
function Tuple2#(UInt#(2), UInt#(6)) groupParams(Bit#(2) md, UInt#(16) c);
   UInt#(2) g = 1;
   UInt#(6) nb = 8;
   if (md == 0) begin
      g  = (c >= 3) ? 3 : truncate(c);
      nb = (g == 3) ? 10 : (g == 2) ? 7 : 4;
   end
   else if (md == 1) begin
      g  = (c >= 2) ? 2 : 1;
      nb = (g == 2) ? 11 : 6;
   end
   return tuple2(g, nb);
endfunction

(* synthesize *)
module mkQRDecoder (QRDecoder);

   // ---- control / format
   Reg#(St)        st      <- mkReg(Idle);
   Reg#(Bool)      failedR <- mkReg(False);
   Reg#(Bool)      doneR   <- mkReg(False);
   Reg#(Coord)     nR      <- mkRegU;
   Reg#(UInt#(6))  ver     <- mkRegU;
   Reg#(Bit#(3))   mk      <- mkRegU;
   Reg#(BlockParams) bp    <- mkRegU;
   Reg#(UInt#(6))  fi      <- mkRegU;      // format read index issued
   Reg#(Bool)      rpend   <- mkReg(False); // a response arrives this cycle
   Reg#(UInt#(6))  rpi     <- mkRegU;
   Reg#(Bool)      rmask   <- mkRegU;      // mask bit of the module requested last cycle
   Reg#(Bit#(15))  fa      <- mkRegU;
   Reg#(Bit#(15))  fb      <- mkRegU;
   Reg#(UInt#(6))  sk      <- mkRegU;
   Reg#(UInt#(4))  bda     <- mkRegU;
   Reg#(UInt#(4))  bdb     <- mkRegU;
   Reg#(Bit#(5))   bka     <- mkRegU;
   Reg#(Bit#(5))   bkb     <- mkRegU;

   // ---- bitmap walker and codeword store
   Reg#(Coord)     wr      <- mkRegU;
   Reg#(Coord)     wc      <- mkRegU;
   Reg#(Bool)      wup     <- mkRegU;
   Reg#(Bool)      wleft   <- mkRegU;      // candidate is the left module of its pair
   Reg#(UInt#(15)) ibits   <- mkRegU;
   Reg#(UInt#(12)) kcnt    <- mkRegU;
   Reg#(UInt#(3))  bcnt    <- mkRegU;
   Reg#(Bit#(8))   sh      <- mkRegU;
   RegFile#(UInt#(12), Bit#(8)) cw <- mkRegFile(0, 3705);

   // ---- per-block Reed-Solomon state
   Reg#(UInt#(7))  blk     <- mkRegU;
   Reg#(UInt#(8))  bdR     <- mkRegU;      // data bytes of this block
   Reg#(UInt#(8))  mR      <- mkRegU;      // block length
   Reg#(UInt#(8))  bi      <- mkRegU;
   Reg#(UInt#(12)) kk      <- mkRegU;
   Vector#(30, Reg#(Bit#(8))) syn <- replicateM(mkRegU);
   Vector#(16, Reg#(Bit#(8))) lam <- replicateM(mkRegU);
   Vector#(16, Reg#(Bit#(8))) bs  <- replicateM(mkRegU);   // x^k * B(x)
   Vector#(16, Reg#(Bit#(8))) om  <- replicateM(mkRegU);
   Reg#(UInt#(5))  lr      <- mkRegU;
   Reg#(Bit#(8))   bb      <- mkRegU;
   Reg#(UInt#(5))  nn      <- mkRegU;
   Reg#(Bit#(8))   dd      <- mkRegU;
   Reg#(Bit#(8))   coef    <- mkRegU;
   Reg#(UInt#(5))  bi2     <- mkRegU;
   Reg#(UInt#(5))  oi      <- mkRegU;
   Reg#(UInt#(5))  oj      <- mkRegU;
   Reg#(UInt#(8))  cp      <- mkRegU;
   Vector#(15, Reg#(UInt#(8))) errPos <- replicateM(mkRegU);
   Vector#(15, Reg#(Bit#(8)))  errVal <- replicateM(mkRegU);
   Reg#(UInt#(5))  ecnt    <- mkRegU;
   Reg#(UInt#(5))  eptr    <- mkRegU;

   // ---- payload parser and output
   Reg#(PSt)       pst     <- mkRegU;
   Reg#(Bit#(2))   pmodeSel <- mkRegU;     // 0 numeric, 1 alnum, 2 byte
   Reg#(UInt#(16)) cnt     <- mkRegU;
   Reg#(UInt#(2))  gR      <- mkRegU;      // characters in the next group (from cnt, one step ahead)
   Reg#(UInt#(6))  nbR     <- mkRegU;      // bits of the next group
   Reg#(Bit#(32))  pbuf     <- mkRegU;
   Reg#(UInt#(6))  have    <- mkRegU;
   Reg#(Bool)      pdone   <- mkRegU;
   Reg#(Bool)      allPushed <- mkRegU;
   Vector#(3, Reg#(Bit#(8))) gq <- replicateM(mkRegU);
   Reg#(UInt#(2))  gn      <- mkRegU;
   Reg#(Bool)      pendV   <- mkReg(False);
   Reg#(Bit#(8))   pendD   <- mkRegU;
   Reg#(Bool)      oV      <- mkReg(False);
   Reg#(OutByte)   oQ      <- mkRegU;
   Reg#(Bool)      lastQ   <- mkRegU;

   // ---- wires from the methods
   RWire#(Coord)   startW  <- mkRWire;
   PulseWire       reqTaken <- mkPulseWire;
   Wire#(Bit#(1))  respW   <- mkDWire(0);
   PulseWire       takenW  <- mkPulseWire;

   // ---- combinational request generation
   Bool allIssued = ibits == (zeroExtend(bp.total) << 3);
   Bool funcHere  = isFunc(ver, nR, wr, wc);
   Bool wantFmt   = st == FmtRd && fi < 30;
   Bool wantRd    = st == Rd && !allIssued && !funcHere;
   Bool second    = fi >= 15;
   UInt#(4) fidx  = truncate(second ? fi - 15 : fi);
   Tuple2#(Coord, Coord) fpos = fmtPos(nR, second, fidx);
   Tuple2#(Coord, Coord) reqRC = (st == FmtRd) ? fpos : tuple2(wr, wc);

   // next kk for the block read order (see report: interleave stepping)
   function UInt#(12) nextKk();
      UInt#(12) n  = zeroExtend(bp.nb);
      UInt#(12) n2 = zeroExtend(bp.n2);
      UInt#(8)  d1 = zeroExtend(bp.d1);
      Bool longBlk = blk >= bp.n1;
      UInt#(12) r = kk + n;
      if (bi + 1 == d1) r = longBlk ? kk + n2 : kk + n + n2;
      return r;
   endfunction

   // Characters of one payload group: (malformed?, chars).
   function Tuple2#(Bool, Vector#(3, Bit#(8))) makeChars(Bit#(2) md, UInt#(2) g, UInt#(11) v);
      Vector#(3, Bit#(8)) c = replicate(0);
      Bool bad = False;
      // division by a constant as multiply and shift (exact for every v in 0..2047)
      UInt#(24) vv  = zeroExtend(v);
      UInt#(11) t10 = truncate((vv * 1639) >> 14);   // v / 10
      UInt#(11) d2  = truncate((vv * 1311) >> 17);   // v / 100
      UInt#(11) d0  = v - t10 * 10;                  // v % 10
      UInt#(11) d1  = t10 - d2 * 10;                 // (v / 10) % 10
      UInt#(11) q   = truncate((vv * 1457) >> 16);   // v / 45
      UInt#(11) r   = v - q * 45;                    // v % 45
      if (md == 0) begin
         if (g == 3)      begin bad = v > 999; c[0] = 48 + truncate(pack(d2)); c[1] = 48 + truncate(pack(d1)); c[2] = 48 + truncate(pack(d0)); end
         else if (g == 2) begin bad = v > 99;  c[0] = 48 + truncate(pack(d1)); c[1] = 48 + truncate(pack(d0)); end
         else             begin bad = v > 9;   c[0] = 48 + truncate(pack(d0)); end
      end
      else if (md == 1) begin
         if (g == 2) begin bad = v > 2024; c[0] = alnumChar(truncate(q)); c[1] = alnumChar(truncate(r)); end
         else        begin bad = v > 44;   c[0] = alnumChar(truncate(v)); end
      end
      else c[0] = truncate(pack(v));
      return tuple2(bad, c);
   endfunction

   Vector#(32, Bit#(15)) fmtTbl = genWith(formatCodeword);

   (* fire_when_enabled, no_implicit_conditions *)
   rule step;
      St   stN   = st;
      Bool fail  = False;
      Bool pushV = False;
      Bit#(8) pushB = 0;
      Bool finish = False;

      // ================= start =================
      if (startW.wget matches tagged Valid .sz) begin
         nR <= sz;
         failedR <= False;
         doneR   <= False;
         stN = Chk;
         pst <= PMode; have <= 0; pbuf <= 0; pdone <= False; allPushed <= False;
         gn <= 0; pendV <= False; oV <= False; lastQ <= False; rpend <= False;
      end

      else begin
      // ================= main FSM =================
      case (st)
         Chk: begin
            Bool okN = nR >= 21 && nR <= 177 && ((nR - 17) & 3) == 0;
            if (okN) begin
               ver <= truncate((nR - 17) >> 2);
               fi <= 0; fa <= 0; fb <= 0;
               stN = FmtRd;
            end
            else fail = True;
         end

         FmtRd: begin
            // issue
            if (reqTaken) fi <= fi + 1;
            rpend <= reqTaken;
            rpi   <= fi;
            // consume the previous request's answer
            if (rpend) begin
               if (rpi < 15) begin
                  Bit#(15) t = fa; t[rpi] = respW; fa <= t;
               end
               else begin
                  Bit#(15) t = fb; t[rpi - 15] = respW; fb <= t;
               end
            end
            if (fi == 30 && !rpend) begin
               sk <= 0; bda <= 15; bdb <= 15; bka <= 0; bkb <= 0;
               stN = FmtSrch;
            end
         end

         FmtSrch: begin
            Bit#(15) cwv = fmtTbl[sk];
            UInt#(4) da = countOnes(fa ^ cwv);
            UInt#(4) db = countOnes(fb ^ cwv);
            if (da < bda) begin bda <= da; bka <= truncate(pack(sk)); end
            if (db < bdb) begin bdb <= db; bkb <= truncate(pack(sk)); end
            sk <= sk + 1;
            if (sk == 31) stN = FmtDec;
         end

         FmtDec: begin
            Bool useA = bda <= bdb;
            UInt#(4) d = useA ? bda : bdb;
            Bit#(5)  k = useA ? bka : bkb;
            if (d > 3) fail = True;
            else begin
               mk <= k[2:0];
               bp <= blockParams(ver, k[4:3]);
               wr <= nR - 1; wc <= nR - 1; wup <= True; wleft <= False;
               ibits <= 0; kcnt <= 0; bcnt <= 0;
               stN = Rd;
            end
         end

         Rd: begin
            // issue / skip, advance the walker
            Bool adv = !allIssued && (reqTaken || funcHere);
            if (reqTaken) ibits <= ibits + 1;
            if (adv) begin
               if (!wleft) begin
                  wc <= wc - 1; wleft <= True;
               end
               else begin
                  wleft <= False;
                  if (wup && wr == 0)           begin wup <= False; wc <= (wc == 7) ? 5 : wc - 1; end
                  else if (!wup && wr == nR - 1) begin wup <= True;  wc <= (wc == 7) ? 5 : wc - 1; end
                  else begin
                     wc <= wc + 1;
                     wr <= wup ? wr - 1 : wr + 1;
                  end
               end
            end
            rpend <= reqTaken;
            rmask <= maskInv(mk, wr, wc);
            // consume
            if (rpend) begin
               Bit#(1) b = respW ^ (rmask ? 1 : 0);
               Bit#(8) nb8 = {sh[6:0], b};
               sh <= nb8;
               bcnt <= bcnt + 1;
               if (bcnt == 7) begin
                  cw.upd(kcnt, nb8);
                  kcnt <= kcnt + 1;
                  if (kcnt + 1 == bp.total) begin blk <= 0; stN = BInit; end
               end
            end
         end

         BInit: begin
            UInt#(8) d = zeroExtend(bp.d1) + ((blk >= bp.n1) ? 1 : 0);
            bdR <= d;
            mR  <= d + zeroExtend(bp.ecLen);
            kk  <= zeroExtend(blk);
            bi  <= 0;
            for (Integer j = 0; j < 30; j = j + 1) syn[j] <= 0;
            stN = Syn;
         end

         Syn: begin
            Bit#(8) byt = cw.sub(kk);
            for (Integer j = 0; j < 30; j = j + 1)
               if (fromInteger(j) < bp.ecLen)
                  syn[j] <= gmul(alphaPow(j), syn[j]) ^ byt;
            kk <= nextKk();
            bi <= bi + 1;
            if (bi + 1 == mR) stN = BmInit;
         end

         BmInit: begin
            Bool allZero = True;
            for (Integer j = 0; j < 30; j = j + 1)
               if (fromInteger(j) < bp.ecLen && syn[j] != 0) allZero = False;
            if (allZero) begin
               kk <= zeroExtend(blk); bi <= 0; eptr <= 0;
               stN = Cor;
            end
            else begin
               // lam = 1, bs = x^k * B with B = 1, k = 1
               for (Integer j = 0; j < 16; j = j + 1) begin
                  lam[j] <= (j == 0) ? 1 : 0;
                  bs[j]  <= (j == 1) ? 1 : 0;
                  om[j]  <= 0;
               end
               lr <= 0; bb <= 1; nn <= 0; dd <= 0; bi2 <= 0;
               stN = BmD;
            end
         end

         // discrepancy d = sum_{i=0..L} lam[i] * S[n-i], one term per cycle
         BmD: begin
            Bit#(8) term = gmul(lam[bi2], syn[nn - bi2]);
            dd <= dd ^ term;
            if (bi2 == lr) stN = BmU0;
            else bi2 <= bi2 + 1;
         end

         BmU0: begin
            coef <= gmul(dd, gfInv(bb));
            stN = BmU;
         end

         // lam <- lam + coef * bs, all coefficients at once
         BmU: begin
            Bool grow = (dd != 0) && (zeroExtend(lr) * 2 <= (UInt#(6)'(zeroExtend(nn))));
            UInt#(5) lnew = nn + 1 - lr;
            for (Integer j = 0; j < 16; j = j + 1) begin
               if (dd != 0) lam[j] <= lam[j] ^ gmul(coef, bs[j]);
               if (grow) bs[j] <= (j == 0) ? 0 : lam[max(j - 1, 0)];   // x * old lam
               else      bs[j] <= (j == 0) ? 0 : bs[max(j - 1, 0)];    // x * bs
            end
            if (grow) begin
               bb <= dd; lr <= lnew;
               if (lnew > (bp.ecLen >> 1)) fail = True;
            end
            if (zeroExtend(nn) + 1 == bp.ecLen) begin
               oi <= 0; oj <= 0;
               stN = Om;
            end
            else begin
               nn <= nn + 1; dd <= 0; bi2 <= 0;
               stN = BmD;
            end
         end

         // evaluator omega = S * lam mod x^L, serial
         Om: begin
            om[oi] <= om[oi] ^ gmul(syn[oj], lam[oi - oj]);
            if (oj == oi) begin
               oj <= 0;
               if (oi + 1 >= lr) begin
                  cp <= 0; ecnt <= 0;
                  stN = Chn;
               end
               else oi <= oi + 1;
            end
            else oj <= oj + 1;
         end

         // Chien search + Forney, one position per cycle.  At step p the registers
         // hold lam_i * alpha^(-i p) and om_i * alpha^(-i p).
         Chn: begin
            Bit#(8) ev = 0; Bit#(8) od = 0; Bit#(8) ws = 0;
            for (Integer j = 0; j < 16; j = j + 1) begin
               if (j % 2 == 0) ev = ev ^ lam[j]; else od = od ^ lam[j];
               ws = ws ^ om[j];
               lam[j] <= gmul(lam[j], alphaInvPow(j));
               om[j]  <= gmul(om[j],  alphaInvPow(j));
            end
            UInt#(5) ecN = ecnt;
            if (ev == od) begin
               if (od == 0 || ecnt == 15) fail = True;
               else begin
                  errPos[ecnt] <= cp;
                  errVal[ecnt] <= gmul(ws, gfInv(od));
                  ecN = ecnt + 1;
               end
            end
            ecnt <= ecN;
            if (cp + 1 == mR) begin
               if (ecN != lr) fail = True;
               else begin
                  kk <= zeroExtend(blk); bi <= 0; eptr <= ecN;
                  stN = Cor;
               end
            end
            else cp <= cp + 1;
         end

         Cor: begin
            Bit#(8) byt = cw.sub(kk);
            UInt#(8) p = mR - 1 - bi;
            Bool hit = eptr != 0 && errPos[eptr - 1] == p;
            Bit#(8) fx = hit ? byt ^ errVal[eptr - 1] : byt;
            Bool canPush = pdone || have <= 24;
            if (canPush) begin
               pushV = True; pushB = fx;
               kk <= nextKk();
               bi <= bi + 1;
               if (hit) eptr <= eptr - 1;
               if (bi + 1 == bdR) begin
                  if (zeroExtend(blk) + 1 == bp.nb) begin
                     allPushed <= True; stN = Fin;
                  end
                  else begin
                     blk <= blk + 1; stN = BInit;
                  end
               end
            end
         end

         default: begin end
      endcase

      // ================= payload parser / output =================
      Bit#(32) pbufN = pbuf;
      UInt#(6) haveN = have;
      Bool     pendVN = pendV;
      Bit#(8)  pendDN = pendD;
      Bool     oVN = oV;
      OutByte  oQN = oQ;
      Bool     lastQN = lastQ;
      Bool     pdoneN = pdone;
      Bool     canEmit = !pendV || !oV;

      if (st != Idle) begin
         if (gn > 0) begin
            if (canEmit) begin
               if (pendV) begin oVN = True; oQN = OutByte { data: pendD, last: False }; end
               pendVN = True; pendDN = gq[0];
               gq[0] <= gq[1]; gq[1] <= gq[2]; gn <= gn - 1;
            end
         end
         else if (!pdone) begin
            case (pst)
               PMode: begin
                  if (have >= 4) begin
                     Bit#(4) m = truncate(pbuf >> pack(have - 4));
                     haveN = haveN - 4;
                     case (m)
                        0: pdoneN = True;
                        1: begin pmodeSel <= 0; pst <= PCnt; end
                        2: begin pmodeSel <= 1; pst <= PCnt; end
                        4: begin pmodeSel <= 2; pst <= PCnt; end
                        default: fail = True;
                     endcase
                  end
                  else if (allPushed) pdoneN = True;
               end
               PCnt: begin
                  UInt#(6) w = 8;
                  if (pmodeSel == 0)      w = (ver <= 9) ? 10 : (ver <= 26) ? 12 : 14;
                  else if (pmodeSel == 1) w = (ver <= 9) ? 9  : (ver <= 26) ? 11 : 13;
                  else                    w = (ver <= 9) ? 8  : 16;
                  if (have >= w) begin
                     Bit#(32) raw = (pbuf >> pack(have - w)) & ((32'd1 << pack(w)) - 1);
                     cnt <= unpack(truncate(raw));
                     haveN = haveN - w;
                     pst <= PGi;
                  end
                  else if (allPushed) fail = True;
               end
               // one cycle per segment: group size and width for the first group
               PGi: begin
                  match {.g0, .nb0} = groupParams(pmodeSel, cnt);
                  gR <= g0; nbR <= nb0;
                  pst <= PGrp;
               end
               PGrp: begin
                  if (cnt == 0) pst <= PMode;
                  else begin
                     UInt#(2) g  = gR;
                     UInt#(6) nb = nbR;
                     if (have >= nb) begin
                        Bit#(32) raw = (pbuf >> pack(have - nb)) & ((32'd1 << pack(nb)) - 1);
                        match {.bad, .chars} = makeChars(pmodeSel, g, unpack(truncate(raw)));
                        if (bad) fail = True;
                        else begin
                           for (Integer j = 0; j < 3; j = j + 1) gq[j] <= chars[j];
                           gn <= g;
                           UInt#(16) cn = cnt - zeroExtend(g);
                           cnt <= cn;
                           match {.g1, .nb1} = groupParams(pmodeSel, cn);   // next group, ready for the next step
                           gR <= g1; nbR <= nb1;
                           haveN = haveN - nb;
                        end
                     end
                     else if (allPushed) fail = True;
                  end
               end
            endcase
         end
         else if (allPushed && !lastQ) begin
            // payload finished and every block verified: release the last byte
            if (pendV) begin
               if (!oV) begin
                  oVN = True; oQN = OutByte { data: pendD, last: True };
                  pendVN = False; lastQN = True;
               end
            end
            else if (!oV) finish = True;
         end
         if (pdoneN != pdone) begin end

         // new byte from the corrector
         if (pushV && !pdone) begin
            pbufN = (pbufN << 8) | zeroExtend(pushB);
            haveN = haveN + 8;
         end
      end

      if (takenW) begin
         oVN = False;
         if (oQ.last) finish = True;
      end

      if (fail) oVN = False;
      pbuf <= pbufN; have <= haveN; pdone <= pdoneN;
      pendV <= pendVN; pendD <= pendDN;
      oV <= oVN; oQ <= oQN; lastQ <= lastQN;

      if (fail) begin
         failedR <= True; stN = Idle;
      end
      else if (finish) begin
         doneR <= True; stN = Idle;
      end
      end   // else (no start)
      st <= stN;
   endrule

   // ================= interface =================
   method Action start(Coord size) if (st == Idle);
      startW.wset(size);
   endmethod

   method ActionValue#(OutByte) getByte() if (oV);
      takenW.send;
      return oQ;
   endmethod

   method Bool failed = failedR;
   method Bool done   = doneR;

   interface MemPort mem;
      method ActionValue#(Tuple2#(Coord, Coord)) req() if (wantFmt || wantRd);
         reqTaken.send;
         return reqRC;
      endmethod
      method Action resp(Bit#(1) b);
         respW <= b;
      endmethod
   endinterface

endmodule

endpackage