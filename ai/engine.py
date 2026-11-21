"""CivicAI: the AI features of the system, built on ai/nlp.py.

1. Category classification  - TF-IDF-style Naive Bayes over the complaint text
2. Priority classification  - Naive Bayes + keyword safety rules (High-risk words always win)
3. Duplicate detection      - TF-IDF cosine similarity of the text + GPS / place similarity
4. Suspicious complaints    - rule-based anomaly scoring (spam, gibberish, flooding, repeats)
5. Language detection       - Kannada script vs English
"""
import math
import re

import config
from . import training_data
from .nlp import NaiveBayes, Tfidf, cosine, normalise, stem_map, tokenize

KANNADA_RE = re.compile(r"[ಀ-೿]")


def _norm_words(words):
    return [normalise(w) for w in words]


PRIORITY_RULES = {
    "High": _norm_words([
        "accident", "danger", "dangerous", "emergency", "fire", "electric shock", "shock",
        "live wire", "exposed wire", "sparking", "flood", "open manhole", "manhole cover missing",
        "injury", "injured", "urgent", "hospital", "collapse", "collapsed", "sinkhole",
        "school", "children", "disease", "outbreak", "contaminated", "burst", "fallen tree",
        "ಅಪಘಾತ", "ಅಪಾಯ", "ತುರ್ತು", "ಬೆಂಕಿ", "ವಿದ್ಯುತ್ ತಂತಿ", "ಕುಸಿದಿ", "ಕಲುಷಿತ"]),
    "Medium": _norm_words([
        "leak", "overflow", "blocked", "choked", "broken", "damaged", "not working", "no light",
        "stink", "smell", "mosquito", "stagnant", "pothole", "not collected", "no water",
        "ಸೋರು", "ಹಾಳಾ", "ಕಟ್ಟಿಕೊಂ", "ದುರ್ವಾಸನೆ"]),
}

SPAM_RE = re.compile(r"(https?://|www\.|\.com\b|\bwhatsapp\b|\bcall me\b|\bclick here\b)", re.I)
REPEAT_RE = re.compile(r"([a-z0-9!?.])\1{4,}", re.I)


def haversine_m(lat1, lng1, lat2, lng2):
    """Distance in metres between two GPS points."""
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def detect_language(text):
    return "kn" if KANNADA_RE.search(text or "") else "en"


class CivicAI:
    def __init__(self, extra_examples=None):
        self.train(extra_examples)

    # ------------------------------------------------------------ training
    def train(self, extra_examples=None):
        """extra_examples: [(category, text)] confirmed by staff, added to the seed data."""
        extra = list(extra_examples or [])
        seed = training_data.EXAMPLES
        texts = [t for _, _, t in seed]
        self.cat_model = NaiveBayes().fit(texts + [t for _, t in extra],
                                          [c for c, _, _ in seed] + [c for c, _ in extra])
        self.pri_model = NaiveBayes().fit(texts, [p for _, p, _ in seed])
        self.tfidf = Tfidf().fit(texts + [t for _, t in extra])
        self.seed_count = len(seed)
        self.extra_count = len(extra)

    def info(self):
        counts = {}
        for c in self.cat_model.classes:
            counts[c] = self.cat_model.class_count[c]
        return {"seed": self.seed_count, "learned": self.extra_count,
                "vocabulary": len(self.cat_model.vocab), "per_category": counts}

    # --------------------------------------------------------- 1. category
    def classify(self, text):
        probs, known = self.cat_model.predict_proba(text)
        ranked = sorted(probs.items(), key=lambda kv: kv[1], reverse=True)
        best, conf = ranked[0]
        uncertain = known == 0 or conf < config.MIN_CATEGORY_CONFIDENCE
        category = "Other" if uncertain else best
        shown = stem_map(text)
        return {
            "category": category,
            "confidence": round(conf, 3) if known else 0.0,
            "uncertain": uncertain,
            "top": [{"category": c, "p": round(p, 3)} for c, p in ranked[:3]],
            "keywords": [shown.get(w, w) for w in self.cat_model.explain(text, best)] if known else [],
            "department": config.CATEGORY_DEPARTMENT[category],
            "known_words": known,
        }

    # --------------------------------------------------------- 2. priority
    def priority(self, text, support_count=0):
        low = normalise(text)
        matched = {lvl: [w for w in words if w in low] for lvl, words in PRIORITY_RULES.items()}
        probs, known = self.pri_model.predict_proba(text)
        label = max(probs, key=probs.get) if known else "Low"
        conf = probs[label] if known else 0.0
        if matched["High"]:
            level = "High"
        elif label == "High" and conf >= 0.6:
            level = "High"
        elif matched["Medium"] or label == "Medium":
            level = "Medium"
        else:
            level = "Low"
        # many citizens affected -> raise one level
        if support_count >= 6 and level == "Medium":
            level = "High"
        elif support_count >= 3 and level == "Low":
            level = "Medium"
        return {"priority": level, "model_label": label, "confidence": round(conf, 3),
                "matched": (matched["High"] or matched["Medium"])[:5]}

    # ------------------------------------------------------- 3. duplicates
    @staticmethod
    def _place_similarity(a_lat, a_lng, a_loc, b_lat, b_lng, b_loc):
        if None not in (a_lat, a_lng, b_lat, b_lng):
            dist = haversine_m(a_lat, a_lng, b_lat, b_lng)
            return max(0.0, 1.0 - dist / 250.0), dist
        ta, tb = set(tokenize(a_loc or "")), set(tokenize(b_loc or ""))
        if ta and tb:
            return len(ta & tb) / len(ta | tb), None
        return 0.0, None

    def duplicates(self, title, description, location, lat, lng, category, candidates,
                   limit=3, exclude_id=None):
        """candidates: rows with id,title,description,location,latitude,longitude,category,status."""
        va = self.tfidf.vector(f"{title} {description} {location}")
        found = []
        for c in candidates:
            if exclude_id is not None and c["id"] == exclude_id:
                continue
            vb = self.tfidf.vector(f"{c['title']} {c['description']} {c['location']}")
            text_sim = cosine(va, vb)
            place, dist = self._place_similarity(lat, lng, location, c["latitude"],
                                                 c["longitude"], c["location"])
            score = 0.55 * text_sim + 0.45 * place
            if c["category"] == category:
                if place >= 0.5:
                    score += 0.15
            else:
                score *= 0.7  # a different kind of problem at the same spot is not a duplicate
            score = min(1.0, score)
            if score >= config.DUPLICATE_POSSIBLE:
                found.append({
                    "id": c["id"], "title": c["title"], "location": c["location"],
                    "status": c["status"], "score": round(score, 2),
                    "text_similarity": round(text_sim, 2), "place_similarity": round(place, 2),
                    "distance_m": None if dist is None else int(dist),
                    "level": "likely" if score >= config.DUPLICATE_LIKELY else "possible"})
        found.sort(key=lambda d: d["score"], reverse=True)
        return found[:limit]

    # ------------------------------------------------------- 4. suspicion
    def suspicion(self, title, description, recent_count=0, repeats_own=False):
        text = f"{title} {description}".strip()
        flags = []

        def flag(code, label, weight):
            flags.append({"code": code, "label": label, "weight": weight})

        words = text.split()
        if len(description.strip()) < 15 or len(words) < 4:
            flag("too_short", "Description is too short to act on", 0.35)
        latin = [w for w in re.findall(r"[A-Za-z]+", text)]
        if REPEAT_RE.search(text) or any(len(w) >= 5 and not re.search(r"[aeiouy]", w, re.I)
                                         for w in latin):
            flag("gibberish", "Looks like random or repeated characters", 0.4)
        if SPAM_RE.search(text):
            flag("spam_link", "Contains a link or promotional text", 0.4)
        letters = [ch for ch in text if ch.isalpha() and ch.isascii()]
        if len(letters) > 12 and sum(ch.isupper() for ch in letters) / len(letters) > 0.8:
            flag("shouting", "Written entirely in capital letters", 0.1)
        if len(words) >= 3 and self.cat_model.predict_proba(text)[1] == 0:
            flag("no_civic_words", "No civic-issue words recognised", 0.3)
        if recent_count >= 4:
            flag("flooding", "Many complaints from this user in a few minutes", 0.4)
        if repeats_own:
            flag("repeat", "Same text already submitted by this user", 0.5)
        score = round(min(1.0, sum(f["weight"] for f in flags)), 2)
        return {"score": score, "flags": flags, "suspicious": score >= config.SUSPICIOUS_AT}

    # ------------------------------------------------------------ combined
    def analyze(self, title, description, location="", lat=None, lng=None, candidates=(),
                recent_count=0, repeats_own=False):
        text = f"{title}. {description}"
        cat = self.classify(text)
        pri = self.priority(text)
        return {
            "category": cat,
            "priority": pri,
            "language": detect_language(text),
            "suspicion": self.suspicion(title, description, recent_count, repeats_own),
            "duplicates": self.duplicates(title, description, location, lat, lng,
                                          cat["category"], candidates),
        }

    def is_repeat(self, title, description, previous_texts, threshold=0.9):
        va = self.tfidf.vector(f"{title} {description}")
        return any(cosine(va, self.tfidf.vector(t)) >= threshold for t in previous_texts)
