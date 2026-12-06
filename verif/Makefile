# Lockstep RTL-vs-golden-model tests for pe_core.
# Run:  make            (all tests)
#       make TESTCASE=test_random_lockstep SEEDS=50
SIM ?= icarus
TOPLEVEL_LANG ?= verilog
SRC_DIR = $(PWD)/../src
VERILOG_SOURCES = $(SRC_DIR)/pe_core.v $(SRC_DIR)/pe_engine.v
TOPLEVEL = pe_core
COCOTB_TOPLEVEL = pe_core
MODULE = test_core
COCOTB_TEST_MODULES = test_core
COMPILE_ARGS += -g2005
include $(shell cocotb-config --makefiles)/Makefile.sim
