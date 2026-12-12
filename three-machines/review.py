"""Audit both deliverables by decoding actual pictures and sound at file timestamps."""
import argparse
import json
import math
import subprocess
from fractions import Fraction
import numpy as np
from PIL import Image, ImageDraw
from lock import E, L, HERE, T, load, save, digest
from verify import csv_out
from diagrams import basis, font, FG, GOLD, INK, MUTED
from audio_check import events, inspect_audio
from sound import EDIT, HZ

FPS = EDIT['fps']
FRAMES = EDIT['frames']
RELEASE = EDIT['releaseFrame']
CUT = EDIT['cutFrame']
OUT = E/'review'
FINAL = OUT/'after'
STILLS = (0, 14, 19, 43, 77, 180, 317, 362, 787, 971, 1153, 1154, 1162, 1178, 1349)
SHEET = [0, 14, 39, 53, 77, 130, 180, 242, 290, 318, 338, 360,
         399, 452, 472, 515, 538, 554, 612, 636, 682, 723, 738, 757,
         786, 810, 838, 868, 900, 929, 962, 971, 990, 1004, 1038, 1071,
         1104, 1121, 1143, 1153, 1154, 1162, 1178, 1203, 1251, 1349]


def probe(path, wide):
    def ffprobe(*extra):
        return json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-of', 'json', *extra, str(path)]))
    streams = ffprobe('-show_entries', 'stream=codec_name,width,height,color_space,color_range,color_transfer,'
                      'pix_fmt,r_frame_rate,avg_frame_rate,start_time,duration,nb_frames,channels,sample_rate,time_base')
    v, a = streams['streams']
    assert v['codec_name'] == 'h264' and a['codec_name'] == 'aac'
    assert (v['width'], v['height']) == ((1920, 1080) if wide else (1080, 1920))
    assert v['pix_fmt'] == 'yuv420p' and v['color_space'] == 'bt709'
    assert Fraction(v['avg_frame_rate']) == FPS and int(v['nb_frames']) == FRAMES
    assert int(a['sample_rate']) == HZ and int(a['channels']) == 2
    for stream in (v, a):
        assert float(stream['start_time']) == 0 and abs(float(stream['duration']) - FRAMES/FPS) < 1/HZ
    # Check every presentation timestamp, independent of decode/reorder order.
    packets = ffprobe('-select_streams', 'v:0', '-show_entries', 'packet=pts,duration')['packets']
    pts = sorted(int(pkt['pts']) for pkt in packets)
    unit = Fraction(1, FPS)/Fraction(v['time_base'])
    assert len(pts) == FRAMES
    assert all(start == k*unit for k, start in enumerate(pts))
    assert all(int(pkt['duration']) == unit for pkt in packets)
    return dict(sha256=digest(path), video=v, audio=a, verified_video_timestamps=len(pts))


def rgb_frames(path, w, h):
    cmd = ['ffmpeg', '-v', 'error', '-xerror', '-i', str(path), '-an',
           '-vf', f'scale={w}:{h}:in_color_matrix=bt709:flags=lanczos+accurate_rnd',
           '-fps_mode', 'passthrough', '-pix_fmt', 'rgb24', '-f', 'rawvideo', 'pipe:1']
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as stream:
        while True:
            raw = stream.stdout.read(w*h*3)
            if not raw:
                break
            assert len(raw) == w*h*3
            yield np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3)
        assert stream.wait() == 0


def local_stats(rgb, x, y, diameter):
    # The peak of min(R,G,B) flags a bright silver reflection near the disk.
    # Report local contrast too. These are diagnostics, not a proof of perception.
    radius = diameter*.5
    edge = radius*2+1
    x0, y0 = max(0, int(x-edge)), max(0, int(y-edge))
    part = rgb[y0:int(y+edge+1), x0:int(x+edge+1)].astype(float)
    dy, dx = np.ogrid[:part.shape[0], :part.shape[1]]
    d2 = ((dx+x0+.5-x)**2 + (dy+y0+.5-y)**2)/radius**2
    luma = part @ np.array([.2126, .7152, .0722])
    disk = d2 <= 1.
    weight = part.min(2)[disk]
    contrast = float(luma[disk].max() - luma[disk].min())
    return int(weight.max()), contrast


def contact_center(plan, idx, point, wide, w, h):
    right, up, _ = basis(plan['az'], plan['tilt'])
    offset = np.array(point) - np.array(plan['focus'][idx])
    center_x = (idx+.5)*w/3 if wide else w*.5
    center_y = h*.5 if wide else (idx+.5)*h/3
    pixels_per_metre = (h if wide else h/3)/plan['span']
    return (center_x + np.dot(right, offset)*pixels_per_metre,
            center_y - np.dot(up, offset)*pixels_per_metre, pixels_per_metre)


def contact_test(image, plan, idx, event, wide):
    h, w = image.shape[:2]
    x, y, ppm = contact_center(plan, idx, event['contact_point'], wide, w, h)
    side = math.ceil(.091*ppm)
    crop = image[round(y)-side:round(y)+side, round(x)-side:round(x)+side]
    assert crop.shape[:2] == (2*side, 2*side)
    # Average an annulus at the same world contact before and after.
    # The warm bloom raises the brightness beyond the ball silhouette.
    dy, dx = np.ogrid[:2*side, :2*side]
    d2 = ((dx+.5-side)**2+(dy+.5-side)**2) / ppm**2
    mask = (d2 > .022**2) & (d2 < .087**2)
    return float(crop[:, :, 0][mask].mean()), Image.fromarray(crop)


def check_video(path, fmt, pilot=False):
    wide = fmt == 'wide'
    w, h = (1280, 720) if wide else (375, 667)
    if pilot:
        rendered = load(OUT/'draft'/(fmt+'-exposures.json'))
    else:
        rendered = load(E/(fmt+'-exposures.json'))
    assert not rendered['errors']
    assert len(rendered['positions']) == (85 if pilot else FRAMES)
    exported = [load(L/(key+'.json')) for key in 'ABC']
    for data, shot in zip(exported, rendered['measurements'], strict=True):
        assert len(shot['hits']) == 25
        for i, (num, time) in enumerate(shot['hits']):
            assert num == i+1 and abs(time-data['events'][i]['time_s']) < 2e-8
        assert abs(data['catch']['rest_state']['time_s'] - shot['rest']) < 2e-7
    camera = load(HERE/'film/cameras.json')[fmt]
    tests = {}
    for (section, bar), group in events().items():
        if pilot and section == 'take':
            continue
        first = {math.ceil(float(row['presentation_s'])*FPS) for row in group}
        assert len(first) == 1
        at = first.pop()
        for n in (at-1, at):
            tests[n] = (section, bar, group, at)
    widths = (w/1920, h/1080) if wide else (w/1080, h/1920)
    actual = []
    glints = []
    sheet = {}
    crops = {}
    first_values = {}
    count = 0
    for n, image in enumerate(rgb_frames(path, w, h)):
        count += 1
        frame, *centers = rendered['positions'][n]
        assert frame == n and len(centers) == 3
        if n < CUT or n >= RELEASE:
            for j, (x, y, d) in enumerate(centers):
                x, y, size = x*widths[0], y*widths[1], d*widths[0]
                mx = min(x-(w/3*j if wide else 0), ((j+1)*w/3 if wide else w)-x)
                my = min(y-(0 if wide else h/3*j), (h if wide else (j+1)*h/3)-y)
                margin = min(mx, my)-size/2
                assert margin > 0
                silver, contrast = local_stats(image, x, y, size)
                actual.append((n, j, size, margin, silver, contrast))
        if n in tests:
            section, bar, group, at = tests[n]
            plan = camera[section][n if section=='teaser' else n-RELEASE]
            for j, row in enumerate(group):
                event = exported[j]['events'][bar-1]
                assert event['bar_id'] == bar
                assert abs(float(row['physics_time_s'])-event['time_s']) < 2e-8
                value, crop = contact_test(image, plan, j, event, wide)
                if n < at:
                    first_values[j] = value
                else:
                    if section == 'take':
                        crops[bar, j] = crop
                    time = float(row['presentation_s'])
                    lag = 1000*(at/FPS-time)
                    assert 0 <= lag < 1000/FPS
                    glints.append(dict(section=section, bar=bar, machine='ABC'[j], contact_s=time,
                        visible_frame=at, frame_delay_ms=lag, red_before=first_values[j],
                        red_at=value, red_increase=value-first_values[j]))
        if not pilot:
            if n in STILLS:
                Image.fromarray(image).save(FINAL/(fmt+'-'+str(n)+'.png'))
            if n in SHEET:
                sheet[n] = Image.fromarray(image)
    assert count == (85 if pilot else FRAMES)
    assert len(glints) == (9 if pilot else 84)
    record = np.array(actual)
    weak = min(actual, key=lambda a:a[4])
    result = dict(decoded_frames=count, inspected_size=[w, h], teaser_and_take_disk_probes=len(actual),
                  min_sphere_diameter_px=float(record[:, 2].min()),
                  min_lane_edge_gap_px=float(record[:, 3].min()),
                  weakest_disk=dict(frame=weak[0], machine='ABC'[weak[1]], peak_neutral=weak[4]),
                  min_disk_luma_range=float(record[:, 5].min()),
                  glints_checked=len(glints), smallest_red_increase=min(r['red_increase'] for r in glints),
                  max_glint_latency_ms=max(r['frame_delay_ms'] for r in glints),
                  method='Measured RGB at projected sphere disks, plus the change in mean red in a '
                         '22–87 mm annulus around each projected strike between the adjacent '
                         'frames bracketing contact. Pixel checks complement visual review.')
    if not pilot:
        csv_out(OUT/(fmt+'-glints.csv'), glints)
        save(OUT/(fmt+'-video.json'), result)
        exposure_sheets(fmt, sheet, crops, exported)
    assert min(row['red_increase'] for row in glints) > 0
    return result


def exposure_sheets(fmt, sheet, crops, layouts):
    wide = fmt == 'wide'
    cw, ch = (384, 216) if wide else (174, 310)
    cols = 4 if wide else 8
    def canvas(height):
        return Image.new('RGB', (cols*(cw+4)+20, height), INK)
    for part, frames in enumerate((SHEET[:24], SHEET[24:])):
        out = canvas(72+math.ceil(len(frames)/cols)*(ch+23))
        d = ImageDraw.Draw(out)
        d.text((10, 10), f'Playback study   /   {fmt}    ·    {part+1} of 2', fill=FG, font=font(26, 'roman'))
        d.text((10, 43), 'Decoded MP4 frames     /     film clock     /     60 fps', fill=MUTED, font=font(14, 'mono'))
        for i, frame in enumerate(frames):
            left = 10+(i%cols)*(cw+4)
            top = 68+(i//cols)*(ch+23)
            out.paste(sheet[frame].resize((cw, ch), Image.Resampling.LANCZOS), (left, top))
            d.text((left+3, top+ch+3), f'{frame/FPS:06.3f} s   #{frame}', fill=MUTED, font=font(12, 'mono'))
        out.save(OUT/(fmt+f'-playback-{part+1}.jpg'), quality=94, subsampling=0)
    # 25 simultaneously captured triplets, no temporal interpolations.
    montage = Image.new('RGB', (1480, 831), INK)
    d = ImageDraw.Draw(montage)
    d.text((32, 19), 'The first exposure after each attack', fill=FG, font=font(36, 'roman'))
    d.text((33, 69), f'{fmt.upper()}   /   DECODED VIDEO   /   A, B, C FROM LEFT TO RIGHT   /   TIME FROM RELEASE', fill=MUTED, font=font(15, 'mono'))
    for i, ev in enumerate(layouts[0]['events'][:25]):
        x, y = 32+(i%5)*286, 110+(i//5)*141
        t = ev['time_s']
        number = math.ceil(t*FPS)+RELEASE
        d.text((x, y), f"{i+1:02d}   {ev['note']}   {t:06.3f} s   #{number}", fill=GOLD, font=font(15, 'mono'))
        for j in range(3):
            montage.paste(crops[i+1,j].resize((86, 86), Image.Resampling.LANCZOS), (x+j*88, y+26))
    montage.save(OUT/(fmt+'-attacks.png'))


def review(fmt):
    FINAL.mkdir(exist_ok=True, parents=True)
    path = T/('Three-Machines-One-Song-'+fmt+'.mp4')
    meta = probe(path, fmt=='wide')
    print(fmt, 'Checked PTS and format', meta, flush=True)
    audio = inspect_audio(path, fmt)
    print(fmt, 'Audio', audio, flush=True)
    visual = check_video(path, fmt)
    print(fmt, 'Video', visual, flush=True)
    save(OUT/(fmt+'-delivery.json'), dict(**meta, sound=audio, image=visual))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('orientations', nargs='*', default=['wide', 'vertical'])
    for fmt in parser.parse_args().orientations:
        assert fmt in ('wide', 'vertical')
        review(fmt)

