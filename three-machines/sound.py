"""Mix three isolated stems at their measured (fractional) sample times."""
from pathlib import Path
import math
import wave
import hashlib
import numpy as np
from scipy import signal
from scipy.io import wavfile
from lock import s,T,E,HERE,save,load,check
from verify import csv_out

EDIT=load(HERE/'film/edit.json')
HZ=EDIT['sampleRate']
PER=HZ//EDIT['fps']
assert PER*EDIT['fps']==HZ
N=EDIT['frames']*PER
PAN=(-.32,0.,.32)


def tap_filter(noise,freq):
    # RBJ constant peak band-pass, Q as in src/audio.ts.
    w=2*np.pi*freq/HZ
    a=np.sin(w)/(2*.73)
    return signal.lfilter([a,0.,-a],[1.+a,-2*np.cos(w),1.-a],noise)


def impulse(h):
    # Fractional onset is retained for every oscillator. The first PCM
    # sample used is the first sample at or after the contact.
    start=math.ceil(h['t']*HZ)
    fraction=start-h['t']*HZ
    velocity=h['normalSpeed']
    modes=h['partials']
    size=int((10*modes[0]['tau']+.008)*HZ)
    time=(np.arange(size,dtype=float)+fraction)/HZ
    audio=np.zeros(size)
    for j,partial in enumerate(modes):
        tau=partial['tau']
        f=partial['hz']
        rise=.0016 if not j else .00072
        if f>.475*HZ:
            continue
        t=time[:round((10*tau+rise)*HZ)]
        end=np.clip((10*tau+rise-t)/.004,0,1)
        env=np.where(t<rise,t/rise,np.exp(-(t-rise)/tau))
        audio[:len(t)]+=partial['amplitude']*np.sin(2*np.pi*f*t)*env*end
    # One impact transient from the same callback as the flexural modes.
    count=round(HZ*.022)
    noise=np.empty(count)
    state=104729
    for i in range(count):
        state=(1664525*state+1013904223)&0xffffffff
        noise[i]=state/0x80000000-1
    noise*=np.exp(-8*np.arange(count)/count)
    tap=tap_filter(noise,2400+min(velocity,9)*470)
    audio[:count]+=tap*modes[0]['amplitude']*(.26+.026*velocity)
    return audio


def room(key):
    # Very low level, deterministic, diffuse tail per physical position.
    # Dry arrivals use unity gain with no time shift or phase rotation.
    n=int(.79*HZ)
    t=np.arange(n)/HZ
    rng=np.random.default_rng(8731+key)
    ir=signal.lfilter([.52],[1.,-.48],rng.normal(size=n))
    ir*=np.where(t<.008,0.,(1.-np.exp(-np.maximum(t-.008,0.)/.009))*np.exp(-t/.108))
    ir*=.072/np.linalg.norm(ir)
    return ir


def render(voice,k):
    main=np.zeros(N)
    events=[]
    # Each editorial section uses a single offset for the entire ensemble.
    for h in voice['attacks']:
        tone=impulse(h)
        for section,offset in [('teaser',-EDIT['teaserInFrame']),('take',EDIT['releaseFrame'])]:
            at=h['t']+offset/EDIT['fps']
            if section=='teaser' and not 0<=at<EDIT['cutFrame']/EDIT['fps']:
                continue
            start=math.ceil(h['t']*HZ)+offset*PER
            assert start>=0 and start+len(tone)<=N
            main[start:start+len(tone)]+=tone
            events.append(dict(machine='ABC'[k],section=section,bar=h['bar'],physics_time_s=h['t'],
                 presentation_s=at,first_sample=start,quantization_us=(start/HZ-at)*1e6,
                 normal_speed_m_s=h['normalSpeed'],fundamental_hz=h['partials'][0]['hz']))
    wet=signal.fftconvolve(main,room(k))[:N]
    wet[:min(r['first_sample'] for r in events)+int(.008*HZ)]=0.
    return main+wet,sorted(events,key=lambda row:row['presentation_s'])


def pcm24(dest,x):
    words=np.rint(x*8388608)
    assert np.max(abs(words))<8388608
    raw=words.astype('<i4').reshape(-1).view(np.uint8).reshape(-1,4)[:,:3].copy()
    with wave.open(str(dest),'wb') as f:
        f.setparams((1 if x.ndim==1 else x.shape[1],3,HZ,len(x),'NONE','PCM'))
        f.writeframes(raw.tobytes())


def db(x):
    return float(20*np.log10(max(1.e-15,float(x))))


def levels(x):
    peak=np.max(np.abs(x))
    true=np.max(np.abs(signal.resample_poly(x,4,1,axis=0,window=('kaiser',9.))))
    return dict(peak_dbfs=db(peak),oversampled_4x_peak_dbfs=db(true),rms_dbfs=db(np.mean(x*x)**.5))


def stereo(x):
    result=levels(x)
    mono=x.mean(1)
    result.update(correlation=float(np.corrcoef(x.T)[0,1]),
        mono_relative_power_db=db(np.mean(mono**2)**.5/np.mean(x*x)**.5))
    return result


def mix():
    check()
    dest=T/'stems'
    dest.mkdir(exist_ok=True,parents=True)
    voices=load(E/'excitations.json')
    rows=[]
    signals=[]
    for k,key in enumerate('ABC'):
        voice=voices[key]
        run=s.simulate(s.parse_machine(load(HERE/'layouts'/(key+'.json'))))
        assert len(voice['attacks'])==25
        for h,hit in zip(voice['attacks'],run.hits):
            assert h['bar']==hit.bar and abs(h['t']-hit.t)<2e-8
        sound,events=render(voice,k)
        assert [q['bar'] for q in events]==[7,8,9]+list(range(1,26))
        signals.append(sound)
        rows.extend(events)
    csv_out(E/'audio-events.csv',rows)
    mono=np.stack(signals,axis=-1)
    r=(np.array(PAN)+1)*np.pi/4
    gains=np.column_stack((np.cos(r),np.sin(r)))/3
    unscaled=mono@gains
    gain=min(.63/np.max(np.abs(unscaled)),.89/np.max(np.abs(mono)))
    iso=mono*gain
    pair=iso@gains
    report=dict(sample_rate=HZ,duration_s=N/HZ,pan=PAN,stereo_matrix=gains.tolist(),common_gain=gain,
         room='Position-dependent synthetic diffuse decay. No direct-sound delay.',
         mapping_samples_per_video_frame=PER,mix=stereo(pair),solos={})
    for i,k in enumerate('ABC'):
        pcm24(dest/(k+'.wav'),iso[:,i])
        report['solos'][k]=levels(iso[:,i])
    pcm24(T/'mix.wav',pair)
    # Check that the published solos reconstruct the master, to quantization.
    def read(file):
        rate,a=wavfile.read(file)
        assert rate==HZ
        return a.astype(float)/2**31
    from_stems=np.stack([read(dest/(k+'.wav')) for k in 'ABC'],axis=1)@gains
    report['max_solo_reconstruction_error']=float(np.max(np.abs(from_stems-read(T/'mix.wav'))))
    assert report['max_solo_reconstruction_error']<2**-22
    save(E/'audio.json',report)
    print(report)


if __name__=='__main__':
    mix()
