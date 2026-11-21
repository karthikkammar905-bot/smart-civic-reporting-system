# Project modules

| # | Module | Files | What it does |
|---|---|---|---|
| 1 | Authentication | app.py (register, login, logout, forgot/reset password), mailer.py, templates/login.html, register.html, forgot_password.html, reset_password.html | Registration, password hashing (werkzeug), sessions, login rate limit (5 failures / 5 min), forgot password with a 6-digit email code (hashed, 10 min, 5 tries, 60 s cooldown), roles citizen/officer/admin, deactivated users blocked |
| 2 | Complaint submission | app.py `new_complaint`, templates/complaint_form.html, static/js/report.js | Title, description, category (or "Let AI decide"), place, district, GPS button, map pin, photo, voice dictation |
| 3 | AI assistant | ai/, app.py `/api/ai/analyze`, report.js | Live category, priority, duplicates and spam hints while the citizen types |
| 4 | Duplicate handling | services.create_complaint, app.py `support`, `merge_complaint` | Warns before filing, "I am affected too" adds support, admin merges, supporters get all updates |
| 5 | Tracking | templates/track.html, complaint_detail.html | Public tracking by ID, status stepper, timeline, photo, map |
| 6 | Notifications | services.notify_user, templates/notifications.html | In-app bell + simulated SMS for every status change |
| 7 | Officer/Admin dashboard | app.py `admin_panel`, templates/admin.html | Filters, search, pagination, flagged and duplicate badges, priority ordering |
| 8 | Complaint management | app.py `update_complaint` | Status, priority, category, department, assigned officer, remark; reviewed category feeds AI |
| 9 | Department routing | services.pick_officer, config.CATEGORY_DEPARTMENT | Category maps to department, officer with fewest open complaints is assigned |
| 10 | Map and hotspots | templates/map.html, static/js/map.js, services.hotspots | Leaflet map, coloured pins, 3+ open complaints in a ~500 m cell = hotspot |
| 11 | Analytics and reports | templates/admin_analytics.html, static/js/charts.js, services.analytics | 7 Chart.js charts, department statistics, CSV export |
| 12 | Feedback | app.py `feedback` | 1-5 stars + comment after Resolved, once |
| 13 | User management | templates/admin_users.html | Create officers/admins, change role/department, deactivate |
| 14 | SMS reporting | services.handle_sms, templates/sms_simulator.html | `REPORT <problem> @ <place>`, `STATUS <id>`, `HELP`; Twilio-style webhook |
| 15 | AI Lab | templates/admin_ai.html, ai/evaluate.py | Accuracy report, playground, retrain |
| 16 | Language and theme | i18n.py, base.html | English/Kannada, light/dark |
| 17 | Animations | static/css/style.css, main.js | Hero gradient, scroll reveal, count-up, animated bars/stepper, confetti on submit; respects "reduce motion" |

## Security measures
Password hashing, CSRF token on every POST, parameterised SQL only, Jinja auto-escaping, upload checks (extension + file signature, random file name, 5 MB), role checks on every staff route, officers limited to their department, login rate limit, POST-only logout.
