USB captures from tools/usb-rate.py (lines: endpoint, usbmon timestamp in microseconds modulo 4096 s, report data) and click test results from tools/click-delay.py. The microphone recordings themselves are not included.

- stock-stick-circles-usb.txt: firmware v322, left stick moved in circles for 15 s. 558 reports per second; every report differs from the previous one in an upper byte of an axis.
- stock-a-button-usb.txt: v322, A tapped for 15 s. Press and release times fall on a 5.03 ms grid.
- stock-back-button-usb.txt: v322, a back button mapped to A tapped for 20 s. A follows the back button press and release.
- stock-a-click-test-usb.txt and stock-a-click-test-result.txt: v322, A tapped for 20 s with the microphone recording. Press: 74 paired, median 22.17 ms. The release rows with 24 ms and more are release reports paired with the press click (the release click was too quiet); the clean releases are 0.2 to 2.9 ms.
- patched-rest-usb.txt: patched firmware at rest for 10 s. 594 reports per second, all axes exactly centred.
- patched-a-click-test-usb.txt and patched-a-click-test-result.txt: patched firmware, A tapped for 20 s. Press: 50 paired, median 1.65 ms.

Report rate tests with timing experiment builds of the patched firmware (rest, 5 s each; at rest every input pass sends one report):

- patched firmware: 594-596 per second
- without the 1 ms button scan: 641
- without the trigger passes: 601
- without the stick shaping (both sticks): 639
- without the triggers, the right stick and the 0x12e1e pass: 705
- without the six other per-tick routines (0xd052, 0x8086, 0x12e1e, 0x13da4, 0x14276, 0x13a9a): 627
- without the whole stick and trigger routine and the 1 ms scan: 973
- with 2000 extra iterations of a two-instruction loop per pass: 497 (0.33 ms for 4000 instructions, about 12 million simple instructions per second in a tight loop)
