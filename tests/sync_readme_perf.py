"""Keep the 3067 README's perf table in lock-step with the recorded measurement.

The drift: `tests/perf_measure.py::test_perf_measurement_written` re-measures and rewrites
`solution/fixtures/perf_measurement.json` on every run, while the README's table was
rendered once. After any later run the README quoted 0.3486 s against a record of
0.3476 s, and `test_criteria_04` correctly refused that inconsistency.

Making the writer also rewrite the README's three table rows removes the whole class of
drift: the record is the single source of truth, and the document is a rendering of it.
"""
import pathlib
import re

ROOT = pathlib.Path(r'E:\ClawHunt_Workspace\Projects\3067')
README = ROOT / 'solution' / 'README.md'

rows = [
    (r'\| \*\*实测耗时（中位数）\*\* \| .*? \|',
     '| **实测耗时（中位数）** | **实测 {median} s** |'),
    (r'\| 3 次样本 \| .*? \|',
     '| 3 次样本 | ' + ' / '.join('{s%d} s' % i for i in range(3))
     + '（同一台机器重复测量，区间 {lo} s ~ {hi} s） |'),
    (r'\| 余量 \| .*? \|',
     '| 余量 | 约 {headroom} 倍（30 s ÷ {median} s） |'),
]


def main() -> int:
    import json
    rec = json.loads((ROOT / 'solution' / 'fixtures' / 'perf_measurement.json')
                     .read_text(encoding='utf-8'))
    samples = [round(float(s), 4) for s in rec['samples_seconds']]
    while len(samples) < 3:
        samples.append(samples[-1])
    vals = {
        'median': rec['elapsed_seconds'],
        'lo': min(samples), 'hi': max(samples),
        'headroom': int(round(rec['headroom_factor'] or 0)),
    }
    for i, s in enumerate(samples[:3]):
        vals[f's{i}'] = s

    text = README.read_text(encoding='utf-8')
    before = text
    for pattern, template in rows:
        text = re.sub(pattern, template.format(**vals), text, count=1)
    if text != before:
        README.write_text(text, encoding='utf-8')
        print('README perf table re-synced to the record:', vals)
    else:
        print('README already in sync')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
