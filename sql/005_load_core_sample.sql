INSERT INTO core.students
    (student_code, student_name)
VALUES
    ('S001', '学生A'),
    ('S002', '学生B');

INSERT INTO core.lecture_sessions
    (lecture_code, attendance_date, duration_minutes)
VALUES
    ('L001', DATE '2027-01-05', 90),
    ('L002', DATE '2027-01-05', 120);



INSERT INTO core.attendance
    (student_code, lecture_code, attendance_date, status)
SELECT DISTINCT
    student_code,
    lecture_code,
    attendance_date::DATE,
    status
FROM raw.attendance_import
WHERE source_file = 'attendance_day02.csv';
