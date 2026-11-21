"""Small, dependency-free NLP toolkit (pure Python).

* tokenize()  - lower-casing, stop-word removal, light English stemming, Kannada support
* NaiveBayes  - multinomial Naive Bayes text classifier (category / priority)
* Tfidf       - TF-IDF vectoriser with cosine similarity (duplicate detection)
"""
import math
import re
import unicodedata
from collections import Counter

SPLIT_RE = re.compile(r"[\s.,;:!?()\[\]{}\"'`/\\|<>@#$%^&*+=~_\-–—…]+")

STOPWORDS = set("""
a an the is are was were be been being am of in on at to for from by with and or but
this that these those it its there here i we you they he she my our your their me us
them has have had do does did very so too just also please kindly sir madam regards
near around since last more than then when while as if into onto about again still
""".split())


def stem(word):
    """Very light English stemmer: potholes->pothol, leaking->leak, damaged->damag."""
    if len(word) > 3:
        for suffix in ("ing", "ed", "s"):
            if word.endswith(suffix) and len(word) - len(suffix) >= 3:
                word = word[: -len(suffix)]
                break
    if len(word) > 4 and word.endswith("e"):
        word = word[:-1]
    return word


def normalise(text):
    text = unicodedata.normalize("NFC", text or "").lower()
    return text.replace("‌", "").replace("‍", "")


def tokenize(text, prefixes=False):
    """Return base tokens. With prefixes=True, Kannada words also yield prefix
    features ("pre:<first 2-4 letters>") so word endings (cases) do not hide the root."""
    tokens = []
    for raw in SPLIT_RE.split(normalise(text)):
        if not raw or raw.isdigit() or raw in STOPWORDS:
            continue
        if raw.isascii():
            if len(raw) >= 2:
                tokens.append(stem(raw))
        else:
            tokens.append(raw)
            if prefixes:
                for k in (2, 3, 4):
                    if len(raw) >= k:
                        tokens.append("pre:" + raw[:k])
    return tokens


def stem_map(text):
    """Map each English stem back to the word the user actually typed (for display)."""
    out = {}
    for raw in SPLIT_RE.split(normalise(text)):
        if raw and raw.isascii() and len(raw) >= 2 and raw not in STOPWORDS and not raw.isdigit():
            out.setdefault(stem(raw), raw)
    return out


def features(text):
    """Unigrams + bigrams (+ Kannada prefix features) used by the classifier."""
    base = tokenize(text, prefixes=True)
    words = [t for t in base if not t.startswith("pre:")]
    return base + [a + "_" + b for a, b in zip(words, words[1:])]


class NaiveBayes:
    """Multinomial Naive Bayes with Laplace smoothing."""

    def __init__(self, alpha=0.5):
        self.alpha = alpha
        self.classes = []

    def fit(self, docs, labels):
        self.classes = sorted(set(labels))
        self.class_count = Counter(labels)
        self.token_count = {c: Counter() for c in self.classes}
        self.total = {c: 0 for c in self.classes}
        self.vocab = set()
        for doc, label in zip(docs, labels):
            feats = features(doc)
            self.token_count[label].update(feats)
            self.total[label] += len(feats)
            self.vocab.update(feats)
        self.n = len(labels)
        return self

    def _loglik(self, label, feat):
        denom = self.total[label] + self.alpha * len(self.vocab)
        return math.log((self.token_count[label][feat] + self.alpha) / denom)

    def predict_proba(self, text):
        """Return ({class: probability}, number_of_known_features)."""
        feats = [f for f in features(text) if f in self.vocab]
        if not feats:
            return {c: self.class_count[c] / self.n for c in self.classes}, 0
        scores = {}
        for c in self.classes:
            scores[c] = math.log(self.class_count[c] / self.n) + sum(
                self._loglik(c, f) for f in feats)
        # temperature scaling: long texts would otherwise always give ~100% confidence
        temp = max(1.0, len(feats) / 4.0)
        top = max(scores.values())
        exps = {c: math.exp((s - top) / temp) for c, s in scores.items()}
        total = sum(exps.values())
        return {c: v / total for c, v in exps.items()}, len(feats)

    def explain(self, text, label, k=4):
        """Words that pushed the prediction towards `label` (for explainability)."""
        others = [c for c in self.classes if c != label]
        gains = {}
        for f in set(features(text)):
            if f not in self.vocab or f.startswith("pre:") or "_" in f:
                continue
            other_avg = sum(self._loglik(c, f) for c in others) / max(1, len(others))
            gains[f] = self._loglik(label, f) - other_avg
        ranked = sorted(gains.items(), key=lambda kv: kv[1], reverse=True)
        return [w for w, g in ranked[:k] if g > 0.3]


class Tfidf:
    """TF-IDF vectoriser. IDF comes from a reference corpus; unseen words get the
    maximum IDF, so rare words such as place names weigh more in similarity."""

    def fit(self, docs):
        df = Counter()
        for d in docs:
            df.update(set(tokenize(d, prefixes=True)))
        n = len(docs)
        self.idf = {t: math.log((1 + n) / (1 + c)) + 1 for t, c in df.items()}
        self.default_idf = math.log(1 + n) + 1
        return self

    def vector(self, text):
        tf = Counter(tokenize(text, prefixes=True))
        vec = {t: (1 + math.log(c)) * self.idf.get(t, self.default_idf) for t, c in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {t: v / norm for t, v in vec.items()}


def cosine(a, b):
    if len(a) > len(b):
        a, b = b, a
    return sum(v * b.get(t, 0.0) for t, v in a.items())
