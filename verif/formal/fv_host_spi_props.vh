// SPDX-FileCopyrightText: © 2026 Hashin Israq
// SPDX-License-Identifier: Apache-2.0
//
// Embedded formal properties of pe_host_spi (included at the end of the module only when
// FORMAL is defined; synthesis and simulation never see this file). Proved by
// verif/formal/run_formal.sh. A shadow decoder written from the frame spec (docs/isa.md §9)
// runs on the same synchronized samples; the RTL must decode exactly what it sees.
  reg init = 1'b1;
  always @(posedge clk) init <= 1'b0;
  always @* if (init) assume (!rst_n);

  // ---- shadow decoder (same 2-flop synchronizers, spec-level behaviour) ----
  reg [2:0]  s_sck, s_cs;
  reg [1:0]  s_mosi;
  reg [31:0] s_word;      // bits received in this frame, newest in bit 0
  reg [5:0]  s_n;         // rising edges counted in this frame (saturates at 32)
  reg [31:0] s_out;       // MISO word captured at CS fall
  reg [5:0]  s_f;         // falling edges since CS fall
  reg [15:0] s_rd;        // read data of the last transaction (h_rdata while h_valid)
  reg        s_seen;      // a command was already issued in the current frame

  wire rise   = s_sck[1] & ~s_sck[2];
  wire fall   = ~s_sck[1] & s_sck[2];
  wire active = ~s_cs[1];
  wire csfall = ~s_cs[1] & s_cs[2];
  wire csrise = s_cs[1] & ~s_cs[2];

  always @(posedge clk) begin
    if (!rst_n) begin
      s_sck <= 3'b000; s_cs <= 3'b111; s_mosi <= 2'b00;
      s_word <= 32'h0; s_n <= 6'd0; s_out <= 32'h0; s_f <= 6'd0;
      s_rd <= 16'h0; s_seen <= 1'b0;
    end else begin
      if (csfall) s_seen <= 1'b0;          // a pulse in the CS-fall cycle closes the old frame
      else if (h_valid) s_seen <= 1'b1;
      s_sck <= {s_sck[1:0], spi_sck};
      s_cs <= {s_cs[1:0], spi_cs_n};
      s_mosi <= {s_mosi[0], spi_mosi};
      if (h_valid) s_rd <= h_rdata;
      if (csfall) begin
        s_n <= 6'd0; s_f <= 6'd0; s_out <= {s_rd, status};
      end else if (active) begin
        if (rise && s_n != 6'd32) begin
          s_word <= {s_word[30:0], s_mosi[1]};
          s_n <= s_n + 6'd1;
        end
        if (fall && s_f < 6'd32) s_f <= s_f + 6'd1;
      end
    end
  end

  always @(posedge clk) if (!init && rst_n && $past(rst_n)) begin
    // P1: a command is issued exactly when the 32nd bit of a frame arrives
    assert (h_valid == ($past(active) && $past(rise) && !$past(csfall) && $past(s_n) == 6'd31));
    // P2: the command carries exactly the 32 bits shifted in
    if (h_valid) assert ({h_cmd, h_eng, h_addr, h_data} == s_word);
    // P3: one pulse per frame
    if ($past(h_valid)) assert (!h_valid);
    // P4: MISO bit k of the frame (after k falling edges) is bit 31-k of the word captured
    //     at CS fall: previous read data, then status
    if (s_f < 6'd32) assert (spi_miso == s_out[6'd31 - s_f]);
    // F_HV_PULSE (frozen): h_valid is never high in two consecutive cycles = P3 above.
    // F_HOST_ONE (frozen): at most one host transaction per clock cycle. The host bus is one
    //   h_valid with one h_cmd/h_eng/h_addr/h_data, so this holds by construction; that the
    //   core has no second source is shown by verif/formal/structural/host_bus_check.py (A1).
    // F_FRAME_ONE (PROPOSED, additional): at most one command per CS-low frame.
    if (h_valid) assert (!s_seen);
    // F_H_STABLE (PROPOSED form; the frozen assertion text is not recovered): the host bus
    //   fields change only in a cycle with h_valid high.
    if (!h_valid) assert ({h_cmd, h_eng, h_addr, h_data} == $past({h_cmd, h_eng, h_addr, h_data}));
    // P5: a frame cut by CS after 1..31 bits pulses spi_abort exactly once
    assert (spi_abort == ($past(csrise) && $past(s_n) != 6'd0 && $past(s_n) != 6'd32));
  end

  // inductive strengthening: the RTL state equals the shadow state
  always @(posedge clk) if (!init && rst_n && $past(rst_n)) begin
    assert (sck_s == s_sck && cs_s == s_cs && mosi_s == s_mosi);
    assert (bitcnt == s_n && s_n <= 6'd32 && s_f <= 6'd32);
    assert (rx_sr == s_word[30:0]);
    assert (rd_latch == s_rd);
    assert (s_seen == (s_n == 6'd32 && !h_valid));   // the frame's command was issued earlier
    if (s_f < 6'd32) assert (tx_sr == (s_out[30:0] << s_f));
  end
