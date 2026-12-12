# GRAVITY, COMPOSED. — single-machine finale

This optional, local edit requires the original capture `gravity-composed-demo.mp4` at the repository root. It writes `gravity-composed-demo-polished.mp4` beside it. Both recordings are excluded from source control.

The export is 734 frames at 30 fps, 1280 × 720, H.264 with 48 kHz stereo AAC. The app, original recording, and 25-bar solution stay unchanged.

- Through frame 629 the picture comes directly from the original MP4. The pickup starts at 21.000 s near the top of the final arc. The renderer uses the app's LiveDrop from rest, CameraRig, Gallery and production CSS. It checks all 26 contacts against solution.json after simulation.
- The counter stays at full opacity for 250 ms after the final strike and fades over 300 ms. In the decoded film the text is gone by frame 640. The rim first crosses that strip at frame 643.
- The contact at 21.613711 s excites one short, synthesized metal sound. The code uses the recording's Web Audio clock and the simulated pad time and normal speed. It adds no new strike. The 1,012 original AAC packets preserve all attacks. The last part of the decaying note is mixed with the clink and re-encoded. Decoded stereo is sample-identical to the original through 21.568 s.
- The roll ends at 21.99961 s. Frames 660–689 show the settled marble for one second before the original 440 ms title transition begins. Video and audio share a 24.466667 s timeline.

## Local rebuild

Use the project's installed Node packages and a local Playwright Chromium, Python with NumPy, FFmpeg with libx264, and ffprobe. Set `CHROMIUM_PATH` to a local executable if needed. Run from the project root.

```sh
npm run build
npm test
work=$(mktemp -d)
(cd demo && node check-ui.mjs "$work")
python3 -B demo/finish.py "$work"
```

The temporary directory holds the new frames, contact measurements and intermediate streams. The finisher compares H.264 configuration, timestamps, decoded picture hashes, decoded samples, clink onset and the counter area before writing the versioned MP4. It expects the unmodified original recording.

## Review of this export

The independent Python replay passed 25/25 and confirmed the catch and roll. The nine Node test groups passed. The finisher checked all 734 presentation timestamps and matched the original packets through the picture and sound joins. The first decoded clink sample above a 0.002 difference from the original was at 21.613750 s.

Local headless Chromium played all 734 frames at 1× with sound enabled and again muted, with zero reported drops. WebKit reached the last frame on both passes. Its playback quality counter reported one dropped frame with sound enabled and two muted, all during the original opening. These are player measurements. The H.264 stream has regular 1/30 s presentation intervals throughout.
