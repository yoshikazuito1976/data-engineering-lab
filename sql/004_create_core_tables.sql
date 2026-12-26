CREATE TABLE IF NOT EXISTS core.students (
    student_code TEXT PRIMARY KEY,
    student_name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS core.lecture_sessions (
    lecture_code TEXT NOT NULL,
    attendance_date DATE NOT NULL,
    duration_minutes INTEGER NOT NULL
        CHECK (duration_minutes > 0),
    PRIMARY KEY (lecture_code, attendance_date)
);


