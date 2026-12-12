"""Matched mounting trials. Always replay from the actual exported solids."""
from lock import s,L,S,E,load,save,check
from pathlib import Path
import argparse


def probe(folder, output, names):
    check()
    for key in names:
        m=s.parse_machine(load(folder/(key+'.json')))
        print(folder.name, key, flush=True)
        result=s.tolerance_tests(m)
        save(output/(key+'.json'),result)
        for row in result:
            failures = [t['rejection'] for t in row['trials'] if not t['passed']]
            print('Failures',len(failures), failures[:4], flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--folder',type=Path,default=L)
    p.add_argument('--output',type=Path,default=E/'mounting')
    p.add_argument('--names',default='ABC')
    o=p.parse_args()
    probe(o.folder,o.output,o.names)
