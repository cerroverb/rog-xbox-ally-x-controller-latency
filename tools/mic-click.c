/* mic-click SECONDS OUTFILE: record the built-in microphone (hw:1,4) with a CLOCK_MONOTONIC time for every sample.
 *
 * Read-only. Output: blocks of (double monotonic time of the block's first sample, int32 frame count, int16 mono
 * samples). Used with usb-rate.py to time button clicks against USB reports.
 * Timestamp handling (sw params tstamp mode/type, snd_pcm_status htstamp and delay) follows alsa-lib test/audio_time.c.
 * Build: gcc -O2 -o mic-click mic-click.c -lasound
 */
#include <alsa/asoundlib.h>
#include <stdio.h>
#include <stdlib.h>

#define DEVICE "plughw:1,4"
#define RATE 48000
#define BLOCK_FRAMES 48
/* The amd-soundwire capture fails to start (EIO) with smaller periods; these are the values arecord settles on. */
#define PERIOD_FRAMES 2048
#define BUFFER_FRAMES 16384

static int set_hw_params(snd_pcm_t *pcm)
{
	snd_pcm_hw_params_t *hw;
	snd_pcm_uframes_t period = PERIOD_FRAMES, buffer = BUFFER_FRAMES;
	unsigned int rate = RATE;
	int err;

	snd_pcm_hw_params_alloca(&hw);
	if ((err = snd_pcm_hw_params_any(pcm, hw)) < 0 ||
	    (err = snd_pcm_hw_params_set_access(pcm, hw, SND_PCM_ACCESS_RW_INTERLEAVED)) < 0 ||
	    (err = snd_pcm_hw_params_set_format(pcm, hw, SND_PCM_FORMAT_S16_LE)) < 0 ||
	    (err = snd_pcm_hw_params_set_channels(pcm, hw, 2)) < 0 ||
	    (err = snd_pcm_hw_params_set_rate_near(pcm, hw, &rate, NULL)) < 0 ||
	    (err = snd_pcm_hw_params_set_period_size_near(pcm, hw, &period, NULL)) < 0 ||
	    (err = snd_pcm_hw_params_set_buffer_size_near(pcm, hw, &buffer)) < 0)
		return err;
	return snd_pcm_hw_params(pcm, hw);
}

int main(int argc, char **argv)
{
	snd_pcm_t *pcm;
	snd_pcm_sw_params_t *sw;
	snd_pcm_status_t *status;
	snd_htimestamp_t stamp;
	int16_t frames[BLOCK_FRAMES * 2], mono[BLOCK_FRAMES];
	long blocks;
	FILE *out;
	int err;

	if (argc != 3) {
		fprintf(stderr, "usage: %s SECONDS OUTFILE\n", argv[0]);
		return 2;
	}
	blocks = atol(argv[1]) * RATE / BLOCK_FRAMES;
	out = fopen(argv[2], "wb");
	if (!out) {
		perror(argv[2]);
		return 1;
	}
	if ((err = snd_pcm_open(&pcm, DEVICE, SND_PCM_STREAM_CAPTURE, 0)) < 0 || (err = set_hw_params(pcm)) < 0) {
		fprintf(stderr, "open %s: %s\n", DEVICE, snd_strerror(err));
		return 1;
	}
	snd_pcm_sw_params_alloca(&sw);
	snd_pcm_sw_params_current(pcm, sw);
	snd_pcm_sw_params_set_tstamp_mode(pcm, sw, SND_PCM_TSTAMP_ENABLE);
	snd_pcm_sw_params_set_tstamp_type(pcm, sw, SND_PCM_TSTAMP_TYPE_MONOTONIC);
	if ((err = snd_pcm_sw_params(pcm, sw)) < 0) {
		fprintf(stderr, "sw params: %s\n", snd_strerror(err));
		return 1;
	}
	snd_pcm_status_alloca(&status);
	for (long b = 0; b < blocks; b++) {
		snd_pcm_sframes_t got = snd_pcm_readi(pcm, frames, BLOCK_FRAMES);
		if (got < 0) {
			fprintf(stderr, "read: %s\n", snd_strerror(got));
			return 1;
		}
		/* At the status time the newest captured frame is 'delay' frames after the last one just read. */
		snd_pcm_status(pcm, status);
		snd_pcm_status_get_htstamp(status, &stamp);
		double last = stamp.tv_sec + stamp.tv_nsec / 1e9 - (double)snd_pcm_status_get_delay(status) / RATE;
		double first = last - (double)(got - 1) / RATE;
		int32_t count = got;
		for (int i = 0; i < got; i++)
			mono[i] = frames[2 * i];
		fwrite(&first, sizeof first, 1, out);
		fwrite(&count, sizeof count, 1, out);
		fwrite(mono, sizeof mono[0], got, out);
	}
	fclose(out);
	snd_pcm_close(pcm);
	return 0;
}
