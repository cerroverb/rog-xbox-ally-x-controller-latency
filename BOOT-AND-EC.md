Boot code, loader entry and the embedded controller link of the RC74XA controller MCU, read from ASUS MCU firmware v322 (FGA80101.RC74XA.322) and ASUS EC firmware RC74XAAS301 (from the RC74XA BIOS package 301). Controller addresses are offsets in the 256 KiB MCU image (bank A). EC addresses are offsets in the 368 KiB EC image; the EC runs that image 0x1800 lower (a jump table at runtime 0x5034c sits at file 0x51b4c). No ASUS file is included here.

Controller boot

- Reset jumps to 0xc00, which copies data, clears RAM and calls 0xdd6.
- 0xdd6 reads the slot table at 0x3fc00. If the word at 0x3fc1a is not 0x1b4c it runs the ITE loader at 0x1e000 (USB 048d:89dc). Otherwise it checks the bank chosen by the byte at 0x3fc18 with 0x800 (negated byte sum from header+2 to the bank end against the big-endian header word), tries the other bank on a mismatch, and runs the loader only when both fail. A good bank is started by mapping its last 1 KiB as the vector table (0xd92) and jumping to 0.
- No pin, button or timing window is checked on the way. The only fallback is a checksum mismatch.
- The application never starts the watchdog: its setup (0x15c90) and feed (0x15d22) routines have no callers. The exception vectors (0x298e-0x2998, 0x29aa) are self loops. An image with a valid checksum that faults stays in the loop, with the USB pull-up on, until the chip loses power.
- 0x836 is an I2C slave loop at address 0x5b (set up by 0xcf4: 0xf01c08 = 0x5b), with command 0x0b reading memory at a 24-bit address. Nothing in the image calls it.

Loader entry from the application

- 0x4c4e quiesces (0x1663c), detaches USB (0x188f6) and jumps to the loader at 0x1e000.
- It is reached from the USB update sequence (0x3c22 and 0xc0ca, after 0x12fae(1) saves the power state to flash) and from EC I2C command 15 (0x825a). Both are handled by the running application.
- Flash byte 0x3c0c0: 1 when the power state was saved before a USB detach. Init (0x6758) then restores that state and starts the sticks at once, and rewrites the byte to 2. Otherwise the application starts in power state 5 with the sticks off and waits for the EC.

Controller side of the EC link

- I2C slave address 0x71 (0xf01c08, 0xf02f50). The EC writes a0 CMD 04 DATA and reads with a1 frames. The parser at 0xad1a hands the command (0x80101) to 0x80d0, whose table at 0x80f4 has 24 entries.
- Commands with handlers: 1 (0x8124) power state, the EC sends 0 (S0), 3, 4 and 5; the transitions 5 to 0 (0x85d6) and 0xc3 to 0 (0x8600) power the sticks up. 2 (0x8166), 4 (0x8186), 5 (0x8194), 6 (0x81b8), 7 (0x81be) standby: 0 enter (state 0xc3), 1 leave. 8 (0x8214), 13 (0x8224), 14 (0x8238), 15 (0x825a) jump to the loader, 16 (0x8278) gamepad processing on or off (0x82068), 17 (0x8358), 20 (0x837c), 21 (0x839e), 24 (0x83ce). 3, 9-12, 18, 19, 22 and 23 are not handled.
- Input processing 0x7054 runs only when 0x82068 is 1, 0x82066 is 0 and 0x82042 is 1. 0x82042 is set 300 ticks after stick power-up (countdown 0x820c7, armed by 0xe6ce from 0x8e76). 0x82066 is set by a USB vendor command (0xc46c), not over I2C.
- The EC enables a wake input on its GPIO 114 at startup (0x2a6ea). Its handler 0x2a72c starts a status read of the controller (a1 00 01). Reply 0xd2 marks the controller ready, 0xd1 marks it for switch-off (0x2a922).

EC

- ITE IT51378 (string in the image) with a RISC-V core (RV32 with compressed instructions). In a listing decoded as RV64, c.addiw is really c.jal.
- The controller is on SMBus channel 4 at address 0xe2 (8-bit). The transfer routine is 0xa2de (channel, address, write length, write buffer, read length, read buffer). The EC also addresses 0xc4 on the same channel.
- Requests to the controller go through a queue. 0x2a9f6 appends a request code above 0xb0 to a 13-entry ring at 0x801010 (write index 0x801020, read index 0x80101d), only while the controller supply is on. The request being sent is held in 0x801021 and retried until the transfer succeeds. 0x2ab38 maps the code through the table at runtime 0x50fe4 to a sender:

  b1 cmd 1 data 0, b2 cmd 1 data 3, b3 cmd 1 data 4, b4 cmd 1 data 5, b5 cmd 5 data 0, b6 cmd 5 data 1, b7 cmd 7 data 0, b8 cmd 7 data 1, b9 cmd 13 data 0x80, ba cmd 13 data 0, bb cmd 17 data 1, bc cmd 20 data 1, bd cmd 21 data 1, be cmd 21 data 0, bf cmd 16 data 1, c0 cmd 16 data 0, c1 cmd 15, c2 status read, c3 read of cmd 20, c4 cmd 23 data 1, c5 cmd 23 data 0, c6 cmd 24 data 0, c7 cmd 24 data 1.

- The senders check bit 5 of 0x80030a (host window byte 0x0a at 0xfedd830a). The bit is set when the controller answers the status read with 0xd2 (0x2a972) and cleared when the EC switches the controller off.
- Host commands on port 0x6c (the ACPI method \_SB.PCI0.SBRG.EC0.ECM1, dispatcher 0x1d2b8, table at runtime 0x5034c) that queue controller requests: 0x0e queues c1 (command 15), 0x0f queues c2, 0x97 queues c0 (gamepad processing off), 0x98 queues c7 when power saving is off and c0 when 0x80016e bit 7 is set, 0x99 queues c6 (when 0x80016f bit 5 is set) and bf. 0x86 switches the controller off when the off countdown is pending. 0x8c runs the shutdown sequence 0x1edbe (cause code 0xf6 in 0x800440).
- Controller supply: EC GPIO 96. 0x27bf2 switches it on, 0x27c4e off and clears bit 5. Every switch-off is followed by 0x28f16, which clears the ring (the held request in 0x801021 survives).
- In the power-on path 0x1e4c6 the EC switches the controller off and on again if the countdown 0x800175 is pending, then queues b1, b5 or b6, bf and b8. A controller started this way gets S0, the gamepad on and the standby exit, so its sticks power up and input processing starts 300 ticks later.
- The countdown 0x800175 is armed by the standby path once the controller has acknowledged (0x80016f bits 2 and 3, set only after controller replies), by the sleep entry path 0x1ed38 (reached from 0x1dea2), and by two timers in 0x43fea that run while 0x80045e bit 3 is set (set by the shutdown paths; entry 0 of the watched-flag table at file 0x53994): one starts at 950 at shutdown and arms at 170, the other starts at 700 and arms at 5.
- The shutdown sequence (0x1edbe, 0x1eac4) drives EC GPIO 36 low. While it is low, the queue task 0x2ace0 clears the ring and the held request.

Host access to EC RAM

- Port 0x66 command 0x92 with two data bytes (address high, low) returns the byte at 0x800000 + address. Command 0x93 with three data bytes (address high, low, value) writes it (handler 0xaffc/0xb02e, address built at 0xb08c and 0xb0c8). Both reach 0x800000-0x80ffff, which includes the controller queue, the held request and the off countdown.
- The standard ACPI read and write commands 0x80 and 0x81 (0x18726, 0x18742) only reach 0x800300-0x8003ff, the same 256 bytes the host sees at 0xfedd8300.
- The command table of port 0x66 (0x1815c, tables at runtime 0x5003c and 0x4febc) also maps 0x86, 0x97, 0x98 and 0x99 to the same handlers as port 0x6c.
- tools/rc74xa-ec is a kernel module that sends 0x92 and 0x93 through the kernel's ec_transaction(), which holds the EC driver's lock, so its transfers never interleave with ACPI EC traffic. The EC finishes a port 0x66 command before it reads the next one, so a sequence sent from the module completes before the EC main loop runs again.

Controller power cycle at runtime

- Command 0x98 sets 0x8003a0 bit 1. With 0x800175 nonzero, command 0x86 then cuts GPIO 96 (0x27c4e), clears the ring (0x28f16), waits on the hardware timer (0x12768, no task switch) and, because of that bit, calls 0x27050, which switches GPIO 96 on again and queues bb (without AC), b6, bf and b8. No b1 is queued on this path.
- The held request 0x801021 is not touched by 0x28f16 and survives the cut.
- rc74xa_ec "cycle" sends 0x98, writes 0x28 to 0x800175, sends 0x86 and replaces every queued entry with c0 before the EC can send any of them.

Loader entry when the application faults early in start-up

- The EC sends nothing to the controller until bit 5 of 0x80030a is set by the controller's 0xd2 status reply. An application that faults before it answers that read never receives a command, and USB enumeration does not complete either.
- rc74xa_ec "cycleflood" runs the power cycle above and then, for 1.5 s, keeps the ring filled with c0 followed by c1 and keeps bit 5 set. The EC then sends commands 16 (data 0) and 15 as soon as the controller's I2C slave answers, and the controller enumerates as 048d:89dc (ITE Upgrade Mode).
- In upgrade mode fwupd main (asus-hid, quirk HIDRAW\VEN_048D&DEV_89DC with is-bootloader) writes bank A with fwupdtool install-blob, and fwupdtool firmware-dump reads the whole flash back.
- Leftover c1 entries and a held c1 send the controller straight back into the loader after the next power-on. Write 0 to 0x801021 and copy the read index (0x80101d) into the write index (0x801020) before cycling it into the application.

Watched-flag table

- File 0x53994, 14-byte entries: flag address, bit mask, debounce counter address, threshold, handler. Walked by 0x43a84. Entries: system off (0x80045e bit 3) 0x43fea, AC present (0x800344 bit 0) 0x4428c, 0x800751 bit 0 0x442b8, 0x800352 bit 5 0x442d4, 0x80128d bits 0, 3, 4, 2, and 0x80030a bits 0 and 1 (key codes 50/118 and 33/6).
