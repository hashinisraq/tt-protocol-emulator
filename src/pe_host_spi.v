/*
 * Copyright (c) 2026 Hashin Israq
 * SPDX-License-Identifier: Apache-2.0
 *
 * pe_host_spi: SPI target (mode 0, MSB first, 32-bit frames) -> pe_core host bus.
 *
 * Frame (MOSI):  [31:28] CMD  [27:24] ENG  [23:16] ADDR  [15:0] DATA
 * Frame (MISO):  [31:16] read data from the PREVIOUS frame's transaction
 *                [15:0]  status snapshot taken when CS_N falls
 *                        ([3:0] TX FIFO full, [7:4] RX FIFO not empty, [11:8] IRQ)
 * CMD 0 is a no-op: use it to collect read data.
 *
 * SCK/CS_N/MOSI are oversampled by clk through 2-flop synchronizers.
 * Timing (T = clk period, docs/isa.md section 9): SCK high >= 3T + t_dcd, SCK low >=
 * 4T + T_IO + t_su (2.5 MHz at 30 MHz), CS_N fall >= 6T before the first SCK rise, CS_N rise
 * >= 3T after the last SCK rise, CS_N high >= 4T between frames.
 * A frame aborted early (CS_N rises after 1..31 bits) is discarded and pulses spi_abort
 * (one clock), which sets ERR.SPI_ABORT in pe_core.
 */
`default_nettype none

module pe_host_spi (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        spi_sck,
    input  wire        spi_cs_n,
    input  wire        spi_mosi,
    output reg         spi_miso,
    output reg         h_valid,
    output reg  [3:0]  h_cmd,
    output reg  [3:0]  h_eng,
    output reg  [7:0]  h_addr,
    output reg  [15:0] h_data,
    output reg         spi_abort,
    input  wire [15:0] h_rdata,
    input  wire [15:0] status
);

  reg [2:0]  sck_s, cs_s;
  reg [1:0]  mosi_s;
  reg [30:0] rx_sr, tx_sr;
  reg [5:0]  bitcnt;
  reg [15:0] rd_latch;

  wire sck_rise  = sck_s[1] & ~sck_s[2];
  wire sck_fall  = ~sck_s[1] & sck_s[2];
  wire cs_active = ~cs_s[1];
  wire cs_fall   = ~cs_s[1] & cs_s[2];
  wire cs_rise   = cs_s[1] & ~cs_s[2];

  always @(posedge clk) begin
    if (!rst_n) begin
      sck_s <= 3'b000; cs_s <= 3'b111; mosi_s <= 2'b00;
      rx_sr <= 31'h0; tx_sr <= 31'h0; bitcnt <= 6'd0; rd_latch <= 16'h0;
      spi_miso <= 1'b0; spi_abort <= 1'b0;
      h_valid <= 1'b0; h_cmd <= 4'h0; h_eng <= 4'h0; h_addr <= 8'h0; h_data <= 16'h0;
    end else begin
      sck_s  <= {sck_s[1:0], spi_sck};
      cs_s   <= {cs_s[1:0], spi_cs_n};
      mosi_s <= {mosi_s[0], spi_mosi};
      h_valid <= 1'b0;
      spi_abort <= cs_rise && bitcnt != 6'd0 && bitcnt != 6'd32;

      // capture read data of the transaction issued in the previous cycle
      if (h_valid) rd_latch <= h_rdata;

      if (cs_fall) begin
        bitcnt   <= 6'd0;
        tx_sr    <= {rd_latch[14:0], status};
        spi_miso <= rd_latch[15];
      end else if (cs_active) begin
        if (sck_rise && bitcnt != 6'd32) begin
          rx_sr  <= {rx_sr[29:0], mosi_s[1]};
          bitcnt <= bitcnt + 6'd1;
          if (bitcnt == 6'd31) begin
            h_valid <= 1'b1;
            {h_cmd, h_eng, h_addr, h_data} <= {rx_sr[30:0], mosi_s[1]};
          end
        end
        if (sck_fall) begin
          tx_sr    <= {tx_sr[29:0], 1'b0};
          spi_miso <= tx_sr[30];
        end
      end
    end
  end

`ifdef FORMAL
`include "fv_host_spi_props.vh"
`endif

endmodule
