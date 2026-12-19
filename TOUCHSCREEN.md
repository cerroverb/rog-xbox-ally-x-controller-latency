Touchscreen firmware of the ROG Xbox Ally X (RC74XA), as far as it was unpacked. Not disassembled.

- Source: ASUS "Touch_Panel_FW" 0023 for RC74XA, ASUS_RC74XA_0023_Touch_Panel_FW_Update.exe, sha256 59f502f597396fe41ebcf6e9a2f21f3cddde2b21037d8013ec40ff4a45916f25.
- The file is an Inno Setup 6.1.0 installer whose setup loader offset table (at 0xef854) is 0x25618 bytes lower than the real data, so innoextract does not recognise it. Correcting the table (offsets plus 0x25618, table CRC32 recomputed) and adding the "Inno" header pointer at 0x30 in a copy lets innoextract (1.10-dev from source) read it. The Inno part only holds ASUS helper tools.
- The firmware is in a 7z archive appended at 0x417350: Install.bat (pnputil -i -a *.inf), an inf, a catalog and RC74XA-TouchPanel_50-0023.cap.
- The .cap is a UEFI FMP capsule (Windows firmware driver class, ESRT GUID 23674958-9a99-30cf-946a-56ff1b0546d0, version 0x23). It holds an embedded x86-64 UEFI update driver and an image authenticated with a PKCS#7 signature (EFI_FIRMWARE_IMAGE_AUTHENTICATION). A modified image would not pass the firmware update path.
- The image inside is 122720 bytes for a FocalTech FT3610 (string FT3610XP004), header "MSS1" with version 0x23 and "AIOH". Opcode statistics point to an 8051 core (the 0x02 long jump is about four times more frequent than chance; no ARM or RISC-V patterns), with banked code since it exceeds 64 KiB. Inference only.
- On the X20 the touch controller is the I2C HID device FTCS1000:00 (2808:5572) on the processor's own I2C bus, separate from the gamepad MCU.
