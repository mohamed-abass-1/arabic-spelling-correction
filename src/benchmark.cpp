// One-edit Arabic spelling correction: six search methods plus a RapidFuzz scan.
// usage: benchmark <data_dir> <out_dir> <dictionary_size>
#include <rapidfuzz/distance/Levenshtein.hpp>
#include <algorithm>
#include <chrono>
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <memory>
#include <new>
#include <random>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <vector>
using namespace std;
using Word = u32string;

// Live heap bytes, used to report index memory.
static size_t liveBytes = 0;
void* operator new(size_t n) {
    void* p = malloc(n + 16);
    if (!p) throw bad_alloc();
    *static_cast<size_t*>(p) = n; liveBytes += n;
    return static_cast<char*>(p) + 16;
}
void operator delete(void* p) noexcept {
    if (!p) return;
    char* b = static_cast<char*>(p) - 16;
    liveBytes -= *reinterpret_cast<size_t*>(b); free(b);
}
void operator delete(void* p, size_t) noexcept { operator delete(p); }

static Word decode(const string& s) {
    Word w;
    for (size_t i = 0; i < s.size();) {
        unsigned char c = s[i];
        int len = c < 0x80 ? 1 : c < 0xE0 ? 2 : c < 0xF0 ? 3 : 4;
        char32_t v = len == 1 ? c : c & (0x7F >> len);
        for (int k = 1; k < len; k++) v = (v << 6) | (s[i + k] & 0x3F);
        w += v; i += len;
    }
    return w;
}

// Words are stored in frequency-rank order, so a smaller index means a more frequent word.
struct Data { const vector<Word>& w; int n; };
struct Best {
    int d = 2, id = -1;
    void hit(int nd, int i) { if (nd <= 1 && (nd < d || (nd == d && i < id))) { d = nd; id = i; } }
};

static int dp[24][24];
static int step(int i, char32_t c, const Word& s) {   // one Wagner-Fischer row
    int low = dp[i][0] = i;
    for (int j = 1; j <= int(s.size()); j++) {
        dp[i][j] = min({dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + (c != s[j - 1])});
        low = min(low, dp[i][j]);
    }
    return low;
}
static int distanceDP(const Word& a, const Word& b) {
    for (int i = 1; i <= int(a.size()); i++) step(i, a[i - 1], b);
    return dp[a.size()][b.size()];
}

struct Index {
    Data x; long work = 0;
    explicit Index(Data d) : x(d) {}
    virtual ~Index() = default;
    virtual void search(const Word& s, Best& best) = 0;
    int run(const Word& s) { Best b; work = 0; search(s, b); return b.id; }
};
struct Scan : Index {
    using Index::Index;
    void search(const Word& s, Best& b) override {
        for (int i = 0; i < x.n; i++) { ++work; b.hit(distanceDP(x.w[i], s), i); }
    }
};
struct LibraryScan : Index {
    using Index::Index;
    void search(const Word& s, Best& b) override {
        rapidfuzz::CachedLevenshtein<char32_t> scorer(s);
        for (int i = 0; i < x.n; i++) { ++work; b.hit(int(scorer.distance(x.w[i], 1)), i); }
    }
};
struct BKTree : Index {
    vector<map<int, int>> child;
    explicit BKTree(Data d) : Index(d), child(d.n) {
        for (int i = 1; i < d.n; i++)
            for (int k = 0;;) {
                auto p = child[k].emplace(distanceDP(d.w[i], d.w[k]), i);
                if (p.second) break;
                k = p.first->second;
            }
    }
    void walk(int i, const Word& s, Best& b) {
        ++work;
        int d = distanceDP(x.w[i], s);      // exact distance: the pruning rule needs it
        b.hit(d, i);
        for (auto it = child[i].lower_bound(d - 1); it != child[i].end() && it->first <= d + 1; ++it)
            walk(it->second, s, b);
    }
    void search(const Word& s, Best& b) override { walk(0, s, b); }
};
struct Trie : Index {
    struct Node { vector<pair<char32_t, int>> next; int id = -1; };
    vector<Node> node; bool prune;
    Trie(Data d, bool p) : Index(d), node(1), prune(p) {
        for (int i = 0; i < d.n; i++) {
            int t = 0;
            for (char32_t c : d.w[i]) {
                int k = -1;
                for (auto& e : node[t].next) if (e.first == c) { k = e.second; break; }
                if (k < 0) { k = int(node.size()); node[t].next.emplace_back(c, k); node.emplace_back(); }
                t = k;
            }
            node[t].id = i;
        }
    }
    void walk(int t, int depth, const Word& s, Best& b) {
        for (auto& e : node[t].next) {
            ++work;
            // words have at most 12 letters, so depth stays inside dp
            if (step(depth, e.first, s) > 1 && prune) continue;
            if (node[e.second].id >= 0) b.hit(dp[depth][s.size()], node[e.second].id);
            walk(e.second, depth + 1, s, b);
        }
    }
    void search(const Word& s, Best& b) override { walk(0, 1, s, b); }
};
template <class F> static void deletionKeys(const Word& s, F f) {
    f(s);
    for (size_t j = 0; j < s.size(); j++)
        if (!j || s[j] != s[j - 1]) f(Word(s).erase(j, 1));
}
struct SymmetricDelete : Index {
    unordered_map<Word, vector<int>> postings;
    vector<int> seen; int stamp = 0; bool unique;
    SymmetricDelete(Data d, bool u) : Index(d), seen(u ? d.n : 0), unique(u) {
        for (int i = 0; i < d.n; i++)
            deletionKeys(d.w[i], [&](const Word& k) { postings[k].push_back(i); });
    }
    void search(const Word& s, Best& b) override {
        ++stamp;
        deletionKeys(s, [&](const Word& k) {
            auto it = postings.find(k);
            if (it == postings.end()) return;
            for (int i : it->second) {
                if (unique) { if (seen[i] == stamp) continue; seen[i] = stamp; }
                ++work; b.hit(distanceDP(x.w[i], s), i);
            }
        });
    }
};

static const char* NAMES[] = {"scan", "rapidfuzz", "bktree", "trie", "trie_noprune", "symdel", "symdel_unique"};
static const int METHODS = 7;
static unique_ptr<Index> make(int a, Data d) {
    switch (a) {
        case 0: return make_unique<Scan>(d);
        case 1: return make_unique<LibraryScan>(d);
        case 2: return make_unique<BKTree>(d);
        case 3: return make_unique<Trie>(d, true);
        case 4: return make_unique<Trie>(d, false);
        case 5: return make_unique<SymmetricDelete>(d, false);
        default: return make_unique<SymmetricDelete>(d, true);
    }
}
static double since(chrono::steady_clock::time_point t) {
    return chrono::duration<double, micro>(chrono::steady_clock::now() - t).count();
}

// Randomised check on a tiny alphabet, where ties and collisions are frequent.
static void selfTest() {
    mt19937 r(7);
    auto randomWord = [&] { Word w; int len = 1 + r() % 6; while (len--) w += U'a' + r() % 4; return w; };
    for (int t = 0; t < 200; t++) {
        vector<Word> w; unordered_map<Word, int> used;
        while (w.size() < 60) { Word s = randomWord(); if (used.emplace(s, 1).second) w.push_back(s); }
        vector<unique_ptr<Index>> v;
        for (int a = 0; a < METHODS; a++) v.push_back(make(a, {w, int(w.size())}));
        for (int q = 0; q < 100; q++) {
            Word s = randomWord();
            int gold = v[0]->run(s);
            for (int a = 1; a < METHODS; a++)
                if (v[a]->run(s) != gold) throw runtime_error(string("self-test failed: ") + NAMES[a]);
        }
    }
    cout << "Self-test passed: 20000 random queries, all methods agree\n";
}

int main(int argc, char** argv) {
    if (argc != 4) { cerr << "usage: benchmark <data_dir> <out_dir> <dictionary_size>\n"; return 1; }
    string data = argv[1], out = argv[2], line;
    for (int j = 0; j < 24; j++) dp[0][j] = j;
    selfTest();
    vector<Word> words, queries; vector<int> block, target; vector<string> edit;
    ifstream dict(data + "/words.txt"), in(data + "/queries.tsv");
    while (dict >> line) words.push_back(decode(line));
    int b, id; string e;
    while (in >> b >> e >> id >> line) { block.push_back(b); edit.push_back(e); target.push_back(id); queries.push_back(decode(line)); }
    for (auto* v : {&words, &queries})
        for (auto& w : *v) if (w.size() > 13) throw runtime_error("word too long");
    ofstream raw(out + "/raw_" + argv[3] + ".csv"), cases(out + "/cases_" + argv[3] + ".csv"), build(out + "/build_" + argv[3] + ".csv");
    raw << "n,block,method,rep,us\n"; cases << "n,block,edit,target,query,prediction,method,work\n";
    build << "n,method,rep,build_ms,bytes\n"; raw << setprecision(9);
    const int PER_BLOCK = 12, ROUNDS = 5, blocks = int(queries.size()) / PER_BLOCK;
    volatile long checksum = 0;
    for (int n : {stoi(argv[3])}) {
        if (n > int(words.size())) throw runtime_error("dictionary too small");
        Data d{words, n};
        vector<unique_ptr<Index>> v(METHODS);
        for (int a = 0; a < METHODS; a++)
            for (int r = 0; r < 5; r++) {
                v[a].reset();
                size_t before = liveBytes; auto t = chrono::steady_clock::now();
                v[a] = make(a, d);
                double ms = since(t) / 1000;
                build << n << ',' << NAMES[a] << ',' << r << ',' << ms << ',' << liveBytes - before << '\n';
            }
        for (size_t i = 0; i < queries.size(); i++) {
            int gold = v[0]->run(queries[i]);
            for (int a = 0; a < METHODS; a++) {
                if (v[a]->run(queries[i]) != gold) throw runtime_error("Top-1 disagreement");
                cases << n << ',' << block[i] << ',' << edit[i] << ',' << target[i] << ',' << i << ','
                      << gold << ',' << NAMES[a] << ',' << v[a]->work << '\n';
            }
        }
        cout << "n=" << n << " verified" << endl;
        for (int r = 0; r < ROUNDS; r++)
            for (int k = 0; k < blocks; k++)
                for (int j = 0; j < METHODS; j++) {
                    int a = (j + k + r) % METHODS;
                    auto batch = [&] { for (int i = k * PER_BLOCK; i < (k + 1) * PER_BLOCK; i++) checksum = checksum + v[a]->run(queries[i]); };
                    if (a >= 5) batch();                 // warm the cache for the hash index
                    long loops = 0; double us = 0; auto t = chrono::steady_clock::now();
                    do { batch(); ++loops; us = since(t); } while (us < 200);
                    raw << n << ',' << k << ',' << NAMES[a] << ',' << r << ',' << us / loops / PER_BLOCK << '\n';
                }
        cout << "n=" << n << " timed" << endl;
    }
}
