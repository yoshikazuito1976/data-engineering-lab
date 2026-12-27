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

CREATE TABLE IF NOT EXISTS core.attendance (
    student_code TEXT NOT NULL,
    lecture_code TEXT NOT NULL,
    attendance_date DATE NOT NULL,
    status TEXT NOT NULL
        CHECK (status IN ('present', 'absent')),

    PRIMARY KEY (student_code, lecture_code, attendance_date),

    FOREIGN KEY (student_code)
        REFERENCES core.students (student_code),

    FOREIGN KEY (lecture_code,attendance_date)
        REFERENCES core.lecture_sessions (lecture_code, attendance_date)
);


