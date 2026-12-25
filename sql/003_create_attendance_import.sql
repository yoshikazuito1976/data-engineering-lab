CREATE TABLE IF NOT EXISTS raw.attendance_import (
    import_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    student_code TEXT NOT NULL,
    lecture_code TEXT NOT NULL,
    attendance_date TEXT NOT NULL,
    status TEXT NOT NULL,
    source_file TEXT NOT NULL,
    loaded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
