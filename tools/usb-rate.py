"""usb-rate.py SECONDS [DUMPFILE]: report rate of the ROG Xbox Ally X built-in controller (0b05:1b4c) per interrupt IN endpoint, from usbmon.

Read-only. Run as root. Kernel timestamps of each completed interrupt transfer, so userspace read delays do not
enter the intervals. "new" counts transfers whose data differs from the previous one on the same endpoint, which is
the rate the controller chip makes fresh input. Percentile helper ported from sc26re-1khz
tools/hwcheck.py. Line layout from the kernel's Documentation/usb/usbmon.rst and
drivers/usb/mon/mon_text.c (timestamp in us, wraps after 4096 s).
"""
import glob, os, subprocess, sys

VENDOR, PRODUCT = '0b05', '1b4c'
TIMESTAMP_WRAP_US = 4096 * 1000000


def pct(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(len(v) * p))]


def find_controller():
    for d in glob.glob('/sys/bus/usb/devices/*/idVendor'):
        d = os.path.dirname(d)
        if open(d + '/idVendor').read().strip() == VENDOR and open(d + '/idProduct').read().strip() == PRODUCT:
            return int(open(d + '/busnum').read()), int(open(d + '/devnum').read())
    sys.exit('controller %s:%s not found' % (VENDOR, PRODUCT))


def capture(bus, seconds):
    """usbmon text of the controller's bus. timeout ends the read, since the usbmon file blocks while the bus is idle."""
    subprocess.run(['modprobe', 'usbmon'], check=True)
    run = subprocess.run(['timeout', str(seconds), 'cat', '/sys/kernel/debug/usb/usbmon/%du' % bus],
                         capture_output=True, text=True)
    if run.returncode != 124:
        sys.exit('usbmon read failed: %s' % run.stderr.strip())
    return run.stdout


def interrupt_in_transfers(text, bus, dev):
    """(endpoint, timestamp us, data) of every completed interrupt IN transfer of the controller."""
    prefix = 'Ii:%d:%03d:' % (bus, dev)
    for line in text.splitlines():
        fields = line.split()
        if len(fields) > 4 and fields[2] == 'C' and fields[3].startswith(prefix) and fields[4].startswith('0:'):
            data = line.split('=', 1)[1].strip() if '=' in line else ''
            yield int(fields[3].rsplit(':', 1)[1]), int(fields[1]), data


def report(endpoint, rows):
    times = [rows[0][0]]
    for timestamp, _ in rows[1:]:
        times.append(times[-1] + (timestamp - times[-1]) % TIMESTAMP_WRAP_US)
    span = (times[-1] - times[0]) / 1e6
    gaps = [(b - a) / 1000 for a, b in zip(times, times[1:])]
    new = [t for t, (a, b) in zip(times[1:], zip(rows, rows[1:])) if a[1] != b[1]]
    new_gaps = [(b - a) / 1000 for a, b in zip(new, new[1:])] or [0]
    print('ep %d: %d transfers in %.2f s = %.0f /s, new data %.0f /s, gap ms p10 %.2f p50 %.2f p90 %.2f p99 %.2f max %.1f, '
          'new-data gap ms p50 %.2f p90 %.2f'
          % (endpoint, len(rows), span, (len(rows) - 1) / span, len(new) / span, pct(gaps, .1), pct(gaps, .5),
             pct(gaps, .9), pct(gaps, .99), max(gaps), pct(new_gaps, .5), pct(new_gaps, .9)))


seconds = float(sys.argv[1])
bus, dev = find_controller()
by_endpoint = {}
transfers = list(interrupt_in_transfers(capture(bus, seconds), bus, dev))
for endpoint, timestamp, data in transfers:
    by_endpoint.setdefault(endpoint, []).append((timestamp, data))
if len(sys.argv) > 2:
    with open(sys.argv[2], 'w') as dump:
        dump.writelines('%d %d %s\n' % transfer for transfer in transfers)
print('controller bus %d device %d, %.0f s' % (bus, dev, seconds))
for endpoint, rows in sorted(by_endpoint.items()):
    if len(rows) < 3:
        print('ep %d: only %d transfers' % (endpoint, len(rows)))
    else:
        report(endpoint, rows)
if not by_endpoint:
    print('no transfers, the controller sends nothing while nothing changes')
