"""Turn results/*.csv into the tables, figures and numbers used by the paper and slides."""
import csv, json, math, statistics as st
from collections import defaultdict
from pathlib import Path
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from scipy.stats import wilcoxon

root = Path(__file__).resolve().parent.parent
res, gen = root / 'results', root / 'paper' / 'generated'
gen.mkdir(parents=True, exist_ok=True)
SIZES = [1000, 4000, 16000, 64000, 256000]
DEV = range(8)

def read(kind):
    return [r for n in SIZES for r in csv.DictReader(open(res / f'{kind}_{n}.csv', encoding='utf-8'))]

raw = defaultdict(list)
for r in read('raw'):
    raw[int(r['n']), r['method'], int(r['block'])].append(float(r['us']))
TEST = sorted({k[2] for k in raw} - set(DEV))
def times(n, m, blocks=TEST): return [st.median(raw[n, m, b]) for b in blocks]
def med(n, m): return st.median(times(n, m))
def spread(n, m):
    q = st.quantiles(times(n, m), n=4, method='inclusive'); return q[0], q[2]

top = SIZES[-1]
choice = min(['symdel', 'symdel_unique'], key=lambda m: st.median(times(top, m, DEV)))
other = 'symdel' if choice == 'symdel_unique' else 'symdel_unique'
MAIN = [choice, 'trie', 'bktree', 'rapidfuzz', 'scan']
ALL = MAIN + [other, 'trie_noprune']
NAME = {choice: 'Symmetric delete', other: 'Sym.\\ delete (ablation)', 'trie': 'Trie, pruned',
        'trie_noprune': 'Trie, unpruned', 'bktree': 'BK-tree', 'rapidfuzz': 'RapidFuzz scan', 'scan': 'DP scan'}

# Wilcoxon signed-rank over held-out blocks, Holm-adjusted over every comparison with the choice
comp = [m for m in ALL if m != choice]
p = {(n, m): wilcoxon(times(n, m), times(n, choice)).pvalue for n in SIZES for m in comp}
adj, running = {}, 0.0
for i, k in enumerate(sorted(p, key=p.get)):
    running = max(running, min(1.0, p[k] * (len(p) - i))); adj[k] = running

build = defaultdict(list); mem = {}
for r in read('build'):
    build[int(r['n']), r['method']].append(float(r['build_ms'])); mem[int(r['n']), r['method']] = int(r['bytes'])
work = defaultdict(list); ok = defaultdict(list); cases = []
for r in read('cases'):
    if int(r['block']) in DEV: continue
    n, m = int(r['n']), r['method']
    work[n, m].append(int(r['work']))
    if m == 'scan':
        good = r['target'] == r['prediction']
        ok[n].append(good); ok[n, r['edit']].append(good)
        cases.append(r)

def num(x): return f'{x:.3g}' if x < 100 else f'{x:,.0f}'
def pval(x): return '$<10^{-6}$' if x < 1e-6 else f'{x:.2g}'
def table(name, cols, header, rows):
    body = ' \\\\\n'.join(' & '.join(r) for r in rows)
    (gen / name).write_text(f'\\begin{{tabular}}{{{cols}}}\n\\toprule\n{header} \\\\\n\\midrule\n{body} \\\\\n\\bottomrule\n\\end{{tabular}}\n', 'utf-8')
def bold_min(vals, fmt=num):
    return [f'\\textbf{{{fmt(v)}}}' if v == min(vals) else fmt(v) for v in vals]

cols = [bold_min([med(n, m) for m in ALL]) for n in SIZES]
heads = ' & '.join(f'{n // 1000}k' for n in SIZES)
table('latency.tex', 'lrrrrr', f'Method ($\\mu$s/query) & {heads}',
      [[NAME[m]] + [cols[j][i] + ('' if m == choice else ('$^{*}$' if adj[n, m] < 0.05 else '')) for j, n in enumerate(SIZES)]
       for i, m in enumerate(ALL)])
table('spread.tex', 'lrrrr', 'Method & Median & Q1--Q3 & Ratio & Holm $p$',
      [[NAME[m], num(med(top, m)), f'{num(spread(top, m)[0])}--{num(spread(top, m)[1])}',
        num(med(top, m) / med(top, choice)), '--' if m == choice else pval(adj[top, m])] for m in ALL])
slope = {}
for m in ALL:
    x = [math.log(n) for n in SIZES]; y = [math.log(med(n, m)) for n in SIZES]
    slope[m] = st.linear_regression(x, y).slope
table('work.tex', 'lrrrrrr', f'Candidates or edges per query & {heads} & Slope',
      [[NAME[m]] + [num(st.mean(work[n, m])) for n in SIZES] + [f'{slope[m]:.2f}'] for m in ALL])
idx = [choice, 'trie', 'bktree']
table('index.tex', 'lrrrrrr', 'Index & \\multicolumn{3}{c}{Memory (MiB)} & \\multicolumn{3}{c}{Build (ms)} \\\\\n & 16k & 64k & 256k & 16k & 64k & 256k',
      [[NAME[m]] + [num(mem[n, m] / 2**20) for n in SIZES[2:]] + [num(st.median(build[n, m])) for n in SIZES[2:]] for m in idx])
EDITS = ['delete', 'replace', 'insert']
table('accuracy.tex', 'lrrrr', 'Dictionary & Deletion & Substitution & Insertion & All',
      [[f'{n // 1000}k'] + [f'{100 * st.mean(ok[n, e]):.1f}\\%' for e in EDITS] + [f'{100 * st.mean(ok[n]):.1f}\\%'] for n in SIZES])

# three audited cases, taken as the first match in query order
words = (root / 'data' / 'words.txt').read_text('utf-8').split()
BW = dict(zip('ءآأؤإئابةتثجحخدذرزسشصضطظعغفقكلمنهوىي', "'|>&<}AbptvjHxd*rzs$SDTZEgfqklmnhwYy"))
def bw(w): return '\\texttt{' + ''.join(BW[c] for c in w).translate(str.maketrans({'&': r'\&', '}': r'\}', '$': r'\$', '|': r'\textbar{}', '<': r'\textless{}', '>': r'\textgreater{}', '{': r'\{', "'": r'\textquotesingle{}'})) + '}'
queries = [l.split('\t') for l in (root / 'data' / 'queries.tsv').read_text('utf-8').splitlines()]
at_top = [r for r in cases if int(r['n']) == top]
def first(cond): return next(r for r in at_top if cond(r, queries[int(r['query'])][3]))
picked = [('Deletion: the typo is itself a word', first(lambda r, q: r['edit'] == 'delete' and words[int(r['prediction'])] == q)),
          ('Substitution: recovered', first(lambda r, q: r['edit'] == 'replace' and r['target'] == r['prediction'])),
          ('Insertion: a more frequent neighbour wins', first(lambda r, q: r['edit'] == 'insert' and r['target'] != r['prediction'] and words[int(r['prediction'])] != q))]
table('cases.tex', 'llll', 'Case & Intended (rank) & Typed & Returned (rank)',
      [[label, f"{bw(words[int(r['target'])])} ({int(r['target']) + 1})", bw(queries[int(r['query'])][3]),
        f"{bw(words[int(r['prediction'])])} ({int(r['prediction']) + 1})"] for label, r in picked])

styles = ['o-', 's-', '^-', 'd-', 'x-', 'v--', '*--']
def plot(file, methods, value, label):
    plt.figure(figsize=(6, 3.4))
    for m, s in zip(methods, styles):
        plt.loglog(SIZES, [value(n, m) for n in SIZES], s, label=NAME[m].replace('\\', ''))
    plt.xlabel('Dictionary size (words)'); plt.ylabel(label); plt.grid(alpha=.3)
    plt.legend(fontsize=7, loc='center left', bbox_to_anchor=(1, .5)); plt.tight_layout()
    plt.savefig(gen / f'{file}.pdf'); plt.savefig(gen / f'{file}.png', dpi=200); plt.close()
plot('scaling', ALL, med, 'Median time per query (µs)')
plot('memory', idx, lambda n, m: mem[n, m] / 2**20, 'Index memory (MiB)')

def mac(name, value): return f'\\newcommand{{\\{name}}}{{{value}}}\n'
numbers = {
    'BestUs': num(med(top, choice)), 'TrieUs': num(med(top, 'trie')), 'BKUs': num(med(top, 'bktree')),
    'RFUs': num(med(top, 'rapidfuzz')), 'ScanUs': num(med(top, 'scan')),
    'TrieRatio': num(med(top, 'trie') / med(top, choice)), 'BKRatio': num(med(top, 'bktree') / med(top, choice)),
    'RFRatio': num(med(top, 'rapidfuzz') / med(top, choice)),
    'PruneRatio': num(med(top, 'trie_noprune') / med(top, 'trie')),
    'AccSmall': f'{100 * st.mean(ok[SIZES[0]]):.1f}\\%', 'AccLarge': f'{100 * st.mean(ok[top]):.1f}\\%',
    'BestMiB': num(mem[top, choice] / 2**20), 'TrieMiB': num(mem[top, 'trie'] / 2**20), 'BKMiB': num(mem[top, 'bktree'] / 2**20),
    'ScanSlope': f'{slope["scan"]:.2f}', 'BestSlope': f'{slope[choice]:.2f}', 'TrieSlope': f'{slope["trie"]:.2f}', 'BKSlope': f'{slope["bktree"]:.2f}',
}
qs = {i: l[3] for i, l in enumerate(queries)}
for e, key in zip(EDITS, ['Del', 'Sub', 'Ins']):
    g = [r for r in at_top if r['edit'] == e]
    numbers['Acc' + key] = f'{100 * st.mean(ok[top, e]):.1f}\\%'
    numbers['Exact' + key] = sum(r['target'] != r['prediction'] and words[int(r['prediction'])] == qs[int(r['query'])] for r in g)
    numbers['Wrong' + key] = sum(r['target'] != r['prediction'] for r in g)
numbers['PerNodeSmall'] = num(1000 * med(SIZES[0], 'bktree') / st.mean(work[SIZES[0], 'bktree']))
numbers['PerNodeLarge'] = num(1000 * med(top, 'bktree') / st.mean(work[top, 'bktree']))
numbers['BKShare'] = f"{100 * st.mean(work[top, 'bktree']) / top:.1f}\\%"
env = res / 'environment.txt'
(gen / 'numbers.tex').write_text(''.join(mac(k, v) for k, v in numbers.items()), 'utf-8')
(gen / 'environment.txt').write_text(env.read_text('utf-8') if env.exists() else 'not recorded\n', 'utf-8')
summary = dict(choice=choice, sizes=SIZES, median={m: [med(n, m) for n in SIZES] for m in ALL},
               slope=slope, acc={n: st.mean(ok[n]) for n in SIZES},
               acc_edit={e: st.mean(ok[top, e]) for e in EDITS},
               mem={m: [mem[n, m] / 2**20 for n in SIZES] for m in idx},
               build={m: [st.median(build[n, m]) for n in SIZES] for m in idx}, p={m: adj[top, m] for m in comp})
(res / 'summary.json').write_text(json.dumps(summary, indent=1))
print(json.dumps(summary, indent=1))
for f in ['cases.tex', 'work.tex']: print((gen / f).read_text('utf-8'))
