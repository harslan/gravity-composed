"""Build the offline voting sheet from the preserved fifth mounting draw."""
from lock import E, HERE, L, load, check


def graphic(errors, entry, pad, tol):
    # Each timing error is plotted in ms on a shared linear axis.
    x = lambda i: 64 + (i-1)*20
    y = lambda ms: 106 - ms*5.15
    parts = [f'<rect x="48" y="{y(tol)}" width="660" height="{10.3*tol}" fill="#222b30"/>']
    for t in [tol, 0, -tol]:
        label = f'{int(t):+d}' if t else '0'
        parts.append(f'<path d="M48 {y(t)}H708" stroke="#708089" stroke-dasharray="{2 if t else 700} 4"/>'
                     f'<text x="39" y="{y(t)+5}" text-anchor="end">{label}</text>')
    parts.append('<path d="M564 22V199" stroke="#67727c"/>')
    for i in [1, 5, 10, 15, 20, 25]:
        parts.append(f'<text x="{x(i)}" y="221" text-anchor="middle">{i}</text>')
    points = ' '.join(f'{x(i)},{y(v)}' for i,v in enumerate(errors, 1))
    parts.append(f'<polyline points="{points}" stroke="#cca563" stroke-width="2.4" fill="none"/>')
    for i,v in enumerate(errors, 1):
        parts.append(f'<circle cx="{x(i)}" cy="{y(v)}" r="4.6" fill="#ffdc9e">'
                     f'<title>Attack {i}, {v:+.3f} ms</title></circle>')
    parts.append('<g class="sealed"><text x="637" y="115" text-anchor="middle" style="font-size:36px">?</text></g>')
    for xx, val, lbl, col in [(602, entry, 'Rim', '#ff866d'), (674, pad, 'Pad', '#f4efe1')]:
        parts.append(f'<text text-anchor="middle" x="{xx}" y="221">{lbl}</text>')
        parts.append(f'<g class="key"><path d="M{xx} 106V{y(val)}" stroke="{col}" stroke-width="1.5"/>'
                     f'<circle cx="{xx}" cy="{y(val)}" r="6.3" fill="{col}">'
                     f'<title>{lbl}, {val:+.3f} ms</title></circle></g>')
    return ''.join(parts)


def build():
    pre = check()
    data = load(E/'rejected-C-trial05.json')
    trial = data['measurement']
    tol = pre['mandatory']['max_abs_errors_ms']['cup_entry']
    target = pre['score']['first_onset_after_release_s'] + pre['score']['duration_to_pad_s']
    times = [ev['time_s'] for ev in data['events']]
    notes = pre['score']['notes']
    errors = [(t - pre['score']['first_onset_after_release_s'] - n['onset_s'])*1000 for t,n in zip(times,notes)]
    entry = 1000*(data['catch']['entry_time_s']-target)
    pad = 1000*(times[-1]-target)
    assert len(errors) == 25 and max(map(abs,errors)) < tol and abs(entry) > tol > abs(pad)
    assert data['catch']['settled'] and trial['rejection'] == 'Entry off grid'
    assert abs(entry-data['independent_entry_error_ms']) < 1e-7
    counts = load(E/'mounting/holdout.json')['results'][0]
    accepted = [1000*(load(L/(k+'.json'))['catch']['entry_time_s']-target) for k in 'ABC']
    fields = dict(
        chart=graphic(errors,entry,pad,tol), tol=f'{tol:g}',
        max=f"{max(map(abs,errors)):.3f}", late=f'{abs(entry):.3f}', pad=f'{abs(pad):.3f}',
        miss=f'{abs(entry)-tol:.3f}', first=f'{min(map(abs,accepted)):.2f}',
        last=f'{max(map(abs,accepted)):.2f}', passed=counts['all_pass'], total=counts['trials'])
    html = (HERE/'classroom.template.html').read_text()
    for key, value in fields.items():
        html = html.replace('@@'+key+'@@', str(value))
    assert '@@' not in html
    (HERE/'classroom.html').write_text(html)
    print('Offline classroom vote created for recorded trial 5',entry,pad)


if __name__ == '__main__':
    build()

