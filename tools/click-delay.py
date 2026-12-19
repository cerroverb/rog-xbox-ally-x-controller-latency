"""click-delay.py CLICKFILE USBDUMP: delay from the A button's click sound to its USB report, press and release apart.

CLICKFILE comes from mic-click (monotonic time per sample), USBDUMP from usb-rate.py SECONDS DUMPFILE (usbmon,
monotonic microseconds modulo 4096 s). The firmware sends a release on the first scan after the button lifts but holds
a press back for several scans, so press delay minus release delay shows that hold-off without knowing the
microphone's own delay. Percentile helper as in usb-rate.py.
"""
import statistics, struct, sys

RATE = 48000
A_BYTE, A_BIT = 13, 0x01        # byte and bit of A in the 0x0b gamepad report (seen in the button run)
WRAP_S = 4096
REFRACTORY_S = 0.015            # one click per 15 ms at most
PAIR_WINDOW_S = 0.060           # a report belongs to the latest click at most this long before it


def pct(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(len(v) * p))]


def load_audio(path):
    """Samples and a fitted monotonic start time (block times are fitted to a straight line to remove jitter)."""
    data, offset, samples, anchors = open(path, 'rb').read(), 0, [], []
    while offset < len(data):
        start, count = struct.unpack_from('<di', data, offset)
        offset += 12
        anchors.append((len(samples), start))
        samples.extend(struct.unpack_from('<%dh' % count, data, offset))
        offset += 2 * count
    t0 = statistics.fmean(start - index / RATE for index, start in anchors)
    return samples, t0


def click_times(samples, t0):
    """Onsets where the sample-to-sample change jumps far above the background."""
    change = [abs(b - a) for a, b in zip(samples, samples[1:])]
    threshold = 12 * statistics.median(change) + 200
    onsets, last = [], -1e9
    for i, c in enumerate(change):
        t = t0 + (i + 1) / RATE
        if c > threshold and t - last > REFRACTORY_S:
            onsets.append(t)
            last = t
    return onsets


def load_a_events(path):
    """(monotonic seconds modulo 4096, pressed) for every change of the A bit on endpoint 7."""
    events, previous = [], None
    for line in open(path):
        endpoint, stamp, *words = line.split()
        report = bytes.fromhex(''.join(words))
        if int(endpoint) != 7 or len(report) <= A_BYTE:
            continue
        pressed = bool(report[A_BYTE] & A_BIT)
        if previous is not None and pressed != previous:
            events.append((int(stamp) / 1e6, pressed))
        previous = pressed
    return events


samples, t0 = load_audio(sys.argv[1])
clicks = [t % WRAP_S for t in click_times(samples, t0)]
delays = {True: [], False: []}
for when, pressed in load_a_events(sys.argv[2]):
    before = [c for c in clicks if 0 <= when - c <= PAIR_WINDOW_S]
    if before:
        delays[pressed].append((when - max(before)) * 1000)
print('clicks %d, audio peak %d' % (len(clicks), max(abs(s) for s in samples)))
for pressed, name in ((True, 'press'), (False, 'release')):
    d = delays[pressed]
    if len(d) < 3:
        print('%s: only %d paired' % (name, len(d)))
        continue
    print('%s: %d paired, delay ms median %.2f p10 %.2f p90 %.2f min %.2f max %.2f'
          % (name, len(d), statistics.median(d), pct(d, .1), pct(d, .9), min(d), max(d)))
if len(delays[True]) >= 3 and len(delays[False]) >= 3:
    print('press minus release (median): %.2f ms' % (statistics.median(delays[True]) - statistics.median(delays[False])))
