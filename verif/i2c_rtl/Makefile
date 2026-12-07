# Full chip (SPI host) driving the third-party RTL I2C target.  Run: make
# The OpenCores i2cSlave is not part of this repository (local check only): put
# i2cSlave.v, serialInterface.v, registerInterface.v, i2cSlave_define.v and timescale.v
# into verif/third_party/i2cSlave/ first.
SIM ?= icarus
TOPLEVEL_LANG ?= verilog
SRC = $(PWD)/../../src
TP  = $(PWD)/../third_party/i2cSlave
VERILOG_SOURCES = $(SRC)/project.v $(SRC)/pe_host_spi.v $(SRC)/pe_core.v $(SRC)/pe_engine.v \
                  $(TP)/i2cSlave.v $(TP)/serialInterface.v $(TP)/registerInterface.v \
                  $(PWD)/tb_i2c.v
ifeq ($(wildcard $(TP)/i2cSlave.v),)
$(error OpenCores i2cSlave not found in $(TP): see the comment at the top of this Makefile)
endif
COMPILE_ARGS += -I$(TP)
TOPLEVEL = tb_i2c
COCOTB_TOPLEVEL = tb_i2c
MODULE = test_i2c_rtl
COCOTB_TEST_MODULES = test_i2c_rtl
include $(shell cocotb-config --makefiles)/Makefile.sim
