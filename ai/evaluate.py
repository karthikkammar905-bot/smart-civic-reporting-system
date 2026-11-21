"""Measure the category classifier on sentences that are NOT in the training data.

Run:  python -m ai.evaluate
"""
from collections import Counter

from .engine import CivicAI

HELD_OUT = [
    ("There is a big pothole in front of our house on Station Road", "Road Damage"),
    ("Bike riders are falling because of the damaged road near the circle", "Road Damage"),
    ("The tar on our street has come off and the road is full of holes", "Road Damage"),
    ("Road to our village is in very bad condition", "Road Damage"),
    ("Highway has a deep crater that can cause a major accident", "Road Damage"),
    ("Rubbish has been lying on our street for many days", "Garbage"),
    ("The municipal van has not picked up waste this week", "Garbage"),
    ("Trash dumped beside the lake and it smells terrible", "Garbage"),
    ("Bins at the market are full and waste is spilling out", "Garbage"),
    ("People are burning garbage near the houses", "Garbage"),
    ("The lamp on our street pole has stopped working", "Streetlight"),
    ("It is pitch dark on our lane at night because the lights are off", "Streetlight"),
    ("Street lamp is flickering and sometimes goes off", "Streetlight"),
    ("Wires are hanging from the electric pole near the park gate", "Streetlight"),
    ("Light bulb in the lamp post is broken", "Streetlight"),
    ("Water is leaking from the underground pipe near the temple", "Water Supply"),
    ("We have not received tap water for three days", "Water Supply"),
    ("Drinking water smells bad and looks muddy", "Water Supply"),
    ("The public tap is leaking and wasting water", "Water Supply"),
    ("Low water pressure in the taps of our apartment", "Water Supply"),
    ("Sewage is flowing on the road near the bus depot", "Drainage"),
    ("The gutter is choked and dirty water is standing in front of the shops", "Drainage"),
    ("A manhole is open on the main street", "Drainage"),
    ("Rain water is not draining and the drain is full of mud", "Drainage"),
    ("Mosquitoes are breeding in the blocked drain next to our house", "Drainage"),
    ("The bench and railing in the children's park are broken", "Public Infrastructure"),
    ("Roof of the bus shelter has fallen down", "Public Infrastructure"),
    ("Wall of the government school is cracked and damaged", "Public Infrastructure"),
    ("Community toilet doors are broken and unusable", "Public Infrastructure"),
    ("Public library building has a damaged roof", "Public Infrastructure"),
    ("Street dogs are attacking people in our area", "Other"),
    ("Loud speakers play music very late at night", "Other"),
    ("Shopkeepers have blocked the footpath with their goods", "Other"),
    ("A large tree has fallen across the road", "Other"),
    ("Illegal banners are put up all over the junction", "Other"),
    ("ರಸ್ತೆಯಲ್ಲಿ ಗುಂಡಿಗಳಿವೆ", "Road Damage"),
    ("ಕಸ ತೆಗೆಯುತ್ತಿಲ್ಲ", "Garbage"),
    ("ಬೀದಿ ದೀಪಗಳು ಉರಿಯುತ್ತಿಲ್ಲ", "Streetlight"),
    ("ನಲ್ಲಿಯಲ್ಲಿ ನೀರು ಬರುತ್ತಿಲ್ಲ", "Water Supply"),
    ("ಚರಂಡಿ ಕಟ್ಟಿಕೊಂಡಿದೆ", "Drainage"),
]


def evaluate(ai=None):
    ai = ai or CivicAI()
    correct = 0
    per = Counter()
    total = Counter()
    wrong = []
    for text, label in HELD_OUT:
        pred = ai.classify(text)["category"]
        total[label] += 1
        if pred == label:
            correct += 1
            per[label] += 1
        else:
            wrong.append((text, label, pred))
    return {"accuracy": correct / len(HELD_OUT), "correct": correct, "total": len(HELD_OUT),
            "per_class": {c: (per[c], total[c]) for c in total}, "wrong": wrong}


if __name__ == "__main__":
    result = evaluate()
    print(f"Category accuracy on {result['total']} unseen sentences: "
          f"{result['accuracy']:.0%} ({result['correct']}/{result['total']})")
    for cat, (ok, n) in result["per_class"].items():
        print(f"  {cat:<24}{ok}/{n}")
    for text, want, got in result["wrong"]:
        print(f"  MISS: {text!r} -> {got} (expected {want})")
