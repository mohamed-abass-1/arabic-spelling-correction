"""Build the 10-slide talk from results/summary.json."""
import json
from pathlib import Path
from pptx import Presentation
from pptx.util import Inches as I, Pt
from pptx.dml.color import RGBColor

root = Path(__file__).resolve().parent.parent
S = json.loads((root / 'results' / 'summary.json').read_text())
med = {m: v[-1] for m, v in S['median'].items()}; best = med[S['choice']]
NAVY = RGBColor(0x14, 0x2E, 0x4F); INK = RGBColor(0x22, 0x22, 0x22)
TEAM = ['Ehab Maher', 'Mohamed Abbas', 'Abdelrahman El-Leithy', 'Mohamed Abdelmonem Saber']
SPEAKERS = {1: 0, 2: 0, 3: 1, 4: 0, 5: 1, 6: 1, 7: 3, 8: 3, 9: 2, 10: 2}
FULL = ['Ehab Maher Abdel Sattar El-Saeed Ramadan', 'Abdelrahman El-Leithy Ibrahim Namsha',
        'Mohamed Abdelmonem Mohamed El-Sawy Saber', 'Mohamed Abbas Abdel Fattah Hassan Salama']
prs = Presentation(); prs.slide_width, prs.slide_height = I(13.333), I(7.5)

def slide(title, bullets=(), image=None, table=None, notes=''):
    s = prs.slides.add_slide(prs.slide_layouts[5])
    t = s.shapes.title; t.left, t.top, t.width, t.height = I(.7), I(.4), I(12), I(1)
    t.text = title; f = t.text_frame.paragraphs[0].font; f.size, f.bold, f.color.rgb = Pt(32), True, NAVY
    if bullets:
        tf = s.shapes.add_textbox(I(.7), I(1.7), I(5 if image else 12), I(5)).text_frame; tf.word_wrap = True
        for k, b in enumerate(bullets):
            p = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
            p.text = b; p.space_after = Pt(16); p.font.size = Pt(22); p.font.color.rgb = INK
    if table:
        g = s.shapes.add_table(len(table), len(table[0]), I(.7), I(3.6 if bullets else 1.8), I(12), I(.45 * len(table))).table
        for r, row in enumerate(table):
            for c, v in enumerate(row):
                g.cell(r, c).text = v; g.cell(r, c).text_frame.paragraphs[0].font.size = Pt(18)
    if image:
        s.shapes.add_picture(str(root / 'paper' / 'generated' / image), I(5.9), I(1.7), width=I(7))
    n = len(prs.slides); speaker = TEAM[SPEAKERS[n]]
    s.notes_slide.notes_text_frame.text = f'Speaker: {speaker}. {notes}'

f = lambda x: f'{x:.3g}' if x < 100 else f'{x:,.0f}'
slide('Fast One-Edit Spelling Correction for Arabic',
      ['Which index answers fastest at identical accuracy, and at what cost?', 'Team 17'] + FULL,
      notes='Introduce the team and the question.')
slide('Problem', ['Input: a typed word. Output: the closest dictionary word, at most one edit away.',
      'Scanning every word grows linearly with the dictionary.',
      'Arabic has dense neighbourhoods: many short strings are real words.',
      'Shared rule: smallest distance, then most frequent word.'], notes='The shared rule makes accuracy identical, so only cost differs.')
slide('Three indexes, two baselines', ['BK-tree: prune by the triangle inequality.',
      'Trie + Levenshtein row: stop when the row minimum exceeds 1.',
      'Symmetric delete: hash all one-letter deletions, then verify.',
      'Baselines: our DP scan and a RapidFuzz (library) scan.'], notes='Explain each pruning idea with one small example.')
slide('Experiment', ['FrequencyWords Arabic (subtitles): 1k to 256k words.',
      '480 held-out one-edit queries, 40 blocks; 96 development queries.',
      'C++17 -O3, one thread, 5 rounds, median and quartiles.',
      'Self-test on 20,000 random queries; every method must match the scan.',
      'Wilcoxon signed-rank with Holm correction.'], notes='Targets come from the 1,000 most frequent words.')
slide('Query time grows very differently', ['Log-log axes.', f'Fitted exponent: symmetric delete {S["slope"][S["choice"]]:.2f}, trie {S["slope"]["trie"]:.2f}, BK-tree {S["slope"]["bktree"]:.2f}.'],
      image='scaling.png', notes='Read the gap between the curves at the right edge.')
NAMES = {S['choice']: 'Symmetric delete', 'trie': 'Trie', 'bktree': 'BK-tree', 'rapidfuzz': 'RapidFuzz scan', 'scan': 'DP scan'}
slide('Main result at 256,000 words', table=[['Method', 'µs per query', 'Times slower']] + [[v, f(med[m]), f(med[m] / best)] for m, v in NAMES.items()],
      notes='All differences from symmetric delete are significant.')
slide('Speed costs memory', [f'At 256k words: symmetric delete {f(S["mem"][S["choice"]][-1])} MiB,',
      f'trie {f(S["mem"]["trie"][-1])} MiB, BK-tree {f(S["mem"]["bktree"][-1])} MiB.',
      f'Build: {f(S["build"][S["choice"]][-1])} ms against {f(S["build"]["trie"][-1])} ms for the trie.'],
      image='memory.png', notes='The trie is the choice when memory is tight.')
slide('What makes it fast: ablations', [f'Trie without pruning: {f(med["trie_noprune"] / med["trie"])}× slower.',
      'Duplicate suppression: only a few percent fewer checks, no practical gain.',
      'BK-tree visits about 2% of words, but each visit gets much slower as the tree grows (likely cache misses; not measured).'],
      notes='Say clearly that the cache explanation is a hypothesis.')
e = S['acc_edit']
slide('Where correction fails', [f'Accuracy falls from {100 * S["acc"]["1000"]:.1f}% to {100 * S["acc"]["256000"]:.1f}% as the dictionary grows.',
      f'At 256k: insertion {100 * e["insert"]:.1f}%, substitution {100 * e["replace"]:.1f}%, deletion {100 * e["delete"]:.1f}%.',
      'Main cause: the typo is itself a word, so the exact match wins.', 'A faster index cannot fix this; context and better ranking can.'],
      notes='Give the deletion example from the paper.')
slide('Conclusion and limitations', ['Fastest: symmetric delete. Smallest and quick to build: trie.',
      'Synthetic uniform errors, one edit only, one corpus, one machine.',
      'Next: real typing errors, radius two, context-aware ranking.'], notes='Invite questions.')
prs.save(root / 'slides' / 'Presentation.pptx')
