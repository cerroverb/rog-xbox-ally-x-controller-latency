"""patch-v322.py ASUS_IMAGE OUTPUT [--avg N] [--keep-scan]: lower the input latency of ASUS MCU firmware v322 (RC74XA).

ASUS_IMAGE is fw/FGA80101.RC74XA.322.bin from the ASUS "ROG MCU Firmware Update tool" V322. Every change checks the
original bytes first and the bank A checksum is recomputed, so the boot code accepts the result. Changes:
  buttons   press count 4 -> 0 in all 19 button table entries (press sent on the first scan, not the fifth)
  scan      button scan every 1 ms tick: a routine in the free flash at 0x1d000 runs the button scan, then the stick
            routine, from the per-tick input path (the 5 ms scan stays as well). --keep-scan leaves this out
  average   stick and trigger moving average 16 -> N samples (default 1, i.e. no averaging; N = 1, 2, 4, 8 or 16)
  sticks    stick values are copied into the report every tick instead of only when their upper byte changes
  sqrt      the stick length square root halves and quarters with shifts instead of two signed divisions per
            step (its operands are never negative, so the result is identical)
Only bank A (0x2000-0x1dfff) changes, which is the region fwupd writes.
"""
import argparse, hashlib, struct, sys

V322_SHA256 = '384dd9654da1ebb5f816daba2c14aab2cfd122d787be2e4fe10d193da36ace12'
BANK_A_START, BANK_A_END, BANK_A_HEADER = 0x2002, 0x1dfff, 0x2000
BUTTON_TABLE, BUTTON_ENTRY_SIZE, BUTTON_COUNT, PRESS_COUNT_OFFSET = 0x1950c, 20, 19, 5
SCAN_ROUTINE = 0x1d000
BUTTON_SCAN, STICK_ROUTINE, STICK_CALL = 0x881e, 0x12a64, 0x7070


def jal(at, target):
    """NDS32 jal: 0x49 and a signed 24-bit halfword offset from the instruction."""
    return struct.pack('>I', 0x49000000 | (((target - at) >> 1) & 0xffffff))


def srli(word, shift):
    """Replace the 5-bit shift field (bits 14..10) of a 32-bit srli."""
    return struct.pack('>I', (word & ~(0x1f << 10)) | (shift << 10))


def replace(image, offset, old, new):
    if bytes(image[offset:offset + len(old)]) != old:
        sys.exit('unexpected bytes at 0x%x: %s, expected %s' % (offset, image[offset:offset + len(old)].hex(), old.hex()))
    image[offset:offset + len(new)] = new


def patch_buttons(image):
    for n in range(BUTTON_COUNT):
        replace(image, BUTTON_TABLE + n * BUTTON_ENTRY_SIZE + PRESS_COUNT_OFFSET, b'\x04', b'\x00')


def patch_average(image, samples):
    shift = samples.bit_length() - 1
    for loop, average, high in ((0x10360, 0x10368, 0x10370), (0x109b0, 0x109b8, 0x109c0)):  # sticks, triggers
        replace(image, loop + 2, b'\x10', bytes([samples]))                       # bnec ..., #16 loop count
        old = struct.unpack('>I', image[average:average + 4])[0]
        replace(image, average, struct.pack('>I', old), srli(old, shift))           # sum >> 4: mean of the samples
        replace(image, high, b'\x92\x6c', bytes([0x92, 0x60 | (8 + shift)]))      # sum >> 12: upper nibble of the mean
    replace(image, 0x12c22, b'\xe6\x10', bytes([0xe6, samples]))                  # ring index wraps at 16


def patch_stick_every_tick(image):
    for branch in (0x14850, 0x1488e):  # left, right: skip the copy unless the upper byte changed -> always copy
        replace(image, branch, b'\xd8\x06', b'\xd5\x06')


def patch_scan_every_tick(image):
    routine = b'\xfc\x00' + jal(SCAN_ROUTINE + 2, BUTTON_SCAN) + jal(SCAN_ROUTINE + 6, STICK_ROUTINE) + b'\xfc\x80'
    replace(image, SCAN_ROUTINE, b'\xff' * len(routine), routine)
    replace(image, STICK_CALL, jal(STICK_CALL, STICK_ROUTINE), jal(STICK_CALL, SCAN_ROUTINE))


def patch_sqrt_shifts(image):
    replace(image, 0x104ca, bytes.fromhex('40001016'), bytes.fromhex('4000040a'))  # divsr r0, r0, r4(=2) -> srai r0, r0, 1
    replace(image, 0x104ce, bytes.fromhex('40109436'), bytes.fromhex('4010880a'))  # divsr r1, r1, r5(=4) -> srai r1, r1, 2


def fix_checksum(image):
    checksum = (-sum(image[BANK_A_START:BANK_A_END + 1])) & 0xffff
    image[BANK_A_HEADER:BANK_A_HEADER + 2] = struct.pack('>H', checksum)


parser = argparse.ArgumentParser()
parser.add_argument('asus_image')
parser.add_argument('output')
parser.add_argument('--avg', type=int, default=1, choices=(1, 2, 4, 8, 16))
parser.add_argument('--keep-scan', action='store_true')
args = parser.parse_args()
image = bytearray(open(args.asus_image, 'rb').read())
if hashlib.sha256(image).hexdigest() != V322_SHA256:
    sys.exit('not the ASUS v322 RC74XA image')
original = bytes(image)
patch_buttons(image)
if args.avg != 16:
    patch_average(image, args.avg)
patch_stick_every_tick(image)
patch_sqrt_shifts(image)
if not args.keep_scan:
    patch_scan_every_tick(image)
fix_checksum(image)
changed = [i for i in range(len(image)) if image[i] != original[i]]
if any(not BANK_A_HEADER <= i <= BANK_A_END for i in changed):
    sys.exit('a change fell outside bank A')
open(args.output, 'wb').write(image)
print('%d bytes changed, bank A checksum 0x%04x, sha256 %s' % (len(changed), struct.unpack('>H', image[0x2000:0x2002])[0],
                                                              hashlib.sha256(image).hexdigest()))
