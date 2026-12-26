# ER図｜教育データ基盤

```mermaid
erDiagram
    STUDENTS ||--o{ ATTENDANCE : records
    LECTURE_SESSIONS ||--o{ ATTENDANCE : has

    STUDENTS {
        string student_code PK
        string student_name
    }

    LECTURE_SESSIONS {
        string lecture_code PK
        date attendance_date PK
        int duration_minutes
    }

    ATTENDANCE {
        string student_code PK,FK
        string lecture_code PK,FK
        date attendance_date PK,FK
        string status
    }
```

## 設計上の前提

- 学生コードは学生ごとに一意とする。
- 同一授業コードの授業は1日1回までとする。
- 学生1名・授業実施回1件につき、出席記録は最大1件とする。
- 同日に複数回実施する場合は、実施回番号やsession_idの導入を検討する。
