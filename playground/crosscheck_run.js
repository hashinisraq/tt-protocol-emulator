// Runs crosscheck scenarios on emu.js and prints the per-cycle traces as JSON.
const fs = require("fs");
const P = require("./emu.js");
const scs = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const out = scs.map(sc => {
  const chip = new P.Chip(3);
  sc.engines.forEach((e, i) => { chip.eng[i].imem = e.imem.slice(); chip.eng[i].regs = e.regs.slice(); });
  chip.enable(sc.enable, 7);
  if (sc.mode === "cycle")
    return sc.ops.map(([ui, uio, op, ab]) => {
      const [out, rd] = chip.cycle(ui, uio, op, ab);
      return out.concat([rd, chip.err, chip.pin_conflict, chip.flags_q]);
    });
  return sc.ops.map(([ui, uio, op]) => {
    let rd = null;
    if (op && op[0] === "push") chip.txPush(op[1], op[2]);
    else if (op && op[0] === "pop") { const v = chip.rxPop(op[1]); rd = v === null ? 0 : v; }
    return chip.step(ui, uio).concat([rd, chip.pin_conflict]);
  });
});
process.stdout.write(JSON.stringify(out));
