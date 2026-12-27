INSERT INTO core.lecture_sessions
    (lecture_code, attendance_date, duration_minutes)
VALUES ('L001', DATE '2027-01-06', 90)
ON CONFLICT (lecture_code, attendance_date)
DO NOTHING;
