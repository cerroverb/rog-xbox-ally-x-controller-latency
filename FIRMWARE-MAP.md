Control paths in ASUS MCU firmware v322 (FGA80101.RC74XA.322, bank A). Addresses are offsets in the 256 KiB image, which is also the code address. RAM is at 0x80000 (gp = 0x80000), peripherals at 0xf01000 and 0xf02000 (IT83xx map: GPIO 0xf016xx, SPI master 0xf026xx, timers 0xf01fxx, USB device 0xf02fxx).

Timing

- Tick: a hardware timer interrupt every 1 ms (0x3894, set up at 0xa300). It raises event 1 (report scheduler, HID idle rate) and event 6 (input processing) on every tick and counts ticks at 0x801a0.
- Software timers in the same interrupt fire every 5, 10, 30, 50, 100, 500, 1000 and 60000 ticks. The 5-tick timer runs 0x9266, which raises event 5 (button scan). The 50-tick timer drives the back-button hold counter.
- Main loop 0x248c never sleeps. Events are bytes at 0x80000-0x8001f, dispatched by 0x9562 through the table at 0x19698.
- HID SET_IDLE (0x44b4) stores the host's idle value times 4 in ticks, which confirms the 1 ms tick. Linux sends SET_IDLE 0, so no report is sent on a timer.

Buttons

- Scan: event 5 handler 0x881e walks the button table at 0x1950c (19 entries of 20 bytes: GPIO data register, bit mask, press count, release count, active level, press callback, release callback, button id).
- Debounce: a press is accepted when its counter (0x82130 + n, cleared by any inactive scan) has reached the press count (4), so on the 5th consecutive scan. After a press the release counter (0x82199 + n) is preloaded with the release count (10), so the release is taken on the first inactive scan. Only when 0xbaec is true (USB suspend with remote wakeup armed) is the release counter cleared instead, giving a 10-scan release.
- Wiring (GPIO data register byte and bit, button id, output): 1608.1 id 0 D-pad up, 1602.1 id 1 D-pad down, 1602.6 id 2 D-pad left, 1602.5 id 3 D-pad right, 1607.2 id 4 L3, 1601.0 id 5 R3, 1601.5 id 6 LB, 1601.2 id 7 RB, 1608.0 id 8 A, 1602.0 id 9 B, 1601.3 id 10 X, 1601.7 id 11 Y, 1602.4 id 12 View, 1601.4 id 13 Menu, 1601.1 id 14 and 1607.4 id 15 (type 2 outputs 0x8e and 0x8f), 1607.3 id 18 Xbox, 1602.3 id 19 and 1602.2 id 20 back buttons. Ids 16 and 17 are the digital LT and RT, set from the analog triggers.
- Press: callback 0x11636 reads the button's mode from the table at gp+0x49c (defaults from 0x1b4dc, 4 bytes per button, mode 2 for all) and its output from the profile at gp+0x48c (defaults from 0x1b54c, 22 bytes per button: type, output code, ...). The direct path 0x10ef4 sets the output bit. Release callback 0x11ddc clears it through the switch at 0x116be.
- Output codes: 1 A, 2 B, 3 X, 4 Y, 5 LB, 6 RB, 7 L3, 8 R3, 17 View, 18 Menu, 19 Xbox (bits 0-10 of the button word gp+0x506), 9-12 D-pad (gp+0x51e), 13 and 14 digital triggers (0x82062, 0x82063), 15 and 16 stick targets.
- The press and release paths only change gp+0x506 (and call 0xfe62 for USB remote wakeup). On every tick 0x1464a compares gp+0x506 with the last sent word (gp+0x504), copies it into the report (0x8055d) and sets gp+0x519, so a scanned change reaches the report in the same or the next tick. In the patched firmware the scan runs just before 0x1464a in the same tick.
- Ids 14 and 15 (profile type 2, codes 0x8e and 0x8f): the press path 0x11008 sets 0x8200b or 0x82017 (modifier flags checked by the mode 2 press path for combos) and queues event 0x4023 with the press or release state (0x75ca -> 0x44c4) into an 8-entry queue at gp+0x68c (head gp+0x689, tail gp+0x68a). 0x4950 sends the queue head as a vendor report on the N-KEY interface as soon as that endpoint is free, so these buttons have no extra delay after the scan.
- Back buttons: press callback 0xfad8 and release callback 0x13326, with slots in the table at 0x1b528 (copied to gp+0x490). A 50 ms counter (0x14e7c) separates taps from holds of 500 ms or more for macro modes. When mapped to a gamepad button they follow the button in real time.

Sticks

- Sampling: one 12-bit sample per axis per tick from an external ADC over SPI (0x15b4c, chip select GPIO 0xf01603 bit 5, data 0xf02600). Channels: left X 0, left Y 1, right X 4, right Y 5.
- Averaging: 0x10326 stores the sample in a 16-entry ring (left 0x82700/0x82720, right 0x82780/0x827a0, shared index 0x82000 stepped at 0x12c1c) and returns the mean of all 16.
- Calibration (0x104e2): offset from the stored centre (0x820d0, 0x820d6, 0x820dc, 0x820e2), multiplied by a separate gain for each of the four directions (32-bit, 0x821c5-0x821e1), divided by 100 with rounding.
- Polar form: angle 0-360 degrees from the tangent table at 0x1b178 (0x103be), length by square root (0x104a2).
- Shaping (0x107aa): inner and outer deadzone in percent of the calibrated range (left 0x8200d/0x8200e, right 0x8200f/0x82010), a 4-point response curve (0x10740, points at gp+0x494, defaults 20/40/60/80 percent from 0x1b4cc), anti-deadzone per mille (0x821f5), back to X and Y with the sine table at 0x1b1d4, clamped to +-32767. These are the values the Linux driver exposes as axis_xy_*/deadzone, curve_* and anti_deadzone. None of it keeps state between ticks.
- Send: the routine 0x12a64 runs every tick from 0x7054 (event 6). It compares only the upper byte of each 16-bit axis with the last sent one. 0x1464a copies the full values into the report (0x1457a, with the stick remap lookup) and sets gp+0x519 only when an upper byte changed.

Triggers

- Sampling and averaging: 0x1095c, the same 16-sample ring and mean as the sticks, channels 2 (left) and 3 (right), rings at 0x82740 and 0x82760.
- Result: an 8-bit value (gp+0x525 left, gp+0x517 right). 0x1464a converts it to 10 bits ((0x80 - v) << 3, clamped to 0x3ff) into report bytes 9-12 and sets gp+0x519 when the 8-bit value changed.

Rumble

- Output report 0x0d (SET_REPORT) carries the two motor strengths. The command handler 0xbde2 scales them (0x14516) and writes them at once over the SMBus block to the two haptic drivers at 0xb0 and 0xb2 (0x10dac). No averaging or timer in between.

Gyro

- Not handled by the controller MCU. The X20 has a TDK InvenSense ICM-42607 on the processor's own I2C bus (ACPI ICM42607, i2c-1 under AMDI0010:01). On kernel 7.3.9 no driver binds to it: inv_icm42600 does not list the ICM-42607, and ICM-42607 support was still a patch series on the kernel lists. So the gyro is not available to Linux there at all, independent of the controller firmware.

Report and USB

- Report 0x0b, 16 bytes, built from the snapshot at 0x80550 by 0xf850 only when gp+0x519 is set (cleared on use).
- 0x5708 checks the IN endpoints and, when the gamepad endpoint is free, asks 0x4950 for a report and writes it with 0x4aea (endpoint table 0x19bf0). Nothing in this path waits on a timer; the host polls every 1 ms.

Jitter

- Source: the 12-bit ADC samples. Stock firmware hides their noise twice: the 16-sample mean and the upper-byte send gate.
- With averaging removed (patch default), rest noise reaches the report. Measuring it needs a run at rest with the patched firmware: usb-rate.py with a dump, then the spread of each axis around its centre.
- Remedies, in order of cost: the inner deadzone the driver already exposes (axis_xy_left/deadzone and axis_xy_right/deadzone, percent, applied in 0x107aa, no flash), a short average (patch-v322.py --avg 2 or 4, 0.5 or 1.5 ms of lag), or the deadzone in the game.
- The patch sends every tick, so noise shows as changing values in a steady 1000 reports per second, not as extra reports.
