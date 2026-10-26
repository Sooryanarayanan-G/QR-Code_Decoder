# make test : generate vectors, build the Bluesim bench against ../bsv, run suites
BSC ?= bsc
SEEDS ?= 1 2 3 4 5 6
NTESTS ?= 100
BDIR = build
BSV = ../bsv
all: test
$(BDIR)/tbreg: $(BSV)/QRDecoder.bsv TbReg.bsv
	mkdir -p $(BDIR)
	$(BSC) -sim -p $(BSV):+ -bdir $(BDIR) -simdir $(BDIR) -u -g mkTbReg TbReg.bsv
	$(BSC) -sim -bdir $(BDIR) -simdir $(BDIR) -e mkTbReg -o $(BDIR)/tbreg
test: $(BDIR)/tbreg
	@set -e; for s in $(SEEDS); do \
	  mkdir -p run_$$s; PYTHONPATH=. python3 gen_tests.py $$s $(NTESTS) run_$$s; \
	  (cd run_$$s && ../$(BDIR)/tbreg > sim.log; tail -1 sim.log; grep -c PASS sim.log | sed 's/^/  PASS lines: /'; ! grep -q FAIL sim.log); \
	done
	@set -e; for p in 0 1 2; do mkdir -p run_sw$$p; PYTHONPATH=. python3 gen_tests.py 9$$p 60 run_sw$$p sweep$$p; \
	  (cd run_sw$$p && ../$(BDIR)/tbreg > sim.log; tail -1 sim.log; ! grep -q FAIL sim.log); done
	@echo ALL SUITES PASSED
clean:
	rm -rf $(BDIR) run_*
