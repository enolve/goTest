import os
import sqlite3
from typing import List, Tuple, Dict, Any, Optional

DB_PATH = os.path.join(os.path.dirname(__file__), "grade.db")


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS students(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_no TEXT UNIQUE,
            name TEXT,
            class_name TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS subjects(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS exams(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            exam_date TEXT,
            UNIQUE(name, exam_date)
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS scores(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER,
            exam_id INTEGER,
            subject_id INTEGER,
            score REAL,
            UNIQUE(student_id, exam_id, subject_id)
        )
        """
    )
    conn.commit()
    conn.close()


def get_or_create_student(student_no: str, name: str, class_name: str) -> int:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "SELECT id FROM students WHERE student_no=?",
        (student_no,),
    )
    row = cur.fetchone()
    if row:
        cur.execute(
            "UPDATE students SET name=?, class_name=? WHERE id=?",
            (name, class_name, row["id"]),
        )
        conn.commit()
        conn.close()
        return row["id"]
    cur.execute(
        "INSERT INTO students(student_no, name, class_name) VALUES(?,?,?)",
        (student_no, name, class_name),
    )
    conn.commit()
    sid = cur.lastrowid
    conn.close()
    return sid


def get_or_create_subject(name: str) -> int:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT id FROM subjects WHERE name=?", (name,))
    row = cur.fetchone()
    if row:
        conn.close()
        return row["id"]
    cur.execute("INSERT INTO subjects(name) VALUES(?)", (name,))
    conn.commit()
    sid = cur.lastrowid
    conn.close()
    return sid


def get_or_create_exam(name: str, exam_date: str) -> int:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "SELECT id FROM exams WHERE name=? AND exam_date=?",
        (name, exam_date),
    )
    row = cur.fetchone()
    if row:
        conn.close()
        return row["id"]
    cur.execute(
        "INSERT INTO exams(name, exam_date) VALUES(?,?)",
        (name, exam_date),
    )
    conn.commit()
    eid = cur.lastrowid
    conn.close()
    return eid


def upsert_score(student_id: int, exam_id: int, subject_id: int, score: float):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "SELECT id FROM scores WHERE student_id=? AND exam_id=? AND subject_id=?",
        (student_id, exam_id, subject_id),
    )
    row = cur.fetchone()
    if row:
        cur.execute(
            "UPDATE scores SET score=? WHERE id=?",
            (score, row["id"]),
        )
    else:
        cur.execute(
            "INSERT INTO scores(student_id, exam_id, subject_id, score) VALUES(?,?,?,?)",
            (student_id, exam_id, subject_id, score),
        )
    conn.commit()
    conn.close()


def list_exams() -> List[sqlite3.Row]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT id, name, exam_date FROM exams ORDER BY exam_date DESC, id DESC")
    rows = cur.fetchall()
    conn.close()
    return rows


def list_students() -> List[sqlite3.Row]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT id, student_no, name, class_name FROM students ORDER BY class_name, student_no")
    rows = cur.fetchall()
    conn.close()
    return rows


def get_exam_subjects(exam_id: int) -> List[sqlite3.Row]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT DISTINCT subjects.id, subjects.name
        FROM scores
        JOIN subjects ON scores.subject_id = subjects.id
        WHERE scores.exam_id=?
        ORDER BY subjects.name
        """,
        (exam_id,),
    )
    rows = cur.fetchall()
    conn.close()
    return rows


def get_exam_rankings(exam_id: int) -> List[Dict[str, Any]]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT s.id as student_id, s.student_no, s.name, s.class_name, SUM(sc.score) as total
        FROM scores sc
        JOIN students s ON sc.student_id = s.id
        WHERE sc.exam_id=?
        GROUP BY sc.student_id
        ORDER BY total DESC, s.student_no
        """,
        (exam_id,),
    )
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_exam_scores_matrix(exam_id: int) -> Tuple[List[str], List[Dict[str, Any]]]:
    subjects = get_exam_subjects(exam_id)
    subject_names = [r["name"] for r in subjects]
    subject_id_map = {r["id"]: r["name"] for r in subjects}
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT s.id as student_id, s.student_no, s.name, s.class_name, sub.id as subject_id, sub.name as subject_name, sc.score
        FROM scores sc
        JOIN students s ON sc.student_id = s.id
        JOIN subjects sub ON sc.subject_id = sub.id
        WHERE sc.exam_id=?
        ORDER BY s.class_name, s.student_no
        """,
        (exam_id,),
    )
    data: Dict[int, Dict[str, Any]] = {}
    for r in cur.fetchall():
        sid = r["student_id"]
        if sid not in data:
            data[sid] = {
                "student_no": r["student_no"],
                "name": r["name"],
                "class_name": r["class_name"],
                "scores": {name: None for name in subject_names},
            }
        data[sid]["scores"][r["subject_name"]] = r["score"]
    rows: List[Dict[str, Any]] = []
    for v in data.values():
        total = sum(x for x in v["scores"].values() if isinstance(x, (int, float)))
        v["total"] = total
        rows.append(v)
    rows.sort(key=lambda x: (-x["total"], x["student_no"]))
    conn.close()
    return subject_names, rows


def get_student_history(student_id: int) -> List[Dict[str, Any]]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT e.id as exam_id, e.name as exam_name, e.exam_date, SUM(sc.score) as total
        FROM scores sc
        JOIN exams e ON sc.exam_id = e.id
        WHERE sc.student_id=?
        GROUP BY sc.exam_id
        ORDER BY e.exam_date, e.id
        """,
        (student_id,),
    )
    totals = [dict(r) for r in cur.fetchall()]
    cur.execute(
        """
        SELECT e.id as exam_id, sub.name as subject_name, sc.score
        FROM scores sc
        JOIN exams e ON sc.exam_id = e.id
        JOIN subjects sub ON sc.subject_id = sub.id
        WHERE sc.student_id=?
        ORDER BY e.exam_date, e.id, sub.name
        """,
        (student_id,),
    )
    rows = cur.fetchall()
    detail: Dict[int, Dict[str, float]] = {}
    for r in rows:
        eid = r["exam_id"]
        if eid not in detail:
            detail[eid] = {}
        detail[eid][r["subject_name"]] = r["score"]
    for t in totals:
        t["subjects"] = detail.get(t["exam_id"], {})
    conn.close()
    return totals


def latest_two_exams() -> List[sqlite3.Row]:
    exams = list_exams()
    return exams[:2]


def exam_total_map(exam_id: int) -> Dict[int, float]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT student_id, SUM(score) as total
        FROM scores
        WHERE exam_id=?
        GROUP BY student_id
        """,
        (exam_id,),
    )
    m = {r["student_id"]: r["total"] for r in cur.fetchall()}
    conn.close()
    return m


def progress_between(exam_a: int, exam_b: int) -> List[Dict[str, Any]]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, student_no, name, class_name FROM students"
    )
    students = cur.fetchall()
    conn.close()
    a = exam_total_map(exam_a)
    b = exam_total_map(exam_b)
    res: List[Dict[str, Any]] = []
    for s in students:
        ta = a.get(s["id"])
        tb = b.get(s["id"])
        if ta is None or tb is None:
            continue
        res.append(
            {
                "student_id": s["id"],
                "student_no": s["student_no"],
                "name": s["name"],
                "class_name": s["class_name"],
                "delta": tb - ta,
                "from_total": ta,
                "to_total": tb,
            }
        )
    res.sort(key=lambda x: x["delta"], reverse=True)
    return res
