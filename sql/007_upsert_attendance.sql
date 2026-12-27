INSERT INTO core.attendance AS a
    (student_code, lecture_code, attendance_date, status)
SELECT DISTINCT
    student_code,
    lecture_code,
    attendance_date::DATE,
    status
FROM raw.attendance_import
WHERE source_file = 'attendance_day04.csv'
ON CONFLICT (student_code, lecture_code, attendance_date)
DO UPDATE SET
    status = EXCLUDED.status
WHERE a.status IS DISTINCT FROM EXCLUDED.status
RETURNING student_code, lecture_code, attendance_date, status;
