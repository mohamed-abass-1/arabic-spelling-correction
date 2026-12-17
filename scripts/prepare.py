"""Download the pinned frequency list, normalise it and generate the queries."""
import random, re, sys, unicodedata, urllib.request
from collections import Counter
from pathlib import Path

COMMIT = '525f9b560de45753a5ea01069454e72e9aa541c6'
URL = f'https://raw.githubusercontent.com/hermitdave/FrequencyWords/{COMMIT}/content/2018/ar/ar_full.txt'
data = Path(__file__).resolve().parent.parent / 'data'
data.mkdir(exist_ok=True)
source = data / 'ar_full.txt'
if not source.exists():
    urllib.request.urlretrieve(URL, source)

freq = Counter()
for line in source.read_text('utf-8').splitlines():
    parts = line.split()
    if len(parts) != 2:
        continue
    word = unicodedata.normalize('NFC', parts[0])
    word = ''.join(c for c in word if unicodedata.category(c) != 'Mn' and c != '\u0640')
    if 3 <= len(word) <= 12 and re.fullmatch('[\u0621-\u063a\u0641-\u064a]+', word):
        freq[word] += int(parts[1])
words = sorted(freq, key=lambda w: (-freq[w], w))[:256000]
assert len(words) == 256000, len(words)
(data / 'words.txt').write_text(''.join(w + '\n' for w in words), 'utf-8', newline='\n')

LETTERS = 'ابتثجحخدذرزسشصضطظعغفقكلمنهوي'
rng = random.Random(1701)
# 8 development blocks and 40 held-out blocks of 12 queries each
with open(data / 'queries.tsv', 'w', encoding='utf-8', newline='\n') as out:
    for i, k in enumerate(rng.sample(range(1000), 576)):
        w, op = words[k], i % 3                       # delete, replace, insert
        j = rng.randrange(len(w) + (op == 2))
        c = '' if op == 0 else rng.choice([x for x in LETTERS if op == 2 or x != w[j]])
        q = w[:j] + c + w[j + (op != 2):]
        print(i // 12, ['delete', 'replace', 'insert'][op], k, q, sep='\t', file=out)
print(f'{len(freq)} eligible forms, kept {len(words)}; 576 queries')
