from datetime import date
import unicodedata

import pandas as pd


KEY = ["student_code", "lecture_code", "attendance_date"]

# 業務側で同一と確認済みの別名だけを登録する
STUDENT_ALIASES = {"S-002": "S002"}
LECTURE_ALIASES = {"L-001": "L001"}
STATUS_MAP = {
    "present": "present",
    "absent": "absent",
    "出席": "present",
    "欠席": "absent",
}


def normalize(value):
    # rawは文字列をNOT NULLで保持する
    return unicodedata.normalize("NFKC", value).strip()


def normalize_code(value, aliases):
    code = normalize(value).upper()
    return aliases.get(code, code)


def parse_date(value):
    candidate = normalize(value).replace("/", "-")
    try:
        parsed = date.fromisoformat(candidate)
    except ValueError:
        return None
    # YYYY-MM-DDのみを正規形として許容
    return parsed if parsed.isoformat() == candidate else None


def clean_rows(raw, student_codes, session_keys):
    records = []

    # rawをimport_id順に処理して重複時の採用順を明確にする
    for row in raw.sort_values("import_id").itertuples(index=False):
        student = normalize_code(row.student_code, STUDENT_ALIASES)
        lecture = normalize_code(row.lecture_code, LECTURE_ALIASES)
        day = parse_date(row.attendance_date)
        status = STATUS_MAP.get(normalize(row.status).lower())

        # 最初に検出した不採用理由を記録する
        reason = None
        if not student or not lecture:
            reason = "missing_code"
        elif day is None:
            reason = "invalid_date"
        elif status is None:
            reason = "unknown_status"
        elif student not in student_codes:
            reason = "unknown_student"
        elif (lecture, day) not in session_keys:
            reason = "unknown_session"

        records.append({
            "import_id": row.import_id,
            "student_code": student or None,
            "lecture_code": lecture or None,
            "attendance_date": day,
            "status": status,
            "decision": "rejected" if reason else "ready",
            "reason": reason,
        })

    stage = pd.DataFrame(records)

    # 行単位の検証に合格した候補だけを業務キー別に比較する
    candidates = stage.loc[stage["decision"].eq("ready")]
    for _, group in candidates.groupby(KEY, sort=False):
        if group["status"].nunique() > 1:
            # 同じキーで出席・欠席が競合する場合、全候補を保留
            stage.loc[group.index, "decision"] = "rejected"
            stage.loc[group.index, "reason"] = "conflicting_status"
        elif len(group) > 1:
            # 同じ事実は最初の1件だけを採用する
            duplicates = group.index[1:]
            stage.loc[duplicates, "decision"] = "duplicate"
            stage.loc[duplicates, "reason"] = "duplicate_same_fact"

    return stage
