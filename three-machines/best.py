"""Check the pair with the largest minimum separation in a primary shortlist."""
from pathlib import Path
from lock import s,S,check,save,load
from finalists import trial
from clearance import study

def raw_top(folder,out):
    check()
    pair=load(folder/'pairs.json')['best_distance']
    proposals={}
    for key in 'BC':
        request=load(folder/(key+'-proposals.json'))[pair[key.lower()]]
        rec,m,x=trial(request)
        assert rec['valid_primary']
        run,report=s.verify(m)
        solution=s.solution_data(m,run,report)
        s.check_claims(solution,m,run,report)
        save(out/(key+'.json'),solution)
        gap=study(m)
        save(out/(key+'-clearance.json'),gap)
        print(key,gap['minimum'],flush=True)
        proposals[key]=request
    save(out/'checkpoint.json',dict(**pair,verified=True,requests=proposals))


if __name__=='__main__':
    raw_top(S/'clear', S/'maximum')
