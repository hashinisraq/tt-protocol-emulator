// SPDX-FileCopyrightText: © 2026 Hashin Israq
// SPDX-License-Identifier: Apache-2.0
//
// Formal harness for pe_host_spi: every input is free (any SPI waveform, any timing).
// The properties are embedded in the module (fv_host_spi_props.vh, FORMAL only).
`default_nettype none

module fv_host_spi (
    input wire clk,
    input wire rst_n,
    input wire spi_sck,
    input wire spi_cs_n,
    input wire spi_mosi,
    input wire [15:0] h_rdata,
    input wire [15:0] status
);
  wire        spi_miso, h_valid;
  wire [3:0]  h_cmd, h_eng;
  wire [7:0]  h_addr;
  wire [15:0] h_data;

  pe_host_spi dut (.clk(clk), .rst_n(rst_n), .spi_sck(spi_sck), .spi_cs_n(spi_cs_n),
                   .spi_mosi(spi_mosi), .spi_miso(spi_miso), .h_valid(h_valid),
                   .h_cmd(h_cmd), .h_eng(h_eng), .h_addr(h_addr), .h_data(h_data),
                   .h_rdata(h_rdata), .status(status));

endmodule
