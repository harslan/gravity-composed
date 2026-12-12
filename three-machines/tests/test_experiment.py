"""Scientific regression cases. Two are archived failures, two are controls."""
import csv
from copy import deepcopy
from dataclasses import replace
import unittest
import numpy as np

from lock import s, check, L, S, E, load, digest
from rebuild import rebuild
from shapes import align, compare, centers, control
from verify import solids, independent_score, ranges
from counterexample import draw
from refine import returns
from audio_check import events, correlate


class Experiment(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.protocol = check()
        cls.data = {k:load(L/(k+'.json')) for k in 'ABC'}
        cls.models = {k:solids(d, cls.protocol) for k,d in cls.data.items()}
        cls.runs = {k:s.simulate(m) for k,m in cls.models.items()}

    def test_release_stock_and_catches(self):
        for k in 'ABC':
            with self.subTest(key=k):
                m, run = self.models[k], self.runs[k]
                s.inspect_run(m, run)
                self.assertTrue(independent_score(m,run)['retained'])
                self.assertEqual(run.hits[0].t, s.LEAD)
                self.assertEqual(self.protocol['initial_state']['position'], list(m.release))
                self.assertAlmostEqual(m.release[1]-run.catch.rest[1],self.protocol['selection']['baseline_drop_m'],10)
                self.assertEqual(len(run.hits),26)
                for h in run.hits[:25]:
                    self.assertLessEqual(s.dot(h.vout,h.n),-s.E*s.dot(h.vin,h.n))

    def test_rebuild_selected(self):
        for k in 'BC':
            model, stats = rebuild(k)
            self.assertLess(stats['largest_bar_coordinate_or_axis_difference'],1.e-10)
            self.assertEqual(len(model.bars),25)

    def test_transformed_duplicate_is_detected(self):
        a = centers(self.runs['A'])
        test = control(a)
        self.assertTrue(test['reflected'])
        self.assertLess(test['normalized_rms'],1.e-12)
        self.assertAlmostEqual(test['scale'],2.73,places=12)
        for a,b in ['AB','BC','CA']:
            x, y = centers(self.runs[a]), centers(self.runs[b])
            fwd, rev = compare(x,y),align(y,x)
            self.assertAlmostEqual(fwd['normalized_rms'],rev['normalized_rms'],places=12)
            self.assertGreater(fwd['normalized_rms'],self.protocol['selection']['near_copy_if_normalized_residual_below'])
            self.assertGreater(fwd['bend_rms_deg'],0)

    def test_wrong_claim_does_not_change_trajectory(self):
        # Synthetic control. Erase intended events and lie about the pad time.
        data = deepcopy(self.data['A'])
        data['events']=[]
        data['catch']={'landing_time_s':20}
        m = solids(data,self.protocol)
        same = s.simulate(m)
        self.assertEqual(same.hits,self.runs['A'].hits)
        with self.assertRaises(s.Invalid):
            s.check_claims(data,m,same,self.data['A']['verification'])

    def test_reject_wider_cup_and_different_velocity(self):
        for path in [('cup','inner_radius'),('initial_state','velocity'),('physics','restitution')]:
            bad = deepcopy(self.data['C'])
            if path[1]=='velocity':
                bad[path[0]][path[1]][0] = .001
            else:
                bad[path[0]][path[1]] += .0001
            with self.assertRaises((s.Invalid,ValueError)):
                solids(bad,self.protocol)

    def test_early_trial_five(self):
        archived=load(E/'rejected-C-trial05.json')
        actual=draw(s.parse_machine(load(S/'first/C.json')),5)
        self.assertEqual(s.parse_machine(archived),actual)
        r=s.simulate(actual)
        self.assertEqual([h.bar for h in r.hits],list(range(1,26))+[0])
        self.assertEqual(r.stop,'settled')
        self.assertAlmostEqual((r.catch.entry_t-s.LEAD-s.GRID[-1])*1.e3,archived['entry_error_ms'],8)
        self.assertLess(abs(r.hits[-1].t-s.LEAD-s.GRID[-1]),s.TOL)
        with self.assertRaisesRegex(s.Invalid,'Entry off grid'):
            s.inspect_run(actual,r)

    def test_archived_clearance_false_positive(self):
        example=load(S/'refined/rejected-B.json')
        m=s.parse_machine(example)
        bad=s.simulate(m)
        self.assertEqual([h.bar for h in bad.hits],[1,2,3,4,5,6,8])
        self.assertNotEqual(bad.hits[-1].feature,'playing_face')
        x=np.array([b.target for b in m.bars]+[m.cup.floor])
        self.assertLess(returns.py_func(x),.14)
        self.assertGreater(returns.py_func(x,True),.34)
        other=x+np.array([1.,6.3,-2.])
        self.assertAlmostEqual(returns.py_func(x),returns.py_func(other),places=11)

    def test_time_table_and_mistimed_control(self):
        rows, result = ranges(self.runs.values())
        with open(E/'timing.csv') as f:
            saved = list(csv.DictReader(f))
        self.assertEqual(len(saved),25)
        for a,b in zip(rows,saved,strict=True):
            for key in ['A_s','B_s','C_s','target_s','spread_ms']:
                self.assertAlmostEqual(float(b[key]),a[key],8)
        self.assertTrue(result['within_1ms'])
        # Marked synthetic control of the additional rule, never fed to physics.
        fixture = deepcopy(self.runs['C'])
        delayed=replace(fixture.hits[10],t=fixture.hits[10].t+.0015)
        fixture=replace(fixture,hits=fixture.hits[:10]+(delayed,)+fixture.hits[11:])
        _, fail = ranges([self.runs['A'], self.runs['B'], fixture])
        self.assertFalse(fail['within_1ms'])
        self.assertEqual(fail['at_note'],11)

    def test_audio_clock_and_delayed_control(self):
        for (_,index),group in events().items():
            for row in group:
                h=self.runs[row['machine']].hits[index-1]
                self.assertAlmostEqual(h.t,float(row['physics_time_s']),9)
                hz=s.PITCH_FACTOR/self.models[row['machine']].bars[index-1].length**2
                self.assertAlmostEqual(hz,float(row['fundamental_hz']),8)
        # Known synthetic signal tests the sign and magnitude of the lag estimate.
        signal=np.random.default_rng(513).normal(size=12000)
        lag, strength=correlate(np.roll(signal,73),signal,4300)
        self.assertEqual(lag,73)
        self.assertGreater(strength,.99999)

    def test_frozen_holdout(self):
        report=load(E/'mounting/holdout.json')
        self.assertEqual(report['layout_hashes'],{k:digest(L/(k+'.json')) for k in 'ABC'})
        with open(E/'mounting/holdout.csv') as f:
            rows=list(csv.DictReader(f))
        for item in report['results']:
            group=[r for r in rows if float(r['mm'])==item['mm']]
            self.assertEqual(len(group),item['trials'])
            joint=[r for r in group if all(r[k]=='pass' for k in 'ABC')]
            self.assertEqual(len(joint),item['all_pass'])
            self.assertEqual(sum(float(r['max_note_spread_ms'])<=1 for r in joint),item['all_pass_within_1ms'])


if __name__ == '__main__':
    unittest.main()
