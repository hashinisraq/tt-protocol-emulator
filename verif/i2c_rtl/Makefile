# Full chip (SPI host) driving the third-party RTL I2C target.  Run: make
SIM ?= icarus
TOPLEVEL_LANG ?= verilog
SRC = $(PWD)/../../src
TP  = $(PWD)/../third_party/i2cSlave
VERILOG_SOURCES = $(SRC)/project.v $(SRC)/pe_host_spi.v $(SRC)/pe_core.v $(SRC)/pe_engine.v \
                  $(TP)/i2cSlave.v $(TP)/serialInterface.v $(TP)/registerInterface.v \
                  $(PWD)/tb_i2c.v
COMPILE_ARGS += -I$(TP)
TOPLEVEL = tb_i2c
COCOTB_TOPLEVEL = tb_i2c
MODULE = test_i2c_rtl
COCOTB_TEST_MODULES = test_i2c_rtl
include $(shell cocotb-config --makefiles)/Makefile.sim
