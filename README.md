# Fast One-Edit Spelling Correction for Arabic
Algorithms course project, Team 17. BK-tree vs. symmetric-delete index vs. Levenshtein trie, in C++17.

## Run everything
Linux, WSL or Colab, with g++, git, Python 3 and about 2 GB of free RAM. Takes roughly 10 minutes.

    pip install -r requirements.txt
    bash run.sh
    python3 slides/make_slides.py

`run.sh` downloads the pinned data and rapidfuzz-cpp 3.0.5, runs the correctness checks and the benchmark, and writes `results/` and `paper/generated/`.

## Layout
- `src/benchmark.cpp`: all search methods, self-test and timing
- `scripts/`: data preparation and analysis
- `results/`: raw measurements
- `paper/`: LIPIcs source and PDF
- `slides/`: presentation

## Data and credits
Frequencies: hermitdave/FrequencyWords (content CC BY-SA 4.0), derived from OpenSubtitles. RapidFuzz: MIT. LIPIcs class: Dagstuhl Publishing.
