# Demo script (5 minutes)
1. Home page, switch to Kannada and dark mode.
2. Log in as citizen1, start a complaint, type a description: show live AI category, priority and routed department.
3. Submit with a photo and GPS; show confetti and CMP number.
4. Log in as citizen2, type a similar complaint: duplicate warning, click "I am affected too".
5. Admin: dashboard filters, change status, merge a duplicate, open Analytics and Map hotspots.
6. AI Lab: accuracy, playground, retrain.
7. SMS simulator: `REPORT Open manhole near school @ Station Road`.

# Likely questions
* **Which AI algorithm?** Naive Bayes for category and priority, TF-IDF cosine similarity for duplicates, rules for spam.
* **Why not deep learning?** Small data; Naive Bayes is fast, explainable and works with little data.
* **How accurate?** 92% on 40 self-written test sentences; improves with officer-confirmed data.
* **How are duplicates found?** Text similarity plus distance between GPS points.
* **How is data secured?** Hashed passwords, CSRF tokens, parameterised SQL, upload checks, role checks.
* **Is SMS real?** Simulated; a gateway can call `/api/sms/incoming`.
* **Future scope:** real SMS/WhatsApp, mobile app, image AI for photos, PostgreSQL, email alerts.
