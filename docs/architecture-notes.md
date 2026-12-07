# CMB-CAT architecture — notes on the diagram

Diagram source: [`architecture.mmd`](architecture.mmd)

Comments are kept out of the `.mmd` because the visual editor collapses a leading
`%%` block into line 1 and breaks the parse. Keep `flowchart LR` as line 1.

## Assumptions to correct

- **Controller placement.** CMC is shown on the 40-pin header and controllers 2–4
  on the FFC. You said "the other" in the singular — adjust if they are split
  across more connectors, or if each gets its own FFC.
- **SPI allocation.** The diagram shows the stated plan of five dedicated buses:
  SPI0 → LAN9252, SPI3 → CMC, SPI4/5/6 → the FFC controllers.
  **Open:** dropping SPI5 returns GPIO14/15 for a UART console and GPIO12/13 for
  hardware PWM0, at the cost of two controllers sharing SPI6 via CE0/CE1.
  See `../cm4-pin-plan.xlsx`.
- **Input rail.** 12 V or 24 V undecided. AP64501/AP64351 accept 3.8–40 V, so the
  regulator topology carries over either way; passives and thermals need review at 24 V.

## Fixed facts encoded in the diagram

- CM4 must be an **eMMC variant** — microSD is dropped.
- LAN9252 TQFP-EP64 has **two integrated 100BASE-TX PHYs**, so ports 0/1 need only
  magnetics + RJ45. Port 2 is MII and is unused.
- EtherCAT magnetics are **10/100**; the CM4's own port needs **gigabit** magnetics.
  Two different magjack part numbers on one board.
- **I2C0 lives on GPIO44/45** (CM4 connector pins 82/80, internal 1.8 kΩ pull-ups),
  free because CSI1/DSI1 are unused.
- USB-C is **dual role** — device mode is the only `rpiboot` recovery path once
  microSD is gone.

### The USB-C connector: settled 2026-12-05, asked twice

**It is USB 2.0 data and a live 5 V power input. Not USB3, and not micro-B.**

- **No USB3.** It would need a VL805 on the PCIe lane, and PCIe is dropped — see
  `component-notes.md`. All eight SuperSpeed pins and both SBU pins on the 24-pin symbol were
  unconnected, which is why the part is a 16-pin USB 2.0 receptacle (GCT `USB4105-GF-A`)
  and not the 24-pin symbol originally placed. The 24-pin symbol in the schematic is the
  likely source of the "didn't we pick USB3?" impression; nothing was ever wired to it.
  Note that even GCT's "24 contact" parts are *16 + 8 dummy* — USB 2.0 in a 24-position
  shell. A real USB 3.x receptacle is a different part again.
- **Not micro-B, because VBUS is a power path.** `J401` VBUS feeds `U702.2`, the TPS2121's
  second input, and `R711` (31.6 k) sets the mux limit at **3.5 A**. A micro-B receptacle is
  rated around 1.8 A and BC1.2 charging tops out near 1.5 A — well under a loaded CM4 plus
  carrier. USB-C keeps USB a usable supply rather than a bench-only one. The board had a
  micro-B before commit `c96637a` replaced it.
- **The cost of that choice** is the supporting cast USB-C requires: `U401` TUSB320 CC logic
  (I2C 0x60), `R404` 900 k `VBUS_DET`, and the `PORT`/`ADDR` straps. Going back to micro-B
  would delete all of those and hand back a real ID pin, but would cap USB power at roughly
  half what the mux is set for. If USB is ever redefined as bench-only, that trade reopens.
