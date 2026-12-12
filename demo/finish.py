"""Finish the single-machine film with the original video and AAC up to the pickup."""
from pathlib import Path
import hashlib
import json
import math
import subprocess as sp
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'gravity-composed-demo.mp4'
MASTER = ROOT / 'gravity-composed-demo-polished.mp4'
RATE = 48000
CUT = 630  # Exactly 21 s. No B-frames to its left depend on a later picture.
FPS = 30
END = 734


def ff(*args):
    return sp.check_output(['ffmpeg', '-nostdin', '-v', 'error', '-y', *map(str, args)])


def probe(path, *args):
    return json.loads(sp.check_output(['ffprobe', '-v', 'error', *args, '-of', 'json', path]))


def streams(path):
    return probe(path, '-show_streams', '-show_data_hash', 'sha256')['streams']


def picture(work):
    # Match the original color conversion, square pixels and center-sited chroma.
    # Correct the one-code shadow lift of PNG capture vs the original JPEG capture.
    head, tail = work / 'head.mp4', work / 'pickup.mp4'
    ff('-i', SOURCE, '-map', '0:v', '-c:v', 'copy', '-frames:v', CUT, head)
    ff('-framerate', FPS, '-start_number', CUT, '-i', work / 'tail/%d.png',
       '-frames:v', END - CUT, '-vf',
       r'scale=in_range=full:out_range=limited:out_color_matrix=bt709:out_h_chr_pos=128:out_v_chr_pos=128,'
       r'format=yuv420p,setsar=1,lutyuv=y=max(16\,val-1)',
       '-c:v', 'libx264', '-threads', 2, '-crf', 14, '-level', '4.1',
       '-colorspace', 'bt709', '-color_range', 'tv', '-x264-params', 'chromaloc=1',
       '-video_track_timescale', 15360, tail)
    a, b = streams(head)[0], streams(tail)[0]
    assert a['extradata_hash'] == b['extradata_hash'], 'Mismatched H.264 headers'
    assert float(a['duration']) == CUT/FPS and int(b['nb_frames']) == END - CUT
    (work / 'parts.txt').write_text("file head.mp4\nduration 21\nfile pickup.mp4\n")


def contact_sound(pad):
    """One short, damped metallic response to the cup pad, with no second bounce."""
    assert pad['feature'] == 'pad' and pad['bar'] == 0
    speed = -np.dot(pad['vin'], pad['n'])
    assert speed > 0
    t = np.arange(round(.76 * RATE)) / RATE
    modes = [(312, .29, .012), (777, .37, .027), (1392, .62, .070), (1422, .34, .055),
             (2230, .54, .052), (2960, .28, .037), (3912, .4, .023), (5960, .12, .013)]
    ring = sum(a * np.sin(2 * np.pi * hz * t) * np.exp(-t / decay)
               for hz, a, decay in modes)
    noise = np.random.default_rng(27).standard_normal(t.size)
    tap = .43 * np.convolve(noise, [.24, .52, .24], mode='same') * np.exp(-t / .0035)
    clink = (ring + tap) * (1 - np.exp(-t / .00032))
    clink *= .066 * math.sqrt(speed / 5.75) / np.max(np.abs(clink))
    return clink[:, None] * [1, .97]


def packets(raw):
    """Read AAC access units without changing the codec payload or encoder delay."""
    i = 0
    while i < len(raw):
        assert raw[i] == 0xff and raw[i + 1] & 0xf0 == 0xf0
        n = ((raw[i+3] & 3) << 11) | (raw[i+4] << 3) | (raw[i+5] >> 5)
        assert n >= 7 and i + n <= len(raw)
        yield raw[i:i+n]
        i += n


def read_audio(path):
    return np.frombuffer(ff('-i', path, '-map', '0:a', '-f', 'f32le', '-'), '<f4').reshape(-1, 2)


def sound(work, shot):
    pad = shot['hits'][-1]
    sample = math.ceil((shot['release'] + pad['t']) * RATE)
    clink = contact_sound(pad)
    src = read_audio(SOURCE)
    mix = np.zeros((END * RATE // FPS, 2), dtype='<f4')
    mix[:len(src)] = src
    mix[sample:sample + len(clink)] += clink
    assert np.max(np.abs(mix)) < 1
    mix.tofile(work / 'mix.raw')
    original = list(packets(ff('-i', SOURCE, '-map', '0:a', '-c:a', 'copy', '-f', 'adts', '-')))
    pickup = list(packets(ff('-f', 'f32le', '-ar', RATE, '-ac', 2, '-i', work / 'mix.raw',
                             '-c:a', 'aac', '-b:a', '192k', '-f', 'adts', '-')))
    # Keep all 25 attacks and their tails up to the final AAC window before
    # contact. The two lead packets allow for AAC overlap and short windows.
    keep = 1 + sample // 1024 - 2
    (work / 'sound.aac').write_bytes(b''.join(original[:keep] + pickup[keep:]))
    return sample, keep


def mux(work):
    out = work / 'polished.mp4'
    # Preserve AAC priming. Trim the last partial packet to the picture length.
    samples = END * RATE // FPS
    # Both clips have identical AVC configuration. Keep each original MP4
    # packet intact without repeating Annex B parameter sets at keyframes.
    ff('-f', 'concat', '-auto_convert', 0, '-i', work / 'parts.txt',
       '-i', work / 'sound.aac', '-map', '0:v', '-map', '1:a', '-c', 'copy',
       '-bsf:a', f'aac_adtstoasc,setts=ts=(N-1)*1024:duration=min(1024\\,{samples}-(N-1)*1024):time_base=1/48000',
       '-movie_timescale', RATE, '-movflags', '+faststart', out)
    return out


def stream_packets(path, kind):
    return probe(path, '-select_streams', kind, '-show_entries',
                 'packet=pts,dts,duration,flags,data_hash', '-show_data_hash', 'sha256')['packets']


def review(out, sample, keep):
    video, audio = streams(out)
    assert video['codec_name'] == 'h264' and audio['codec_name'] == 'aac'
    assert video['width'] == 1280 and video['height'] == 720
    assert video['r_frame_rate'] == '30/1' and int(audio['sample_rate']) == RATE
    assert float(video['start_time']) == float(audio['start_time']) == 0
    assert int(audio['duration_ts']) == END * RATE // FPS
    pts = stream_packets(out, 'v')
    assert pts[:CUT] == stream_packets(SOURCE, 'v')[:CUT]
    assert stream_packets(out, 'a')[:keep] == stream_packets(SOURCE, 'a')[:keep]
    assert sorted(p['pts'] for p in pts) == list(range(0, END * 512, 512))
    assert all(p['duration'] == 512 for p in pts)

    # Check delivered samples, including decoder priming and end edits.
    original = read_audio(SOURCE)
    audio = read_audio(out)
    delta = np.max(np.abs(audio[:len(original)] - original), axis=1)
    unchanged = (keep - 1) * 1024
    assert not delta[:unchanged].any()
    first = int(np.flatnonzero(delta > .002)[0])
    assert abs(first - sample) < .001 * RATE and .045 < delta.max() < .09
    assert np.max(np.abs(audio)) < 1
    print(f'Audio identical through {unchanged/RATE:.3f} s. Clink onset {first/RATE:.6f} s.')

    def digest(path):
        return ff('-xerror', '-i', path, '-an', '-frames:v', CUT, '-f', 'hash', '-hash', 'sha256', '-')
    assert digest(SOURCE) == digest(out)
    # Read the actual pixels. Both wings of the old label must be dark
    # before the bright rim traverses the middle of the same strip.
    crop = ff('-xerror', '-ss', CUT/FPS, '-i', out, '-an', '-vf',
              'crop=320:120:480:600,format=gray', '-f', 'rawvideo', '-')
    strip = np.frombuffer(crop, dtype=np.uint8).reshape(END - CUT, 120, 320)[:, 47:74]
    level = strip[:, :, 47:94].max(axis=(1, 2))
    assert level[0] > 140 and np.all(np.diff(level[:11].astype(int)) <= 1)
    assert strip[10:13].max() < 25 and strip[13:16, :, 94:241].max() > 120
    assert max(strip[10:, :, 47:94].max(), strip[10:, :, 241:274].max()) < 25
    print(f'{CUT} original pictures, {END - CUT} new pictures. Counter clear before rim.')


if __name__ == '__main__':
    work = Path(sys.argv[1] if len(sys.argv) > 1 else 'work').resolve()
    assert hashlib.sha256(SOURCE.read_bytes()).hexdigest() == \
        '4829691cae17389e57afe488b045f00c10774f67b4a78f8376e31683cc0bae90'
    shot = json.loads((work / 'shot.json').read_text())
    assert shot['fps'] == FPS and shot['frames'][-1]['n'] == END - 1
    picture(work)
    sample, keep = sound(work, shot)
    out = mux(work)
    print('Landing at sample', sample, 'with', keep, 'original AAC packets.')
    review(out, sample, keep)
    MASTER.write_bytes(out.read_bytes())
    print(MASTER)
