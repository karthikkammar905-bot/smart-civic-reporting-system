# Database (SQLite)

Created automatically by `database.init_db()`. Complaint IDs start at 101 (shown as CMP-101).

| Table | Important columns |
|---|---|
| users | id, name, email (unique), password_hash, phone, role (citizen/officer/admin), department, is_active, created_at |
| complaints | id, user_id, title, description, category, location, district, latitude, longitude, image, source (web/sms), language, priority, status, department, assigned_to, admin_remark, ai_category, ai_confidence, suspicion_score, suspicion_flags, duplicate_of, support_count, category_confirmed, feedback_rating, feedback_text, created_at, updated_at, resolved_at |
| status_log | complaint_id, status, note, changed_at (the timeline) |
| supporters | complaint_id, user_id (unique pair) - "I am affected too" |
| notifications | user_id, complaint_id, message, is_read, created_at |
| sms_log | phone, direction (in/out), body, complaint_id, created_at |

Relations: users 1-N complaints; complaints 1-N status_log; complaints N-N users through supporters; complaints.duplicate_of points to another complaint; complaints.assigned_to points to an officer.

Reset: delete `instance/civic_reports.db`, or run `python seed_demo.py --reset`.
