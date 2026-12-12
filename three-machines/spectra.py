"""Read back each pitch from the waves, including both decoded films.

Use the same 120 ms Hann window starting 6 ms after the group onset.
Even the shortest separation is 138.889 ms. The peak search has no
pitch prior apart from a 50 Hz lower bound.
"""
from math import log2
import numpy as np
from lock import check, T, E, save, digest
from verify import csv_out
from audio_check import events, read, decode, HZ

REVIEW = E/'review'


def peak(wave):
    nfft=65536
    a=np.abs(np.fft.rfft(wave*np.hanning(len(wave)), nfft))
    lo=int(np.ceil(nfft*50/HZ))
    j=lo+np.argmax(a[lo:-1])
    # Three-bin interpolation of the log magnitude.
    b,c,d=np.log(a[j-1:j+2])
    return float((j+.5*(b-d)/(b-2*c+d))*HZ/nfft)


def audit():
    score=check()['score']['notes']
    audio={k:read(T/'stems'/(k+'.wav')) for k in 'ABC'}
    hashes={}
    for fmt in ('wide','vertical'):
        file=T/('Three-Machines-One-Song-'+fmt+'.mp4')
        audio[fmt]=decode(file).mean(axis=1)
        hashes[fmt]=digest(file)
    rows=[]
    for (section,bar),group in events().items():
        a=min(int(r['first_sample']) for r in group)+round(.006*HZ)
        b=a+round(.120*HZ)
        found={key:peak(x[a:b]) for key,x in audio.items()}
        detected={key:round(69+12*log2(hz/440)) for key,hz in found.items()}
        target=score[bar-1]
        assert all(n==target['midi'] for n in detected.values())
        row=dict(section=section,bar=bar,note=target['note'],midi=target['midi'],
                 expected_hz=target['frequency_hz'],start_sample=a)
        for k,f in found.items():
            row[k+'_hz']=f
            row[k+'_cents']=1200*log2(f/target['frequency_hz'])
        rows.append(row)
    assert len(rows)==28
    worst={k:max(abs(r[k+'_cents']) for r in rows) for k in audio}
    csv_out(REVIEW/'spectra.csv', rows)
    summary=dict(method='Highest peak above 50 Hz in a 120 ms Hann window starting 6 ms after '
                        'the earliest sample in each trio. Quadratic interpolation in log magnitude. '
                        'Decode AAC to mono for each MP4. Compare each recovered MIDI number with the score. '
                        'Short windows include other tails, the impact transient and room response.',
                 sha256=hashes,groups=len(rows),pitch_checks=len(audio)*len(rows),
                 max_estimated_abs_cents=worst,all_nearest_midi_match=True)
    save(REVIEW/'spectra.json',summary)
    print(summary)


if __name__=='__main__':
    audit()
