// SPDX-FileCopyrightText: © 2026 Hashin Israq
// SPDX-License-Identifier: Apache-2.0
// Replays the lockstep stimulus trace (verif/test_core.py, COV_TRACE) on a Verilator build
// of pe_core with coverage enabled, then writes coverage.dat.
#include <cstdio>
#include <memory>
#include "Vpe_core.h"
#include "verilated.h"
#include "verilated_cov.h"

int main(int argc, char** argv) {
    auto ctx = std::make_unique<VerilatedContext>();
    ctx->commandArgs(argc, argv);
    auto top = std::make_unique<Vpe_core>(ctx.get());
    FILE* f = std::fopen(argc > 1 ? argv[1] : "trace.txt", "r");
    if (!f) { std::perror("trace"); return 1; }
    unsigned rst, pins, uio, hv, cmd, eng, addr, data, abort;
    long n = 0;
    top->clk = 0; top->eval();
    while (std::fscanf(f, "%u %u %u %u %u %u %u %u %u", &rst, &pins, &uio, &hv, &cmd, &eng,
                       &addr, &data, &abort) == 9) {
        top->rst_n = rst; top->pin_in_lo = pins; top->uio_in = uio; top->h_valid = hv;
        top->h_cmd = cmd; top->h_eng = eng; top->h_addr = addr; top->h_data = data;
        top->h_abort = abort;
        top->clk = 0; top->eval();
        top->clk = 1; top->eval();
        ++n;
    }
    std::fclose(f);
    top->final();
    VerilatedCov::write("coverage.dat");
    std::printf("replayed %ld cycles\n", n);
    return 0;
}
