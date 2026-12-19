Input latency of the ROG Xbox Ally X built-in controller (RC74XA, USB 0b05:1b4c, MCU firmware v322), measured on Linux and traced in the controller firmware.

The controller MCU is an ITE IT8297 (Andes NDS32 core). Its firmware comes from the ASUS "ROG MCU Firmware Update tool" V322 (ROGMCUFWupdate_V322_18143_1.zip, sha256 30fb4cb99ebf18cc461f5a7718f4675665463ac6cb0537f165b1ce9d6d982657). The image inside, fw/FGA80101.RC74XA.322.bin, is not encrypted and was read with GNU binutils 2.40 objdump built for nds32le-elf. Peripheral register names follow the IT83xx map in Chrome EC (chip/it83xx/registers.h). No ASUS file is included here.

Findings, all on firmware v322:

- USB is not the bottleneck. The gamepad endpoint has bInterval 1 and the host polls it every 1 ms. hid-asus-ally passes every report on without throttling.
- The firmware runs on a 1 ms tick. Its HID SET_IDLE handler stores the idle value times 4 as ticks (HID idle unit 4 ms), and its software timers fire at 5, 10, 30, 50, 100, 500, 1000 and 60000 ticks.
- Buttons are read straight from the MCU's GPIO pins every 5 ticks (5 ms). A press is only reported on the 5th consecutive scan that sees it, so a press leaves the controller 20 to 25 ms after the contact closes. Releases are reported on the first scan (0 to 5 ms). The press count is byte 4 in each 20-byte entry of the button table, which holds 19 buttons including the back buttons.
- Measured with tools/mic-click.c and tools/click-delay.py (built-in microphone, kernel timestamps on both sides): 74 presses of A took 17.9 to 26.2 ms from click to USB report, median 22.2 ms. Releases took 0.2 to 2.9 ms.
- Sticks are sampled from an external ADC over SPI once per tick. The value reported is the mean of the last 16 samples, a 16 ms moving average, which on average delays stick movement by about 7.5 ms. The triggers use the same 16-sample average.
- A stick report is only sent when the upper 8 bits of an averaged axis change. In a recorded run all 8149 stick reports differed in an upper byte and none only in a lower byte. While a stick moves this gives about 550 to 575 reports per second, at rest none.
- Mapped back buttons follow the physical button in real time (press and release), on the same 5 ms scan.

For comparison, Gamepadla lists about 4 to 11 ms total button latency for wired DualSense and Xbox Series controllers.

FIRMWARE-MAP.md lists every control path (buttons, sticks, triggers, report), the addresses involved and what is needed to handle stick jitter.

Boot and update, as read from the image:

- The flash holds a boot area (0x0000-0x1fff), application bank A (0x2000-0x1dfff), an ITE recovery loader (0x1e000-0x1f3ff, not shipped in the update file), bank B (0x20000-0x3bfff) and per-unit data from 0x3c000.
- At boot, a table at 0x3fc00 selects the bank. Each bank is checked with a 16-bit checksum: the negated byte sum from header+2 to the bank end must equal the big-endian word at the bank header. On failure the other bank is tried, and if both fail the recovery loader runs (USB 048d:89dc). There is no signature.
- The fallback covers checksum mismatches only. The application never starts the watchdog and its exception vectors loop on themselves, so an image with a valid checksum that faults stays stopped until the chip loses power. After boot, the loader is reached only through code in the running application (the USB update sequence or EC I2C command 15). The EC can however power-cycle the controller at runtime and send command 15 early in start-up, which reaches the loader even for an image that faults. BOOT-AND-EC.md has the details, the controller's I2C commands, the EC side of the link and that procedure.
- fwupd main (asus-hid write support, fwupd pull request 10750) writes only bank A. On a unit read back with fwupdtool firmware-dump, banks A and B were both identical to the ASUS v322 image.

Tools:

- tools/usb-rate.py SECONDS [DUMPFILE]: per-endpoint report rate and gaps from usbmon kernel timestamps. Run as root.
- tools/mic-click.c: records the built-in microphone (hw:1,4) with a CLOCK_MONOTONIC time per sample. The microphone path may need enabling first: alsaucm -c hw:1 set _verb HiFi set _enadev Mic. Build with gcc -O2 -o mic-click mic-click.c -lasound.
- tools/click-delay.py CLICKFILE USBDUMP: pairs button clicks with USB reports and prints press and release delays.
- tools/rc74xa-ec: kernel module (build with make against the running kernel's headers) that reads and writes EC RAM through EC commands 0x92 and 0x93 and runs the controller power cycle and loader entry described in BOOT-AND-EC.md. Use: echo COMMAND > /proc/rc74xa_ec, then cat /proc/rc74xa_ec.
- tools/patch-v322.py ASUS_IMAGE OUTPUT [--avg N] [--keep-scan]: makes a lower-latency copy of the ASUS v322 image. Press count 0 on all 19 buttons, button scan every 1 ms, stick and trigger averaging over N samples (default 1), stick values sent on every input pass, and the stick length square root using shifts instead of divisions. It checks the input sha256 and every original byte, and recomputes the bank A checksum. 46 bytes change, all in bank A. Flashed with fwupdtool install-blob (fwupd main) on one RC74XA unit and read back: bank A matched, everything else unchanged. Measured afterwards: A press click to USB report median 1.65 ms (50 presses, p90 3.09 ms) instead of 22.2 ms; sticks exactly centred at rest without averaging (spread 0 over 10 s); 594 reports per second, because one input pass of the firmware takes about 1.7 ms (see below). Use at your own risk; the ASUS image restores the stock behaviour.

Why not 1000 reports per second: the firmware raises one input pass per 1 ms tick, but a pass of the patched firmware takes about 1.7 ms, so tick requests merge. Timing experiment builds (measurements/README.md) put each stick at about 0.24 ms, the 1 ms button scan at about 0.12 ms and the triggers at about 0.02 ms per pass. The rest of the per-tick work (report sending in event 1, the tick interrupt with its software timer divisions, the other event 6 routines and the main loop) already takes about 1 ms on its own: without any stick or trigger work the firmware reaches 973 passes per second. A tight loop runs at about 12 million simple instructions per second, while the normal per-tick code runs far slower than that, which suggests stalls fetching code from flash (inference). Reaching 1000 would need the per-tick work restructured, not a few changed bytes.

measurements/ holds the USB captures and click test results. TOUCHSCREEN.md describes the touch panel firmware package (FocalTech FT3610, signed UEFI capsule), which was unpacked but not disassembled.
