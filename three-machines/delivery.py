"""Cross-check that the reports belong to the exact files in the local delivery."""
import argparse
import base64
import re
from lock import HERE, L, T, E, digest, load, check

REVIEW = E / 'review'


def audit():
    check()
    # Independently tie the source voices to the standalone player.
    text = (HERE/'viewer.html').read_text()
    channels = re.findall(r'data-pcm="(.)">([^<]+)</script>',text)
    assert [k for k,samples in channels] == list('ABC')
    nominal = load(E/'verification.json')
    for k,samples in channels:
        assert base64.b64decode(samples,validate=True) == (T/'stems'/(k+'.wav')).read_bytes()[44:]
        assert digest(L/(k+'.json')) == nominal['machines'][k]['sha256']
    assert nominal['timing']['within_1ms'] and nominal['independent_timing']['within_1ms']
    assert len((E/'timing.csv').read_text().splitlines()) == 26
    assert len((E/'catches.csv').read_text().splitlines()) == 4
    for line in (HERE/'parent.sha256').read_text().splitlines():
        sha, path = line.split('  ',1)
        assert digest(HERE.parent/path)==sha, path
    for page in HERE.glob('*.md'):
        for rel in re.findall(r'\]\(([^)]+)\)',page.read_text()):
            path = rel.split('#')[0]
            assert (page.parent/path).exists(),(page,path)
    spectra = load(REVIEW/'spectra.json')
    assert spectra['pitch_checks']==140 and spectra['all_nearest_midi_match']
    picture = load(REVIEW/'registration.json')
    for fmt in ['wide','vertical']:
        h = digest(T/('Three-Machines-One-Song-'+fmt+'.mp4'))
        report = load(REVIEW/(fmt+'-delivery.json'))
        assert spectra['sha256'][fmt] == report['sha256'] == h == picture['formats'][fmt]['sha256']
        assert report['verified_video_timestamps']==report['image']['decoded_frames']==1350
        assert report['image']['glints_checked']==84 and report['sound']['events']==28
        assert report['image']['teaser_and_take_disk_probes']==picture['formats'][fmt]['projections']==3312
        print(fmt,h,'1350 frames, 84 strike glints, 28 transients, 3312 sphere projections')
        for engine in ('chromium','webkit'):
            doc=load(REVIEW/f'player-{engine}-{fmt}.json')
            assert doc['sha256']==h and not doc['errors'] and not doc['external']
            assert [p['muted'] for p in doc['passes']]==[False,True]
            assert all(p['ended'] and p['rate']==1 and p['monotone'] for p in doc['passes'])
            print(engine,fmt,'reported display drops, sound on / muted',
                  [p['droppedFrames'] for p in doc['passes']])
    for engine in ('chromium','webkit'):
        for page in ('viewer','classroom'):
            records=load(REVIEW/f'{page}-{engine}.json')
            assert len(records)==2
            for r in records:
                assert r['sha256']==digest(HERE/(page+'.html'))
                assert not r['errors'] and not r['external']
                if page=='viewer':
                    assert r['run']=='full' and r['end']['frame']==1349
                    assert r['audit']['backwards']==0
                else:
                    assert [v['vote'] for v in r['votes']]==['Pass','Fail']
        print(engine,'viewer and classroom passed at both sizes')
    print('Parent inputs, links, embedded PCM and reports match.')


def checksums():
    lines=[]
    for f in sorted(HERE.rglob('*')):
        p=f.relative_to(HERE)
        if not f.is_file() or p.parts[0]=='work' or f.name in ('.DS_Store','SHA256SUMS'):
            continue
        if '__pycache__' in p.parts or f.suffix=='.pyc':
            continue
        assert '.part' not in p.name
        lines.append(digest(f)+'  '+str(p))
    (HERE/'SHA256SUMS').write_text('\n'.join(lines)+'\n')
    print('Hashed',len(lines),'delivered files.')


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--manifest',action='store_true')
    args=cli.parse_args()
    audit()
    if args.manifest:
        checksums()
