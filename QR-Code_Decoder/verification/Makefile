# make test      everything the spec asks for (section 5), Bluesim only:
#                  contract  C5: implicit conditions on start/getByte in the generated Verilog
#                  unit      exhaustive unit tests: GF multiplier (2^16), masks, function map, format-bit positions
#                  required  the section 5.3 list through the whole decoder (~1500 symbols) -> coverage.txt
#                  format    exhaustive format information: all 2^15 values in both copies (FMT_STEP=1)
#                  corpus    the 2560-symbol random-damage corpus (every EVERY-th file)
#                  sample    the handout's TbSample
# make quick     the same with FMT_STEP=32 and EVERY=12 (a few minutes instead of the full run)
# Needs: g++, python3, bsc on PATH.  The C++ decoder is the reference model for every expected value.
SHELL  := /bin/bash
.SHELLFLAGS := -o pipefail -c
BSC    ?= bsc
BSV    := ../bsv
BDIR   := build
EVERY  ?= 3
FMT_STEP ?= 1
SEED   ?= 2026
RES    := results
RTLSRC := $(BSV)/QRDecoder.bsv $(BSV)/QRTypes.bsv $(BSV)/QRTables.bsv
export QR_BSV := $(abspath $(BSV))

.PHONY: test quick clean-results contract verilog unit required format corpus sample clean
test: clean-results contract unit required format corpus sample
	@echo; echo "================ verification summary ================"; cat $(RES)/summary.txt
	@echo "ALL STAGES PASSED"
quick:
	$(MAKE) test FMT_STEP=32 EVERY=12
clean-results:
	rm -rf $(RES) && mkdir -p $(RES)

# ------------------------------------------------------------------ reference model and benches
decoder: decoder.cpp decoder.h
	g++ -O2 -std=c++17 -o decoder decoder.cpp

$(BDIR)/tbreg: $(RTLSRC) TbReg.bsv
	mkdir -p $(BDIR)/reg
	$(BSC) -sim -p $(BSV):+ -bdir $(BDIR)/reg -simdir $(BDIR)/reg -info-dir $(BDIR)/reg -u -g mkTbReg TbReg.bsv
	$(BSC) -sim -bdir $(BDIR)/reg -simdir $(BDIR)/reg -info-dir $(BDIR)/reg -e mkTbReg -o $(BDIR)/tbreg

$(BDIR)/tbunit: $(RTLSRC) TbUnit.bsv
	mkdir -p $(BDIR)/unit
	$(BSC) -sim -p $(BSV):+ -bdir $(BDIR)/unit -simdir $(BDIR)/unit -info-dir $(BDIR)/unit -u -g mkTbUnit TbUnit.bsv
	$(BSC) -sim -bdir $(BDIR)/unit -simdir $(BDIR)/unit -info-dir $(BDIR)/unit -e mkTbUnit -o $(BDIR)/tbunit

$(BDIR)/tbsample: $(RTLSRC) $(BSV)/TbSample.bsv
	mkdir -p $(BDIR)/sample
	$(BSC) -sim -p $(BSV):+ -bdir $(BDIR)/sample -simdir $(BDIR)/sample -info-dir $(BDIR)/sample -u -g mkTbSample $(BSV)/TbSample.bsv
	$(BSC) -sim -bdir $(BDIR)/sample -simdir $(BDIR)/sample -info-dir $(BDIR)/sample -e mkTbSample -o $(BDIR)/tbsample

# ------------------------------------------------------------------ stages
# the Verilog bsc generates from QRDecoder.bsv (also the input for Design Compiler): build/verilog/mkQRDecoder.v
verilog: $(BDIR)/verilog/mkQRDecoder.v
$(BDIR)/verilog/mkQRDecoder.v: $(RTLSRC)
	mkdir -p $(BDIR)/verilog
	$(BSC) -verilog -p $(BSV):+ -bdir $(BDIR)/verilog -vdir $(BDIR)/verilog -info-dir $(BDIR)/verilog -u -g mkQRDecoder $(BSV)/QRDecoder.bsv

# spec C5: start / getByte (and mem.req) keep their implicit conditions
contract: $(BDIR)/verilog/mkQRDecoder.v
	@mkdir -p $(RES)
	./check_contract.sh $(BSV)/QRDecoder.bsv $(BDIR)/verilog/mkQRDecoder.v
	@echo "contract  : C5 ok (RDY_start, RDY_getByte, RDY_mem_req are real conditions); C4 request range checked by TbReg in every stage" >> $(RES)/summary.txt

# spec 5.2: units with few inputs are tested on every input
unit: $(BDIR)/tbunit
	@mkdir -p $(RES)
	rm -rf run_unit; mkdir run_unit
	python3 gen_vectors.py units run_unit
	(cd run_unit && ../$(BDIR)/tbunit > sim.log || true); ./check_sim.sh run_unit
	@echo "unit      : $$(./count_pass.sh run_unit) unit tests (gmul 65536 pairs, masks, 477320 function-map modules, 1200 format positions)" >> $(RES)/summary.txt

# spec 5.3: the required list, whole decoder, back-to-back decodes, random getByte stalls, C1-C3 checked by TbReg
required: $(BDIR)/tbreg decoder
	@mkdir -p $(RES)
	rm -rf run_required; mkdir run_required
	python3 gen_vectors.py required run_required $(SEED)
	@set -e; for d in run_required/required_*; do \
	  (cd $$d && ../../$(BDIR)/tbreg > sim.log || true); ./check_sim.sh $$d; \
	done
	@cp run_required/coverage.txt $(RES)/coverage.txt
	@echo "required  : $$(./count_pass.sh run_required/required_*) symbols (coverage: $(RES)/coverage.txt)" >> $(RES)/summary.txt

# spec 5.2: the format decoder has 2^15 inputs - all are run (same 15 bits in both copies), one 120-symbol chunk at a time
format: $(BDIR)/tbreg decoder
	@mkdir -p $(RES)
	@n=$$(python3 gen_vectors.py format-count $(FMT_STEP)); echo "format information: $$n chunks of 120 symbols"; tot=0; \
	 : > $(RES)/format.log; \
	 for i in $$(seq 0 $$((n-1))); do \
	   rm -rf run_format; python3 gen_vectors.py format run_format $$i $(FMT_STEP) || exit 1; \
	   (cd run_format && ../$(BDIR)/tbreg > sim.log || true); \
	   ./check_sim.sh run_format >> $(RES)/format.log || { cat $(RES)/format.log | tail -20; exit 1; }; \
	   tot=$$((tot + $$(./count_pass.sh run_format))); \
	 done; rm -rf run_format; \
	 echo "format    : $$tot format-information values (step $(FMT_STEP); 32768 = all 2^15)" >> $(RES)/summary.txt; \
	 echo "format information: $$tot values passed"

# random-damage symbol corpus; expected value = C++ decoder's message, or `failed` where it fails
corpus: $(BDIR)/tbreg decoder
	@mkdir -p $(RES)
	@[ -d software-tests ] || ./generate_corpus.sh
	rm -rf run_corpus; mkdir -p run_corpus
	python3 make_tests.py run_corpus --every $(EVERY)
	@set -e; for d in run_corpus/corpus_*; do \
	  (cd $$d && ../../$(BDIR)/tbreg > sim.log || true); ./check_sim.sh $$d; \
	done
	@echo "corpus    : $$(./count_pass.sh run_corpus/corpus_*) symbols (every $(EVERY)th file)" >> $(RES)/summary.txt

# the handout example: must print HELLO CAD FOR VLSI with `last` on the final byte
sample: $(BDIR)/tbsample
	@mkdir -p $(RES)
	$(BDIR)/tbsample | tee $(BDIR)/sample.log
	@got=$$(grep '^byte:' $(BDIR)/sample.log | awk '{print $$2}' | tr -d '\n'); \
	 want=$$(printf 'HELLO CAD FOR VLSI' | od -An -tx1 | tr -d ' \n'); \
	 [ "$$got" = "$$want" ] && grep -q '<- last' $(BDIR)/sample.log && echo "sample: OK" \
	 || { echo "sample: WRONG OUTPUT (got $$got)"; exit 1; }
	@echo "sample    : handout TbSample ok ($$(grep -i cycle $(BDIR)/sample.log | tail -1))" >> $(RES)/summary.txt

clean:
	rm -rf $(BDIR) run run_* $(RES) decoder __pycache__
