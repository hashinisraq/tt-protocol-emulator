`default_nettype none
`timescale 1ns / 1ps
// Full chip + third-party RTL I2C target (OpenCores i2cSlave, address 0x3C)
// on an open-drain bus with pull-ups: SDA = uio[0], SCL = uio[1].
module tb_i2c ();
  initial begin
    $dumpfile("tb_i2c.fst");
    $dumpvars(0, tb_i2c);
    #1;
  end
  reg  clk;
  reg  rst_n;
  reg  ena;
  reg  [7:0] ui_in;
  wire [7:0] uo_out, uio_out, uio_oe;

  tri1 sda, scl;                                  // pull-ups
  assign sda = (uio_oe[0] && !uio_out[0]) ? 1'b0 : 1'bz;
  assign scl = (uio_oe[1] && !uio_out[1]) ? 1'b0 : 1'bz;
  wire [7:0] uio_in = {6'b0, scl, sda};

  tt_um_hashinisraq_protoemu dut (
      .ui_in(ui_in), .uo_out(uo_out), .uio_in(uio_in), .uio_out(uio_out), .uio_oe(uio_oe),
      .ena(ena), .clk(clk), .rst_n(rst_n));

  wire [7:0] reg0, reg1, reg2, reg3;
  i2cSlave u_target (
      .clk(clk), .rst(!rst_n), .sda(sda), .scl(scl),
      .myReg0(reg0), .myReg1(reg1), .myReg2(reg2), .myReg3(reg3),
      .myReg4(8'h12), .myReg5(8'h34), .myReg6(8'h56), .myReg7(8'h78));
endmodule
