# AI engine (`ai/`)

No external ML library: everything is plain Python, so it runs anywhere Flask runs and complaint text never leaves the server.

1. **Text cleaning** (`nlp.py`): lower case, stop words removed, simple stemming (potholes -> pothol), Kannada prefix features and word pairs. Kannada written in English letters is supported through training examples.
2. **Category** - Multinomial Naive Bayes over ~150 labelled examples (`training_data.py`). Output: category, confidence, runners-up, and the key words that drove the decision. Under 35% confidence the answer is "Other" (uncertain).
3. **Priority** - Safety keywords (accident, open manhole, live wire, school, hospital...) force High; otherwise Naive Bayes. 3 supporters raise Low to Medium, 6 raise Medium to High.
4. **Duplicates** - TF-IDF cosine similarity of text (55%) + place similarity (45%; GPS distance within 250 m or place-name overlap). Different category at the same spot is discounted x0.7. 55%+ "possible", 75%+ "likely" (auto-linked).
5. **Suspicious** - Points for too short, random letters, links, all capitals, no civic words, 4+ complaints in 10 minutes, repeating the same text. 50%+ is flagged for staff; nothing is blocked automatically.
6. **Learning** - Whenever staff save a complaint its category counts as reviewed. "Retrain" in AI Lab (and every start-up) adds these to the training set.

## Measuring quality
`python -m ai.evaluate` scores 40 unseen sentences (about 92%). It is a small test set written by the team, so treat it as indicative. To improve: add examples in `training_data.py`, or let officers confirm real complaints.
