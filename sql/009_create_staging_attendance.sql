CREATE TABLE IF NOT EXISTS staging.attendance_clean (
    import_id BIGINT PRIMARY KEY
        REFERENCES raw.attendance_import (import_id),
    student_code TEXT,
    lecture_code TEXT,
    attendance_date DATE,
    status TEXT CHECK (status IN ('present', 'absent')),
    decision TEXT NOT NULL
        CHECK (decision IN ('ready', 'duplicate', 'rejected')),
    reason TEXT,
    CHECK (
        (decision = 'ready' AND reason IS NULL
            AND student_code IS NOT NULL
            AND lecture_code IS NOT NULL
            AND attendance_date IS NOT NULL
            AND status IS NOT NULL)
        OR
        (decision IN ('duplicate', 'rejected') AND reason IS NOT NULL)
    )
);
