"""Regenerate the search from the seeds. Write only to work/, keeping history."""
import argparse
import os

# Child processes import the same paths on both spawn and fork platforms.
os.environ['THREE_RESEARCH']='1'

from lock import HERE, E, L, S, check, digest, load, save, s, utc
from design import probes
from calibration import calibration
from search_designs import generate
from finalists import evaluate
from refine import evolve
from best import raw_top
from select_trio import select
from bearing import install
from mounting import probe
from counterexample import reproduce
from axes import test as align_edges
from rescue import rescue
from clearance import study
from verify import verify


def perturb(folder):
    probe(S/folder,S/folder/'mounting','BC')


def compare():
    check()
    result={}
    for k in 'BC':
        file=k+'.json'
        rebuilt=S/'installation'/file
        frozen=L/file
        s.same_data(load(rebuilt),load(frozen),tolerance=1.e-9)
        result[k]=dict(rebuilt=digest(rebuilt),archived=digest(frozen),
                       byte_identical=digest(rebuilt)==digest(frozen))
    return result


def main(history):
    check()
    assert E.parent==S.parent==HERE/'work'
    start=utc()
    if history:
        probes()
        calibration()
        perturb('first')
        reproduce()

    for folder,seeds,n,generations,top in [
        ('paired',[49201,81233],6500,20,20),
        ('alternate',[90217,69709],12500,34,24)
    ]:
        generate(S/folder,seeds,n,generations)
        evaluate(S/folder,top,4)
        if history:
            perturb(folder)
            if folder=='paired':
                align_edges(S/'paired',S/'aligned')
                perturb('aligned')

    def continuation(folder,legacy):
        evolve(S/folder,['paired','alternate'],[4619,3367],6000,45,legacy)
        evaluate(S/folder,28,4)

    if history:
        for sub in ('paired','aligned','alternate'):
            for k in 'BC':
                m=s.parse_machine(load(S/sub/(k+'.json')))
                save(S/sub/(k+'-clearance.json'),study(m))
        # This branch explicitly replays the original screening mistake.
        # A failed replay is expected only for this labeled archive.
        try:
            continuation('refined',True)
        except RuntimeError as err:
            if str(err)!='No pair ready for independent checks':
                raise
            rejected=load(S/'refined/primary.json')['B']
            assert all(r['order'][:7]==[1,2,3,4,5,6,8] for r in rejected)
        else:
            raise AssertionError('Historical rejection did not reproduce')
        rescue()
        perturb('rescued')

    continuation('clear',False)
    raw_top(S/'clear',S/'maximum')
    select(S/'maximum',S/'guarded')
    install(S/'guarded',S/'installation')
    if history:
        for folder in ['maximum','guarded','installation']:
            perturb(folder)
    rebuilt=compare()
    report=verify(S/'installation',E)
    summary=dict(started_utc=start,ended_utc=utc(),replayed_history=history,layouts=rebuilt,
                 minimum_normalized_rms=report['minimum_normalized_rms'],timing=report['timing'])
    save(E/'replay-search.json',summary)
    print(summary,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--history',action='store_true',help='Also replay intermediate experiments and rejections')
    main(p.parse_args().history)

