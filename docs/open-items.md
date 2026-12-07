# CMB-CAT — open items

Tracked list of work still outstanding. Verified against the schematic on 2026-11-01;
items already done are listed at the bottom so they aren't re-raised.

---

## Tooling

**`tools/setfields.py` corrupted sheets on any field containing an escaped quote** - fixed
2026-12-05, but worth knowing because the failure is silent. It matched properties with
`"([^"]*)"`, which stops at the `\"` inside a value like `3pin 0.1\" connector`, so the
replacement orphaned ` connector"` into the file. **Parens still balanced**, so the usual
structural check passed; only ERC caught it, jumping 5 -> 128 violations with dangling wires
on sheets that had not been touched. J504 and J503 carried that value; J502 and J501 did not, and
only J504/J503 broke.

46 fields in this project contain escaped quotes, including the stock `Description` on
**every power symbol** (`Power symbol creates a global label with name \"GND\"`), so this
would have fired again. `set_field` now uses a proper KiCad-string pattern, escapes values
on write, and `balanced()` ignores parens inside strings.

Lesson for any future sheet-editing tool: run ERC and diff the netlist after every scripted
edit. A paren-balance check is not sufficient - this corruption balanced perfectly.

---

## PCB layout — reset to empty 2026-12-07

`cmb-cat.kicad_pcb` had been carrying the **CM4IO reference board** ever since commit
`71b36c9` renamed the project: 151 footprints, 5,655 track segments, 781 vias, 27 zones and
a 160 x 90 mm outline, none of it CMB-CAT's. Zero of those 151 footprints linked to a current
schematic symbol — their UUID paths are CM4IO legacy — so "Update PCB from Schematic" would
have added all 203 components as new and orphaned all 151 existing ones. Starting from empty
was strictly cheaper than reconciling it.

Stripped to an empty board, keeping only `version`/`generator`/`general`/`paper`/`layers`/
`setup`. The **4-layer 1.6 mm stackup is preserved** (F.Cu / In1.Cu / In2.Cu / B.Cu, 35 um
copper, core-prepreg-core) along with the plot parameters and grid origin. DRC reports one
violation — `invalid_outline`, no Edge.Cuts — which is expected and intentional: **no outline
is drawn yet because the board size is still open** (see below).

### Before placement starts

- **Board size is undecided.** The RJ45 is 11.35 mm tall and a standard mated 40-pin pair
  gives exactly 11.35 mm, so the jack and a HAT-sized CMC101 collide with zero clearance.
  Either go to ~85 x 56 mm so the jack sits outside CMC101's footprint (how Raspberry Pi
  solves it — the Pi is 85 x 56, a HAT is 65 x 56.5, and the tall connectors live in the
  strip the HAT does not cover), or fit a taller header and keep 65 x 57. Everything else on
  the board is <= 5.97 mm, so this is a one-component problem.
- **LAN9252 exposed pad has no thermal vias.** 6.096 x 6.096 mm, ~640 mW, and the datasheet
  twice calls for a via field. Fix in the footprint before placement, not in the layout after.
  (Paste *is* already subdivided — 81 apertures for 65 pads — so that part is closed.)
- **LAN9252 land pattern still unverified** against section 19 of `00001909A.pdf`.
- **Stackup decision.** Start 4-layer with a hard rule that all 9 differential pairs route on
  F.Cu over the solid In1 ground plane. If placement shows that is impossible, escalate to 6
  before routing, not after.

---

## Footprints and libraries

**LAN9252 QFN-64 — check the exposed-pad paste subdivision.**
`cmb-cat.pretty/QFN64_ML_MCH.kicad_mod` came from the Microchip download, not from KiCad's
generator. A single large paste aperture over a 4+ mm exposed pad floats the part on molten
solder and tilts it. The usual fix is to subdivide the paste into a 3x3 array of smaller
apertures covering roughly 50-70% of the pad area. Verify what the file actually has.

**LAN9252 QFN-64 — no thermal vias in the footprint.**
The exposed pad is ground and the part dissipates around 640 mW. The datasheet twice calls
for the pad to be *"connected to ground with a via field."* The downloaded footprint contains
no vias at all, so they must be added either in the footprint or as a via array in the layout.

**LAN9252 QFN-64 — land pattern not verified against the datasheet.**
Section 19 of `00001909A.pdf` is an image with no extractable text, so pad geometry has not
been checked. Measure it from the drawing before fabrication.

**MPM3810 footprint is unusable if that part is ever revisited.**
The downloaded `QFN-12_MPM3810_MNP.kicad_mod` has five pads at 0.127 × 0.127 mm — generator
defaults, not real lands — including both OUT pins. Superseded by MUN12AD01-SH, but do not
reuse that file.

---

## Schematic

**Rename the hierarchical labels `ID_SD` → `SPI3_CE0_N` and `ID_SC` → `SPI3_MISO`.**
These are the last two entries where the schematic does not match the `RPi Function` column
of `cm4-pin-plan.xlsx`. They appear twice in `CM4_GPIO.kicad_sch` and twice in
`CM4_HighSpeed.kicad_sch`, with matching hierarchical pins on the root sheet boxes.
**Do this in the GUI** so KiCad renames label and sheet pin together — a text edit risks
silently splitting the net. Getting the pair the wrong way round swaps chip select and MISO
on CMC101's bus.

**Decide what `EEPROM_nWP` connects to.**
Internally pulled up via 100 kΩ, so floating leaves the bootloader EEPROM writable. The CM4
datasheet recommends final products pull it low, and it must be low *before power-up* to
take effect. A jumper keeps development flexible and allows production write-protection.
Do not hard-wire low — that removes bootloader updates, and rpiboot is the only other
recovery path.

**Decide `BT_nDis` and `WL_nDisable`.**
Leave floating for software control, tie low to physically guarantee the radios are off, or
fit a jumper. Re-enabling after a disable requires the driver to be reinitialised, so this
is not a runtime toggle. Relevant if industrial customers ask whether radios can be
guaranteed off.

**Route `nEXTRST` to peripheral resets.**
It is an **output** — low during reset, high once the CPU starts booting. Natural
destinations are the LAN9252 reset, the reset lines out to CMC101 and CMC301, and the GPIO
expander reset. Costs no GPIO and is automatically correct at power-up. Check fan-out
across several boards; a 74LVC1G07 buffer may be wanted. Note this pin does not exist on CM5.

**Decide `SYNC_IN` / `SYNC_OUT`.**
Leave unconnected, bring to test points, or use them. The interesting option is
**LAN9252 SYNC1 → CM4 SYNC_IN**, which lets the Ethernet PHY timestamp EtherCAT
distributed-clock events in PTP time — a way to correlate the motion and coordination time
domains. If `SYNC_OUT` goes to a connector it needs GND adjacent on both sides and series
termination at the source. `SYNC_IN` is pin 16, which becomes `Fan_tacho` on CM5.

**RTC backup — settled.** The RTC is now an **MCP7940N (U301)** at 0x6F in TDFN-8 3x2mm.
It has automatic battery switch-over at VTRIP 1.3-1.7 V, so the BAT54C diode-OR (D503) is gone
and the cell connects straight to VBAT (pin 3) from J301. It has **no trickle charger anywhere
in the datasheet**, so the "ship without a cell, the user fits a primary CR1220" requirement
is now enforced by the silicon rather than by a diode arrangement.

Still to do on it:
- **`VBATEN` (RTCWKDAY 03h bit 3) must be set in firmware** or backup never engages. The
  switchover is automatic but the VBAT input is disabled by default. Production test: pull
  power, restore, confirm the time was kept.
- **J301 needs a polarised, keyed housing.** It is a generic `Conn_01x02` and the end user
  fits their own cell, so a reversed insertion puts -3 V on VBAT against a -0.6 V absolute
  maximum. Fix it mechanically; a series diode or clamp is worse.
- **Add 100 nF on VBAT at pin 3.** The cell sits at the end of a connector and flying leads,
  and a CR1220's ESR climbs from ~15 ohm fresh to hundreds as it depletes.

**Confirm CMC301's EEPROM part.**
`docs/i2c-address-map.md` lists it at 0x57 as 24LC32. Confirm that is the part fitted.

---

## EtherCAT (LAN9252)

The sheet is complete and wired as of 2026-11-03: 57 parts, ERC down from 84 violations to 1
(and that one is the stray `GND` label on CM4_GPIO, below). Every net was verified against the
exported netlist.

Front end per port: 4x 49.9R 1% from TXP/TXN/RXP/RXN to `VDD33TXRX(n)`, plus a 0R from the
commoned transformer centre taps to the same rail — this is the topology reconstructed from
Microchip's own `EVB-LAN9252-SPI` Altium files, not a guess. Magnetics are Pulse
`HX1188NLT` (one per port), on the project symbol `cmb-cat:Transformer_HX1188NL` and footprint
`cmb-cat:Transformer_HX1188NL_SO-16`. A second source has not been re-qualified since the swap
off Halo `TG110-E050N5RL` — any candidate must be checked against the HX1188NL land pattern,
not assumed pin-compatible. Cable side goes through a 1 nF / 2 kV cap to chassis (`Earth`) and
out to a JST GH `SM05B-GHS-TB` 5-pin right-angle connector per port, pinned
**TX+, TX-, shield, RX+, RX-** so the shield sits between the pairs as a guard.

**The CM4 to LAN9252 interface is complete and verified.** All six signals join
end-to-end, confirmed against the exported netlist:

| Net | Members |
|---|---|
| `SPI0_CE0_N` | `J505.24` `Module401.39` `U201.50` |
| `SPI0_SCLK` | `J505.23` `Module401.38` `U201.19` |
| `SPI0_MOSI` | `J505.19` `Module401.44` `U201.17` |
| `SPI0_MISO` | `J505.21` `Module401.40` `U201.13` |
| `LAN9252_IRQ` | `J505.36` `Module401.29` `U201.44` |
| `LAN9252_SYNC0` | `J505.11` `Module401.50` `U201.34` |

`CM4_GPIO.kicad_sch` already had stub wires drawn to its hierarchical-label columns
(x=31.75 and x=120.65) with free dangling ends, clearly left for this purpose; six
hierarchical labels were added there and six matching sheet pins on the root CM4_GPIO box.
That also cleared six `unconnected_wire_endpoint` warnings.

No net was renamed. CM4_GPIO still calls the two interrupt lines `GPIO16` and `GPIO17`;
the join happens through root local labels named `LAN9252_IRQ` and `LAN9252_SYNC0` on those
sheet pins' wires, which is legal and avoids touching 132 labels on that sheet. If you would
rather the CM4_GPIO nets carry the descriptive names, rename them in the GUI and rename the
root local labels to match — but it changes nothing electrically.

**Superseded 2026-12-07.** `nEXTRST` no longer drives the LAN9252 reset directly — it is one
input of the AND gate that resets the GPIO expander (`GPIO_RST_N`), and the LAN9252 now has its
own path via `ECAT_RESET`. See the expander section. SYNC1 reaches the CM4 through `R206`
(0R) — `/SYNC_IN` is `Module401.16` + `R206.2`. The `SYNC_IN` sheet pin was the only thing
missing on the root CM4_GPIO box; its hierarchical label already existed inside the sheet.

**Strap values, from the EVB:** `CHIP_MODE0` (48) and `CHIP_MODE1` (46) each 10k to GND = 00,
two-port mode. `E2PSIZE` (45) 10k to 3V3 = high, required for 32 Kbit and above. Note
CHIP_MODE selects *port topology*, not the host interface — the PDI comes from register
`0x0140`, loaded from the EEPROM, which is why the EEPROM is mandatory.

**LEDs share the strap pins.** Anode to 3V3, cathode through a resistor to the pin, so they
are active-low: `D203`/`R220` 1k on LINKACTLED0, `D202`/`R218` 1k on LINKACTLED1, `D201`/`R216` 270R
on RUNLED. On the two link LEDs the 10k pull-down sits in series with the LED when the pin is
high-Z, giving about 130 uA of leakage — a possible faint glow. The EVB accepts this; raise
the pull-down or drop the LED if it is visible.

**Crystal and load caps — settled 2026-11-29, one caveat left.** `Y201` is
`ABM8-25.000MHZ-10-D1G-T` (Abracon, CL 10 pF, C0 3.0 pF max, R504 50 ohm, 3.2x2.5 mm,
Digikey 535-13468-1-ND). `C207`/`C210` are 15 pF C0G 50V 0402, Murata
`GRM1555C1H150JA01D`, Digikey 490-5888-1-ND.

Sizing per Table 18-12 Note 35, which requires pin *and* PCB capacitance to be counted:
`CL = (C_ext + C_pin + C_pcb) / 2` with `C_pin` 3 pF typ on both OSCI and OSCO and
`C_pcb` about 1.5 pF for short traces gives `C_ext = 15.5 pF`, so 15 pF. The crystal then
sees ~9.75 pF, about -4 ppm. The previous 18 pF caps made it see ~11.25 pF, roughly
+17 ppm — two thirds of the +/-25 ppm EtherCAT budget spent on a wrong capacitor.

Note 32's drive-reduction conditions are now all **confirmed against datasheets**, not
assumed: C0 3.0 pF <= 5 pF, CL 10 pF <= 12 pF, R504 50 ohm <= 80 ohm. `R207` = 499R is valid.

**Still open — two margin problems, neither fixed by the above.**

*No drive margin.* Note 32 reduces the LAN9252's minimum drive to 100 uW, which is exactly
the ABM8's 100 uW **maximum**. Minimum equals maximum. Too little drive shows as slow
startup or failure to oscillate when cold — a fault that passes on a warm bench and fails
at -40 C. Measure drive level on first silicon across temperature.

*The ppm budget has no headroom.* Note 30 wants tolerance plus stability near +/-15 ppm to
meet the +/-25 ppm total. This crystal is +/-10 ppm tolerance plus +/-15 ppm stability =
+/-25 ppm, plus +/-2 ppm first-year aging, before the load caps contribute anything. The
+/-5% caps add about +/-5.6 ppm; `GRM1555C1H150GA01D` is the +/-2% version of the same
part and would roughly halve that. Worth measuring actual frequency on first boards.

**Signal integrity of the 5-pin connector.** 100BASE-TX needs ~100 ohm differential. Discrete
pre-crimped leads laid side by side are not a twisted pair. Specify twisted pair crimped into
the GH housing and keep runs short; the shield pin between the pairs helps. Also keep the
cable-side centre taps off board GND — they go to chassis through the 2 kV cap, because
EtherCAT relies on transformer isolation between nodes.

**`OSCVDD12` (pin 3) is left open** per decision on 2026-11-03, recorded with a no-connect flag.

**Pin types in the LAN9252 symbol were wrong as downloaded** and have been corrected:
`OSCVSS` (4) and `VSS` (65) were `power_output` — a ground pin does not source power;
`REG_EN` (7) and `FXLOSEN` (8) were `unspecified`, now `input`; `RBIAS` (57) `unspecified`,
now `passive`; and the eight PHY pins (52-55, 60-63) were `unspecified`, now `passive`.
Both `cmb-cat.kicad_sym` and the copy embedded in `ethercat.kicad_sch` were updated and agree
on all 65 pins.

**19 parallel-bus pins carry no-connect flags** (12, 15, 16, 21-23, 25-31, 33, 35, 36, 39, 40,
49). They are the parallel/DIGIO/MII alternatives, unused in SPI PDI mode.

**VDDIO decoupling deviates from the EVB on purpose:** five 0.1 uF (one per VDDIO pin) plus
`C231`, a 10 uF bulk, where the EVB fits six 0.1 uF.

---

## CMC301 FFC interface

Placed on `CM4_GPIO.kicad_sch` in the clear area at x>290 (that sheet's content stops at
x=282 on a 431.8 mm page). Putting it there means no cross-sheet plumbing at all — every
signal is already a local label on that sheet. Move it to its own sheet later if you prefer;
it is a drag in the GUI.

**Connector: Hirose `FH12-26S-0.5SH(55)`** (`J507`), 26-way, 0.5 mm, right-angle ZIF,
bottom contact. The 30-way original was removed, then 24-way was superseded by 26-way. KiCad ships no FH12A (top-contact) land pattern,
and the `(55)` suffix is the active part - the bare `FH12-24S-0.5SH` is obsolete. 14,358 in
stock at the time of selection.

> Contact side decides the cable: with bottom contacts at both ends, whether you need a
> same-side (Molex Premo-Flex Type A) or opposite-side (Type D) jumper depends on how the
> two boards face each other. Settle that against the mechanical layout before ordering.

**Signal count was reduced from 15 to ~12** once CMC301 gained its own expander at 0x71.
Only these cannot go through it: SPI4 SCLK/MOSI/MISO/CE0_N, SPI6 SCLK/MOSI/MISO/CE0_N/CE1_N
(MHz rate, and CE must toggle per frame), and SDA0/SCL0 (the bus that reaches the expander
cannot bootstrap itself). `CTRL_ENABLE` and `CMC301_SLEEP_N` moved to the CMC301 expander,
mirroring what U504 does for CMC101. `SPI4_CE1_N` is not needed on the FFC at all - it goes
to GPIO25, allocated to the TMC8100, which lives on CMB-CAT.

`CTRL_STATUS` was kept as a dedicated conductor: per the TMC6460 errata the part clears
`DRV_EN` itself on fault only *"in most cases"*, and the overtemperature case with
`OVERTEMP_LATCH = 0` does not - so some faults need the host to learn about them faster than
a poll interval.

**Spend freed conductors on ground, not a smaller connector.** At 0.5 mm pitch over flat
flex with 8 MHz SPI, return-path quality is the limit.

**Pin ordering: guard the clock.** The original order (`GND SCLK MOSI GND MISO CE0 ...`) was
signal-listing order with a ground every second pin, not a considered choice, and it is the
wrong grouping - SCLK is the only aggressor, switching every cycle with the fastest edges,
and it sat next to MOSI, which must be valid at the clock edge. Worse, they shared both
adjacent grounds, so their return currents commingled. At identical conductor count prefer:

```
GND  SCLK  GND  MOSI  MISO  GND  CE0  CE1  GND
```

SCLK gets a dedicated return on both sides; MOSI/MISO sit together harmlessly since both are
referenced to the same clock edge and quiet between edges.

### Pinout, as wired

| Pin | Net | Pin | Net | Pin | Net |
|---|---|---|---|---|---|
| 1 | GND | 11 | SPI6_MOSI | 21 | CTRL_ENABLE |
| 2 | SPI4_SCLK | 12 | GND | 22 | CTRL_STATUS |
| 3 | SPI4_MOSI | 13 | SPI6_MISO | 23 | GND |
| 4 | GND | 14 | SPI6_CE0_N | 24 | CMC301_SLEEPN |
| 5 | SPI4_MISO | 15 | GND | 25 | GND |
| 6 | SPI4_CE0_N | 16 | SPI6_CE1_N | 26 | +3.3V |
| 7 | GND | 17 | GND | 27 | +3.3V |
| 8 | SPI4_CE1_N | 18 | SDA0 | 28 | GND |
| 9 | GND | 19 | SCL0 | 29 | GND |
| 10 | SPI6_SCLK | 20 | GND | 30 | GND |

15 signals, 2 supply, 13 ground. Grounds are interleaved so no signal is more than one
conductor from a return, and the two SPI buses are separated by one. All 30 pins were
verified against the exported netlist; every signal reaches the CM4 module.

### Why these signals, from the TMC6460 datasheet

Each TMC6460's host-side pins are CSN (1), SLEEPN (2), DRV_EN (34), FAULTN (35), SCK (36),
SDI (37), SDO (38). Two of those have **internal pull-downs** and so are fail-safe but must
be actively driven to run:

- **`DRV_EN` (34), active high, internal pull-down.** Driven from `CTRL_ENABLE` (GPIO22).
  When the CM4 resets its GPIOs go high-Z and the pull-down disables the power stage, which
  is the behaviour you want.
- **`SLEEPN` (2), active low, internal pull-down.** Register contents are lost in sleep, so
  this is also the reset. Driven from expander pin IO0 with `R405` (10k) pulling it up on
  CMB-CAT, so the default is awake and software has to deliberately assert it. That avoids
  driving it from `nEXTRST`, because the datasheet warns "do not assert this pin while the
  motor is moving" and `nEXTRST` falls on any CPU reset.
- **`FAULTN` (35)** is open-drain with an internal pull-up, so the three devices wire-OR onto
  `CTRL_STATUS` (GPIO26); `R401` (10k) is the external pull-up on this side.
- **`CLK` (7)** is left to CMC301. The internal oscillator is 15 MHz +/-5%, and per the errata
  the 599 Hz electrical output-frequency limit is derived from it, so it can trip at roughly
  542 to 570 Hz. Feed an external clock there if that matters.

`CTRL_ENABLE` and `CTRL_STATUS` were added as labels on the existing `GPIO22` and `GPIO26`
nets, applying the pin plan's naming without deleting anything. KiCad reports two
`multiple_net_names` warnings saying the descriptive name wins — that is intended. Delete
the old `GPIO22` / `GPIO26` labels in the GUI if you want the warnings gone.

---

## I2C GPIO expander (U504, PCAL6416AHF) — replaced U502/PCA9538BS on 2026-12-05

16-bit, HWQFN24, 0x20. Swapped because the PCA9538's 8 I/O were full and two more signals
needed homes: `CMC301_INT`, and an output to reset the LAN9252 independently of the CM4.
`PCA9539BS` — the natural 16-bit sibling in the same package — is **Obsolete**.

As wired and verified against the netlist:

| Pin | Net | | Pin | Net |
|---|---|---|---|---|
| P0_0 (1) | `CMC101_ENABLE` | | P1_0 (10) | `CMC301_RST_N` |
| P0_1 (2) | `CMC101_STATUS` | | P1_1 (11) | `CMC301_STO_WDO_N` |
| P0_2 (3) | `CMC101_FAULT` | | P1_2 (12) | `CMC301_INT` |
| P0_3 (4) | `CMC101_FAN` | | P1_3–P1_7 | spare |
| P0_4 (5) | `CMC101_RST_N` | | ADDR (18) | GND → 0x20 |
| P0_5 (6) | `CMC101_STO_WDO_N` | | RESET (24) | `EXT_RST_N` |
| P0_6 (7) | no-connect | | INT (22) | `GPIO22`, R506 10k pull-up |
| P0_7 (8) | `ECAT_RESET` | | VDD(P) 21 / VDD(I2C) 23 | +3.3V, C505 + C506 |

**`R513`/`R515` (10k) pull `CMC101_RST_N` and `CMC301_RST_N` down.** At POR the expander pins
are high-Z inputs, so both daughterboards are held in reset until firmware releases them —
the right default for boards that drive motors.

**The LAN9252 reset path.** `P0_7` → `ECAT_RESET` → `R517` 10k pull-up (with `R518`, a DNP
pull-down, as the opposite option) → `U506` (SN74LVC1G07, open-drain) → `ECAT_RST_N` → `R521`
10k pull-up → `U201.11`. The buffer is not optional: LAN9252
`RST#` is open-drain **bidirectional** (it is driven low by the chip's own POR *and* by an
EtherCAT master reset command), so a push-pull expander output on that node would contend.
The pull-up on `ECAT_RESET` is also not optional — PCAL6416A powers up with the configuration
register at 0xFF (all inputs) and the pull enable register at 0x00 (pulls off), so without it
the buffer input floats out of reset.

> An earlier revision had all six nodes on one net. That shorted the buffer's input to its own
> output, making a latch: the LAN9252's POR pulls `RST#` low, the buffer then holds it low
> after the chip releases, and the board never leaves EtherCAT reset. Fixed by splitting into
> `ECAT_RESET` and `ECAT_RST`.

**Spare I/O.** P1_3–P1_7 are unconnected and raise five `pin_not_connected` ERC errors. At POR
the pulls are disabled, so a floating input will toggle and assert `INT`. Set the spares as
outputs driven low during init, and add no-connect flags in the schematic.

**Do not route `PGOOD_3V3` here.** The expander is powered from the rail PGOOD monitors, so
the one failure it exists to report also kills the reporter — and the host already learns the
same thing from every carrier I2C device going NAK. `PGOOD` is correctly used already: it
sinks `D703` (red) through `R709` (1k) from **+5V**, a domain that survives the failure. The two
orphaned `PGOOD_3V3` sheet pins should simply be deleted.

> **`nRTC_INT` is pulled up to +5 V, not 3.3 V.** `R301` (510k) on `RTC.kicad_sch` references
> `+5V`, so that net idles at 5 V. Feeding it to any 3.3 V input — the expander included —
> forward-biases the input protection diode. The current is only a few microamps through
> 510k so nothing is damaged, but it is wrong. Re-reference `R301` to `+3.3V` before using
> this signal.

See `docs/i2c-address-map.md` for the address constraint the swap introduced: PCAL64xx parts
answer only at 0x20/0x21, so CMC301's expander choice is still open.

---

## Schematic hygiene

**Stray local label `GND` on `CM4_GPIO.kicad_sch`.**
At (85.344, 165.1) there is a local label named `GND` sitting on no wire — it connects
nothing. Because `GND` is also a global power symbol name, it raises a
`same_local_global_label` warning that now surfaces on the EtherCAT sheet. Safe to delete.

**Local labels named `+3.3V` are used in several places** alongside the global `+3.3V`
power symbol (root sheet, `CM4_GPIO`, `CM4_HighSpeed`). Where such a net also carries a
`+3.3V` power symbol the two merge and all is well; where it does not, the local label
creates a sheet-scoped net that only looks like the 3.3 V rail. Worth a pass to confirm
each one touches a power symbol.

---

## Power

**Pick the footprint for the OS-CON bulk capacitor.**
`16SVPG100M` (100 µF, 16 V, 15 mΩ) replaces the tantalum. Find its case size in the
Panasonic datasheet, then match a `Capacitor_SMD:CP_Elec_<diameter>x<height>` footprint.
Compare against the OS-CON recommended pattern — the pad gap on polymer aluminium parts is
sometimes tighter than the generic electrolytic pattern.

**Target operating range is -20 C to +85 C** (decided 2026-12-05). Standard CM4 and JST GH
connectors both clear it, so no part change is needed for temperature. Full industrial
-40 C would have required a CM4 `ET` variant (-40/+85, +$15-20) and a different connector
family for J301/J202/J201 -- GH is -25 C across the whole series.

**Is +85 C the ambient or the component ceiling?** This is the open half of the decision.
About 30 parts are rated to exactly +85 C and nothing on the board goes higher: CM4,
LAN9252, HX1188NLT, both 24LC32s, both crystals, MCP7940N, PCAL6416AHF, MUN12AD01-SH,
TPD4EUSB30, J506, J507, all 7 LEDs, TUSB320, and 14 of the ceramics. If +85 is the *ambient*
spec then every one of them is over its rating once self-heating is counted, and the CM4
throttles at 80 C junction well before that. If it is the component ceiling, the usable
ambient is more like +60 to +70 C. Settle this before the fan/fanless call below -- the two
questions are the same question.

**The 14x `GRM21BR61E106KA73L` (10 uF 25 V) are X5R, -55/+85** -- the only ceramics on the
board that do not reach +125 C. Bulk decoupling on +3.3 V and +5 V: C704, C705, C715, C716, C717,
C718, C708-C711, C231, C515, C507, C508. X7R parts exist in the same 0805/10 uF/25 V slot and
would give the hot end some margin. Everything else (resistors -55/+155, X7R/C0G ceramics,
TVS, Schottky) is comfortable.

**Measure board power and decide fan or fanless.**
Run the real workload in the real enclosure at worst-case ambient and watch for throttling.
Fanless is more reliable — the fan would be the only moving part. If a fan is needed,
on/off through a GPIO expander pin plus a FET is adequate; remember the flyback diode.

**Check TPS82140 family stock before relying on it.**
`TPS82130` (3 A), `TPS82140` (2 A) and `TPS82150` (1 A) share one footprint and one feedback
divider, so any of the three drops in. Currently superseded by MUN12AD01-SH, but this is the
fallback if that part becomes hard to source.

---

## Encoder feedback — see `docs/encoder-feedback.md`

**Decide which encoder protocols CMB-CAT must support.** This gates whether the TMC8100 is
needed at all. The symbol and footprint exist in the project library but the part is not
placed on any sheet, so nothing is committed.

- If **SSI only**: the CM4 can read it over SPI directly (clock-and-data, no chip select),
  and the TMC6460 handles it natively on CMC301. The TMC8100 can be dropped.
- If **BiSS-C**: confirm with ADI that a BiSS-C program exists for the TMC8100 and what it
  costs. Its datasheet mentions BiSS exactly once, against 42 mentions of SSI. The same
  single-sentence claim in the TMC6460 datasheet turned out to rest on an undocumented
  I/O Controller instruction set.

**Do not plan on host-supplied commutation angle.** The TMC4671 has no extrapolation, so
`PHI_E_EXT` is a zero-order hold; at 1 kHz with 7 pole pairs the commutation error is 42
degrees at 1000 rpm and torque reverses by 3000 rpm. The practical ceiling is ~240 rpm.
Use ABN for commutation and the absolute encoder to re-reference at startup instead —
`ABN_DECODER_PHI_E_PHI_M_OFFSET` and `PID_POSITION_ACTUAL` are both writable, which gives
correct commutation from the first PWM cycle with no alignment move.

**Confirm the encoders provide both absolute and incremental**, or budget for two sensors.
Note the position loop then resolves to ABN counts, not encoder bits.

---

## Power-symbol lib_id trap — read before "Update Symbols from Library"

KiCad derives a power symbol's net from its **Value** field, not its `lib_id`. A symbol
copied from another rail and re-valued therefore works, while its `lib_id` still names the
old rail. Eight such symbols have been found on this project in two batches (2026-11-29):

| sheet | ref | lib_id said | Value says | actually feeds |
|---|---|---|---|---|
| CM4_GPIO | `#PWR021` | +3.3V | +5V | J505 5V decoupling |
| PSUs | `#PWR07` | +5V | +3.3V | `R709` pull-up, `U701` PGOOD |
| PSUs | `#PWR08` | +5V | +3.3V | R712 pull-up, U702 ST |
| RTC | `#PWR09` | +5V | +3.3V | U301 MCP7940N VCC |
| RTC | `#PWR022` | +5V | +3.3V | U302 VCC / C304 |
| CM4_GPIO | `#PWR0333` | +3.3V | +5V | was also unannotated (`#PWR`) |
| PSUs | `#PWR065` | +3.3V | +5V | **the +5V rail itself** |
| PSUs | `#PWR066` | +3.3V | +5V | |

All are corrected. The danger is specific: **Tools → Update Symbols from Library** can
rewrite Value from the library default. Before the fix that would have moved the
MCP7940N's VCC and two open-drain pull-ups from 3.3 V to 5 V — and the MCP7940N runs on
1.8–5.5 V, so it would not have failed loudly, it would just have put a 5 V part on a
3.3 V I2C bus — and reverted `#PWR065`, re-severing the 5 V rail and shorting 5 V to 3.3 V.

Re-run this check after any bulk symbol operation:

```
python3 - <<'EOF'
import sys,glob; sys.path.insert(0,'tools')
from kisexp import parse, walk
for f in sorted(glob.glob('*.kicad_sch')):
    r=parse(open(f).read())
    for n in walk(r):
        if not(isinstance(n,list) and n and str(n[0])=='symbol'): continue
        if not any(isinstance(c,list) and str(c[0])=='uuid' for c in n): continue
        lid=ref=val=''
        for c in n:
            if isinstance(c,list) and str(c[0])=='lib_id': lid=str(c[1]).strip('"')
            if isinstance(c,list) and str(c[0])=='property':
                nm=str(c[1]).strip('"')
                if nm=='Reference': ref=str(c[2]).strip('"')
                if nm=='Value': val=str(c[2]).strip('"')
        if lid.startswith('power:') and val!='PWR' and lid.split(':',1)[1]!=val:
            print(f, ref, lid, val)
EOF
```

**Cached library symbols are per-file.** `PSUs` and `RTC` cached neither `power:+3.3V` nor
`power:PWR_FLAG`; a flag placed without its cached definition cannot resolve its own pin
(ERC shows `Pin 1 [???, ?]`) and silently fails to connect. Copy the definition in from a
sheet that has it before changing a `lib_id` or placing a new power symbol type.


## BOM completion — paused 2026-11-29, needs a distributor API key

**State (2026-12-07).** 203 components. **Every component now has a footprint** — the
last two, `SW502` and the USB-C receptacle, were resolved on 2026-12-05/07. Only `H701`-`H501`
and `JP501` lack MPNs, all deliberately excluded from the BOM.

**Resistors are standardised on KOA** (one manufacturer, as requested), extending the
RK73H1E series already used for R220/R218. Scheme verified before use:
`RK73H1ETTP<EIA 4-digit>F`, AEC-Q200 thick film 1% 1/10W; 0 ohm is a different series,
`RK73Z1ETTP`.

**The open risk: availability is almost entirely unverified.** Of the 14 KOA values
assigned, exactly one is confirmed in stock (`RK73H1ETTP1212F`, 12k1, 84.5k at Digikey)
and one is confirmed **absent** (`RK73H1ETTP2982F`, 29.8k — correct code, not carried).
R711's MPN was cleared and flagged rather than left as a plausible but unstockable number.
The other twelve are scheme-derived only. A 1-in-2 failure rate in the sample means the
rest cannot be assumed.

**Why it stalled.** Bulk availability checking needs a distributor API:
- Digikey web fetch works once then returns 403 (rate limited)
- `lib_check_stock_availability` queries only the JLCPCB/LCSC catalogue, which has no KOA
- Web search cannot resolve individual part numbers reliably

**To resume**, put these in `cmb-cat/.env` (gitignored) and source it:
```
DIGIKEY_CLIENT_ID=...        # developer.digikey.com -> My Apps -> Create App
DIGIKEY_CLIENT_SECRET=...    # Product Information v4, OAuth "Client Credentials"
MOUSER_SEARCH_API_KEY=...    # mouser.com -> My Account -> APIs -> Manage (needs approval)
```
Then: re-verify the 12 unproven KOA values first, since they are already written into the
schematic; then work the remaining 69 parts, Digikey first and Mouser for anything Digikey
does not carry. Record MPN and manufacturer only — the user does not want distributor
order numbers.

**Decisions already made** (do not re-ask): bulk caps C713/C702/C719 are polymer aluminium
16 V; LEDs D203 green, D202 yellow, D201 green, D503 blue; H701-H501 and JP501 are board features and
are excluded from the BOM with no part number.

**Still needing a decision:** ferrite bead current rating (FB202/FB201/FB204/FB203, 220R@100M);
dielectric and voltage for the 10p, 22n, 1u, 100p, 470p and 6.8pF capacitors. The `J401`/`SW502`
part numbers that used to gate footprints are now resolved.


## Open decisions

**Current limiting on the 3.3 V going out to the FFC.** U12 (RT9742SNGV) was removed: the
`S` suffix puts its limit in the 0.6 / 0.7 / 0.8 A group, about 9x the 77 mA worst-case
CMC301 load (3x TMC6460 `IVCCIO_DRVOFF` at 25 mA max, plus EEPROM and expander) and *above*
the FH12's 0.5 A per-contact rating, so a fault could damage a contact without tripping it.

A resettable fuse was considered and rejected: holding 77 mA needs a 100-150 mA device, and
those carry 2-5 ohm series resistance - 150-375 mV at load on a 3.3 V rail, drifting upward
with age and each trip.

Want an adjustable-limit load switch set to **~200-250 mA**, roughly 3x max load and safely
under the contact rating. Candidates:

| Part | Range | Notes |
|---|---|---|
| `TPS2553DDBVR` | 75 mA - 1.7 A | SOT-23-6, 2096 in stock. No KiCad symbol. Note `TPS2553DBVR` (one D) was backordered; the suffix also selects enable polarity. |
| `MIC2008YM6` | 0.2 - 2 A | SOT-23-6 or 2x2 DFN, **KiCad symbol exists**, adds slew control and automatic load discharge - the discharge matters so a software power-cycle actually resets CMC301. |

The protection is the weaker half of the argument. The stronger reasons are **inrush**
(mating the FFC powered connects three TMC6460s' worth of decoupling across 3.3 V and can
brown out the CM4), the **enable pin** (cutting CMC301's supply is the only hammer left when
I2C and SPI are both wedged), and the **fault flag** into a spare expander input.

No current limit helps with an FFC inserted one position off, putting 3.3 V on a signal pin.
A keyed or asymmetric cable end is the only defence there.

**Keep 3.3 V on the FFC rather than regulating locally on CMC301.** An LDO does not reduce
FFC current - input equals output - so 5 V plus a local LDO carries the same 77 mA and burns
130 mW for headroom against a 5-8 mV drop that does not matter. Moving the load off CMB-CAT
entirely saves 75 mA of a ~500 mA design target, which does not change a regulator size
class; the LAN9252 at 194 mA is nearly 60% of the subtotal and is where the weight is.
CMC301 self-powering from its motor rail would free the conductors but leaves the CM4 driving
SPI into unpowered TMC6460s, back-powering them through their I/O ESD diodes.

---

## Footprints still unassigned

- **U202** (24LC32, EtherCAT config EEPROM) - SOIC-8 is the obvious choice but the field is
  empty, so it will not reach layout.
- **H201** (MountingHole_Pad on the EtherCAT chassis island) - empty.
- **J401** (USB-C receptacle, was J5) - part chosen 2026-12-05: **GCT `USB4105-GF-A`**, USB 2.0 16-pin,
  horizontal top-mount, 5 A, -40/+85 C, 296,283 in stock at $0.80. The design only uses
  VBUS / CC1 / CC2 / D+- / GND / shield - all four SuperSpeed pairs and both SBU pins are
  unconnected - so a 16-pin USB 2.0 part is right and the 24-pin receptacle was over-spec.
  Chosen over the mid-mount sibling `USB4110-GF-A` ($1.27, 243,942) for its **through-hole
  shield legs**: this is the power and provisioning port, it will see real insertion cycles,
  and SMD-only USB-C receptacles tear their pads off. Switch to the USB4110 only if height
  above the board turns out as tight as it did for the RJ45 - it needs a PCB cutout.

  **Done 2026-12-07. The reference is now `J401`, not `J5`** — the 24-pin symbol was deleted
  and the replacement auto-annotated to the next free designator. All 17 pins re-wired and
  verified: A1/A12/B1/B12 GND, A4/A9/B4/B9 VBUS, A5 CC1, B5 CC2, A6/B6 D+, A7/B7 D-, SH to
  `Net-(J401-SHIELD)` with `R406`/`C402`/`H401` intact. Only the unconnected SuperSpeed and SBU
  pins disappeared.

  **Use KiCad's stock footprint and 3D model, not a SnapEDA download.** KiCad ships
  `Connector_USB:USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal` and a matching
  STEP for this exact GCT part, citing the vendor drawing. The downloaded SnapEDA pair was
  checked against it and the geometry agrees to the micron after a uniform 1.075 mm origin
  shift — every signal pad, both shield tab pairs, both o0.65 NPTH. The stock one is better
  on convention: pad names match the standard symbol (SnapEDA merges tied contacts into
  `A1_B12`), one `SH` pad instead of four, `roundrect` pads, NPTH named `""`, and the SMD
  pads carry F.Mask properly — SnapEDA omits F.Mask and substitutes 12 hand-drawn polys,
  hard-coding mask expansion instead of following board rules.

  This still gates nothing about SW502 except access: rpiboot needs USB to a host, so however
  J401 is made reachable through the enclosure decides whether SW502 must be reachable too.
- **J504, J502, J503, J501** are **footprint patterns only, no orderable part** (decided
  2026-12-05). `in_bom` is set to `no` on all four and their part fields are cleared, so
  they drop out of a BOM export the way H701-H501, JP501 and TP502/4/6 already do. The footprints
  stay (1.27 mm SMD headers). J504 and J503 had a stale `Part Description` of `3pin 0.1"
  connector` from when they were 2.54 mm parts; that is gone.

**Why `GPIO_VREF` stays on carrier +3.3V.** CM4IO ties it to its `+3.3v`, but in CM4IO that
net *is* `Module401.84/86` — the reference design has no carrier regulator at all, so it is not
evidence for deriving VREF from the module. On CMB-CAT `U701`'s `EN` is tied to +5V, so the
carrier 3.3V is up whenever +5V is, independent of the CM4. Press SW501 and the CM4 powers down
while the LAN9252, expander and EEPROMs stay alive and can drive into CM4 GPIO pins. With
VREF on the carrier rail those pins stay referenced and clamp normally; on `PI_3V3` the bank
reference would be 0 V and every driven input would forward-bias its clamp diode into a dead
rail. `PI_3V3` carries only the power LED and its buffer, and nothing else should move there:
anything that must work while the CM4 is off (U302 driving `GLOBAL_EN` above all) has to stay
on U701.

---

## Verification before release

- Scan the assembled stack with `i2cdetect -y 0` against `docs/i2c-address-map.md`
- Confirm the TUSB320 `ADDR` strap matches the 0x60 recorded in that map
- Program each ATSHA204A's `I2C_Address` **before locking the config zone** — two parts both
  ship at 0x64 and the address is permanent once locked. This belongs in the production test plan.

---

> **Designators below are pre-2026-12-07 numbering.** The whole schematic was
> re-annotated on that date (sheet-number x 100 blocks). These historical entries
> are left as written; cross-reference `docs/annotation-map-2026-12-07.md` if you
> need to find a part named here in the current schematic.

## Closed since raised

- Stale `+12v` hierarchical pins on the PSUs and RTC sheet boxes — removed
- MUN12AD01 PGOOD divider (R16/R23) — removed; PGOOD is open drain and pulls up to 3.3 V
- `TV_OUT` and `CAM_GPIO` labels — removed
- Duplicate I2C address table in `RTC.kicad_sch` — now a single instance
- GPIO label rename from `cm4-pin-plan.xlsx` — 42 labels across 21 nets, ERC unchanged
- `SPI0_CE0` → `SPI0_CE0_N` suffix — fixed in schematic and spreadsheet
- GPIO44/45 naming — spreadsheet now matches the schematic's `SDA0` / `SCL0`
- LAN9252 passives and oscillator placed and wired on `ethercat.kicad_sch` — FB1-FB4, C66-C83,
  R34-R36, Y3, 5 PWR_FLAGs; 25 U16 pins wired, 1 no-connect; all 10 new nets verified against
  the exported netlist
- LAN9252 symbol swapped from TQFP-EP64 to QFN-64 (`LAN9252I/ML`), TQFP symbol and footprint removed
- Sheet paper sizes set: EtherCAT / CM4_GPIO / CM4_HighSpeed / PSUs on US Ledger, RTC and root on US Letter
- RTC swapped PCF85063AT (0x51) to MCP7940N (0x6F); D3 BAT54C removed, VBAT direct to J6
- RTC wake chain migrated +5V to +3.3V - R19, R20, C22 and U14 pin 5. MFP needs its pull-up
  to VCC, and 5 V on it exceeded the VCC+0.3 V absolute maximum; fixing R19 alone would have
  broken the wake circuit, since the pulse coupled through C24 is only as large as the swing
  on nRTC_INT and a 3.3 V step leaves U14's input at 1.7 V, above V_IL for a 5 V LVC gate
- Y2 crystal X32K768S301 (unavailable) to ABS07-32.768KHZ-7-T, 7 pF CL, same 3215 footprint.
  C50/C61 6.8 pF load caps added - the MCP7940N has none internally where the PCF85063AT did
- 74LVC1G07SE-7 (unavailable) to SN74LVC1G07DCK3 across all five instances, the library
  symbol and both cached copies, so an update-from-library cannot revert it
- LAN9252 VDD33 (pin 5) moved off FB3 to +3.3V direct; FB3 now feeds pin 58 alone
- LAN9252 LED strap direction corrected - the strap value latched at reset selects
  open-drain vs open-source, so the LED must follow it
- Shield and chassis grounding unified across all four connectors - see
  `docs/chassis-grounding.md`
- C1 (100n 16V 0402) on the MagJack centre taps replaced by C107 (1n/2kV 1206)
- U10 address straps: A0/A1/A2 to GND through R67 (0R) giving 0x50. The 24LC32 has **no**
  internal pulls - *"these inputs must be connected to either VCC or VSS"* - unlike onsemi's
  CAT24C32. WP is on jumper JP1 with R16
- J20 (30-way FFC) replaced by J21 (FH12-24S-0.5SH(55))
- SW1 (rpiboot) specified: **Alps Alpine `SSSS811101`**, SPDT 1-pole 2-position slide, side
  (horizontal) actuator, 1.5 mm travel, SMD right-angle, 6.7 x 2.6 x 1.4 mm, -40/+85 C,
  22,667 in stock at $1.33. Chosen side-actuated so it reaches the board edge like the other
  connectors, since the top surface is covered in the installed product.

  Temperature did most of the filtering — the cheap, popular, small ones are all +70 C parts
  and would each have become the board's new limiting component: Nidec `CUS-12TB` (-20/+70,
  72,926 stock), C&K `OS102011MA1QN1` (-30/+70, 125,102), E-Switch `EG1218` (-20/+70), C&K
  `AYZ0102AGRLC` (-10/+60). `SSSS811101` is the only side-actuated part that clears +85.

  **Terminal spacing is deliberately non-uniform** — 3.0 mm then 1.5 mm, middle terminal
  0.75 mm off centre. The SnapEDA footprint was verified dimension-by-dimension against Alps
  SSSS8 catalogue Drawing No.3 and is correct, including the 2x o0.9 locating holes 3 mm
  apart and the four 1.0 x 0.8 mm ground pads on an 8.3 mm outer span. Installed as
  `cmb-cat:SW_SSSS811101` with Alps' own STEP.

  **Terminal 2 is the common** ("C" in the Alps circuit diagram), and KiCad's `Switch:SW_SPDT`
  independently puts its pole on pin 2, so the existing wiring is already right: pin 2 =
  `nRPIBOOT`, pin 1 = GND, pin 3 = no-connect. Keep the stock symbol — SnapEDA's is three
  unnamed passive pins with no switch graphic.
- Power-LED buffer U5 moved off the carrier +3.3V onto `PI_3V3` (C17 moved with it, C32 added
  to keep the carrier rail decoupled). The indicator is now wholly in the CM4 domain, which
  removes the ~1 mA path that used to flow `PI_3V3` -> D5 -> R10 -> U5's output clamp into an
  unpowered carrier rail. `GPIO_VREF` deliberately stays on carrier +3.3V — see below
- EtherCAT MDI pair polarity corrected on both ports, 2026-12-05. Every pair reached the
  connector inverted: the LAN9252's positive output arrived on the pin documented as negative
  (`TXPA` -> `J18.2` = TX-, and the same for TXN/RXP/RXN on both ports). Harmless across the
  transformer, which is why it survived earlier review — the inversion only shows up when you
  carry the trace through to the connector pinout, where the mating cable fixes polarity and
  there is no standard to fall back on for a custom 5-pin JST. Fixed at the PHY side by
  swapping which net lands on pins 1/3 and 6/8 of T1 and T2, leaving J18/J19 untouched.
  Verified end to end: `TXPA -> T1.1 (TD+) ~ T1.16 (TX+) -> J18.1 (TX+)` and equivalently for
  all eight pairs. Exactly 16 nets changed, U16's own pins never moved, centre taps untouched,
  and the swapped terminations are identical parts (49R9, 10p 50V), so the swap is symmetric.
  Pulse's own KiCad symbol, downloaded afterwards, confirms the pin names the finding rested on
- EtherCAT magnetics `TG110-E050N5xx` (NRND) replaced by Pulse `HX1188NLT`. Pin functions map
  1:1 and the netlist is byte-identical across the swap, so no rewiring was needed — verified
  against Pulse drawing PS-2005.001-G rev H sheet 2, which marks pins 9-11/14-16 as the media
  side. Built `cmb-cat:Transformer_HX1188NL` (datasheet pin names, TG110 pin coordinates kept
  so the existing wires hold) and `cmb-cat:Transformer_HX1188NL_SO-16` to the datasheet's
  suggested land pattern. The stock `Transformer_Ethernet_Halo_N5_SO-16_7.11x12.7mm` was close
  but not right. Cross-checked afterwards against Pulse's own KiCad download, which ships an
  IPC-generated `SOIC127P940X597-16N` rather than the drawn pattern — a third set of numbers
  again. Measured against the real lead (toe +-4.70, heel +-3.81, 0.51 wide, from sheet 3):

  | land pattern | inner | outer | heel fillet | toe fillet |
  |---|---|---|---|---|
  | Pulse suggested — **in use** | 6.86 | 10.16 | **0.38** | 0.38 |
  | Pulse's KiCad download (IPC) | 7.11 | 10.30 | 0.26 | 0.45 |
  | stock KiCad Halo N5 | 7.60 | 10.35 | **0.01** | 0.47 |

  The stock footprint put the pad's inner edge at 3.80 mm with the lead heel at 3.81 — no heel
  fillet at all. The IPC one is serviceable; the vendor pattern is balanced, so it wins.
  Pulse's symbol pin names were also checked and match ours exactly, pin for pin.
  3D model is Pulse's own `HX1188NL_3D.STEP` (declared in INCH, so no scaling), verified by
  rendering the board: leads land centred with 0.38 mm of pad showing at heel and toe, body
  seated at Z=0 and 5.969 mm tall against the datasheet's .235 [5.97]
- `cmb-cat.pretty` duplicate removed from the global footprint table — the global entry used
  `${KIPRJMOD}`, which resolves to nothing outside the project and hid the library from the
  Footprint Editor
- TMC8100 symbol and footprint added to the project library; part not yet placed
- Watchdog pet line buffered (U8) with R69 pull-up and D3/R11 heartbeat LED
- VBUS connected end to end - J5's four USB-C VBUS pins (J5 is now J9) reach U13 pin 2 (TPS2121 IN2)
  through C40/D7/R30. The board previously could not be powered over USB-C at all; only J4
  worked, and the USB-C VBUS pins fed nothing but R15, a 900k sense resistor into VBUS_DET
- PGOOD_3V3 routed from U7 pin 3 to U11 pin 10 (PCA9538 IO7) — **later reversed**: U11 was
  replaced by U3, and routing PGOOD to an expander powered off the rail it monitors is
  pointless. PGOOD now only sinks D1 through R12 from +5V. The two orphaned `PGOOD_3V3`
  sheet pins are left over from this and should be deleted
- R72 (0R, DNP) inserted between the CM4's +3.3v outputs (Module1 84/86) and the board
  +3.3V rail, removing the power-output conflict against U7's VOUT
- C81/C82 18 pF -> 15 pF to match the ABM8's 10 pF CL; Note 32's three conditions confirmed
- Nine PWR_FLAGs added (ethercat x4, PSUs x4, RTC x1); ERC errors 49 -> 9
- D4 (BAT54J on U13's GND pin) verified as TI's documented reverse-polarity configuration
  (TPS2121 datasheet sec 10.6), not a wiring error. Note the datasheet's caveat: the OV/PR
  control-pin thresholds are referenced to system ground and must be recalculated for the
  diode's forward drop, and a resistor in parallel with D4 would reduce it

