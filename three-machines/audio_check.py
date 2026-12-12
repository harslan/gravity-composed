"""Check the delivered bitstream against PCM, without shifting the media."""
import csv
import subprocess
import numpy as np
from scipy import signal
from scipy.io import wavfile
from lock import E, T, load, save
from sound import HZ, N, PER, EDIT, db, stereo
from verify import csv_out


def read(path):
    rate, pcm = wavfile.read(path)
    assert rate == HZ and len(pcm) == N
    return pcm.astype(float) / 2**31


def decode(path):
    raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-xerror', '-i', str(path),
           '-map', '0:a:0', '-c:a', 'pcm_f32le', '-f', 'f32le', 'pipe:1'])
    return np.frombuffer(raw, dtype='<f4').reshape(-1, 2).astype(float)


def events():
    with (E/'audio-events.csv').open() as f:
        records = list(csv.DictReader(f))
    groups = {}
    for r in records:
        groups.setdefault((r['section'], int(r['bar'])), []).append(r)
    assert list(groups) == [('teaser', n) for n in (7, 8, 9)] + [('take', n) for n in range(1, 26)]
    for key, group in groups.items():
        assert [r['machine'] for r in group] == list('ABC')
        assert max(abs(float(r['quantization_us'])) for r in group) <= 1e6/HZ + 1e-6
        for r in group:
            offset = -EDIT['teaserInFrame'] if key[0] == 'teaser' else EDIT['releaseFrame']
            t = float(r['physics_time_s'])
            assert int(r['first_sample']) == int(np.ceil(t*HZ)) + PER*offset
    return groups


def correlate(decoded, target, start):
    """Find the best match of the entire transient, within +/-12 ms.

    A 28 ms high-passed window includes 3 ms before the first occupied
    sample and 25 ms afterwards. Quadrature or envelope alignment would
    lose information about phase. Use signed normalized correlation.
    """
    radius = int(HZ*.012)
    a, b = start - round(HZ*.003), start + round(HZ*.025)
    kernel = target[a:b]
    scan = decoded[a-radius:b+radius]
    num = signal.correlate(scan, kernel, 'valid', method='fft')
    squares = np.r_[0., np.cumsum(scan*scan)]
    power = squares[len(kernel):] - squares[:-len(kernel)]
    coeff = num / np.sqrt(np.maximum(1e-20, power * np.dot(kernel, kernel)))
    best = int(np.argmax(coeff))
    return best - radius, float(coeff[best])


def high(x):
    return signal.sosfilt(signal.butter(3, 1700, btype='highpass', fs=HZ, output='sos'), x, axis=0)


def inspect_audio(path, fmt, pilot=False):
    delivered = decode(path)
    if not pilot:
        # AAC decompression can expose a partial final packet of silence.
        assert N <= len(delivered) < N + 1024
    codec = delivered[:N]
    stems = np.column_stack([read(T/'stems'/(k+'.wav')) for k in 'ABC'])
    reference = read(T/'mix.wav')
    gains = np.array(load(E/'audio.json')['stereo_matrix'])
    reconstruction_error = float(np.abs(reference-stems@gains).max())
    assert reconstruction_error < 2**-22
    filtered = high(codec)
    original = high(reference)
    left = (filtered[:, 0], original[:, 0])
    right = (filtered[:, 1], original[:, 1])
    mono = (filtered.mean(axis=1), original.mean(axis=1))
    rows = []
    for (section, bar), group in events().items():
        if pilot and section != 'teaser':
            continue
        samples = [int(r['first_sample']) for r in group]
        first = min(samples)
        last = max(samples)
        assert last-first <= 1
        row = dict(section=section, bar=bar, earliest_sample=first, latest_sample=last,
                   first_video_frame=int(np.ceil(max(float(r['presentation_s']) for r in group)*EDIT['fps'])))
        for name, (c, r) in zip(('L', 'R', 'mono'), (left, right, mono)):
            lag, score = correlate(c, r, first)
            row[name+'_lag_samples'] = lag
            row[name+'_correlation'] = score
        rows.append(row)
    lags = [row[ch+'_lag_samples'] for row in rows for ch in ('L', 'R', 'mono')]
    scores = [row[ch+'_correlation'] for row in rows for ch in ('L', 'R', 'mono')]
    stats = stereo(codec)
    stats.update(decoded_samples=int(len(delivered)), analyzed_samples=int(len(codec)),
        reconstruction_error=reconstruction_error, events=len(rows),
        max_abs_lag_samples=max(abs(x) for x in lags), max_interstem_rounding_samples=max(
            row['latest_sample']-row['earliest_sample'] for row in rows),
        first_and_last_lag_mono_samples=[rows[0]['mono_lag_samples'], rows[-1]['mono_lag_samples']],
        lowest_correlation=min(scores), last_half_second_peak_dbfs=db(np.max(abs(codec[-HZ//2:]))),
        method='L, R and mono signed transient correlation of decoded AAC vs source PCM. '
               '1.7 kHz high pass, 3 ms before to 25 ms after onset. Search radius 12 ms. '
               'Measures codec lag relative to known attacks. AAC pre-echo is possible.')
    if not pilot:
        csv_out(E/'review'/(fmt+'-audio.csv'), rows)
        save(E/'review'/(fmt+'-audio.json'), stats)
        assert stats['last_half_second_peak_dbfs'] < -55
    assert stats['oversampled_4x_peak_dbfs'] < -1 and stats['mono_relative_power_db'] > -.3
    assert stats['correlation'] > .95 and stats['max_abs_lag_samples'] <= 1 and min(scores) > .90
    return stats


if __name__ == '__main__':
    import sys
    for orientation in sys.argv[1:] or ['wide', 'vertical']:
        print(orientation, inspect_audio(T/('Three-Machines-One-Song-'+orientation+'.mp4'), orientation))

