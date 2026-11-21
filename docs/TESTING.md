# Testing

`python -m unittest discover -s tests -v` (36 tests, about 6 seconds, temporary database).

Covers: password reset (code, expiry, lock after 5 tries, no reuse, cooldown); AI accuracy and rules, Kannada text, duplicate scoring, spam flags; register/login; complaint creation and auto-routing; CSRF rejection; upload header check; access control (citizen, officer, admin); rate limiting; support and notifications; merge; status updates + SMS log; feedback rules; user management; SMS commands and webhook; CSV export; Kannada pages; all pages return 200.

Not automated (check by hand): Leaflet map and Chart.js charts (need internet), GPS button, voice dictation, animations.

Manual checklist: register -> report pothole with photo -> see AI suggestion -> report same pothole from a second account -> duplicate warning -> support -> admin sets In Progress -> bell shows update -> Resolved -> rate.
