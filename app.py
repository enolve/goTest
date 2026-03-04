import os
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory
from werkzeug.utils import secure_filename
from openpyxl import load_workbook
import db

app = Flask(__name__)
app.config["SECRET_KEY"] = "dev-secret"
app.config["UPLOAD_FOLDER"] = os.path.join(os.path.dirname(__file__), "uploads")
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)


db.init_db()


@app.route("/")
def index():
    exams = db.list_exams()
    students = db.list_students()
    return render_template("index.html", exams=exams, students=students)


@app.route("/exams")
def exams():
    items = db.list_exams()
    return render_template("exams.html", exams=items)


@app.route("/exams/<int:exam_id>")
def exam_detail(exam_id: int):
    subjects, rows = db.get_exam_scores_matrix(exam_id)
    rankings = db.get_exam_rankings(exam_id)
    ranks = {}
    for i, r in enumerate(rankings, start=1):
        ranks[r["student_no"]] = i
    return render_template("exam_detail.html", subjects=subjects, rows=rows, ranks=ranks)


@app.route("/students")
def students():
    items = db.list_students()
    return render_template("students.html", students=items)


@app.route("/students/<int:student_id>")
def student_detail(student_id: int):
    history = db.get_student_history(student_id)
    return render_template("student_detail.html", history=history)


@app.route("/compare", methods=["GET", "POST"])
def compare():
    exams = db.list_exams()
    topn = 10
    selected_a = None
    selected_b = None
    improved = []
    regressed = []
    if request.method == "POST":
        selected_a = int(request.form.get("exam_a"))
        selected_b = int(request.form.get("exam_b"))
        topn = int(request.form.get("topn", "10"))
        res = db.progress_between(selected_a, selected_b)
        improved = res[:topn]
        regressed = list(reversed(res))[:topn]
    else:
        latest = db.latest_two_exams()
        if len(latest) >= 2:
            selected_a = latest[1]["id"]
            selected_b = latest[0]["id"]
            res = db.progress_between(selected_a, selected_b)
            improved = res[:topn]
            regressed = list(reversed(res))[:topn]
    return render_template(
        "compare.html",
        exams=exams,
        exam_a=selected_a,
        exam_b=selected_b,
        topn=topn,
        improved=improved,
        regressed=regressed,
    )


@app.route("/import", methods=["GET", "POST"])
def import_data():
    if request.method == "POST":
        exam_name = request.form.get("exam_name", "").strip()
        exam_date = request.form.get("exam_date", "").strip()
        file = request.files.get("file")
        if not exam_name or not exam_date or not file:
            flash("请填写考试名称、日期并上传Excel文件")
            return redirect(request.url)
        try:
            datetime.fromisoformat(exam_date)
        except Exception:
            flash("考试日期需为YYYY-MM-DD格式")
            return redirect(request.url)
        filename = secure_filename(file.filename)
        if not filename:
            flash("无效的文件名")
            return redirect(request.url)
        path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
        file.save(path)
        try:
            cnt = import_excel(path, exam_name, exam_date)
            flash(f"导入成功，共处理{cnt}行")
            return redirect(url_for("exams"))
        except Exception as e:
            flash(f"导入失败: {e}")
            return redirect(request.url)
    return render_template("import.html")


def import_excel(path: str, exam_name: str, exam_date: str) -> int:
    eid = db.get_or_create_exam(exam_name, exam_date)
    wb = load_workbook(path)
    ws = wb.active
    headers = []
    for i, row in enumerate(ws.iter_rows(values_only=True), start=1):
        if i == 1:
            headers = [str(h).strip() if h is not None else "" for h in row]
            continue
        if all(v is None for v in row):
            continue
        rec = {headers[j]: row[j] if j < len(row) else None for j in range(len(headers))}
        student_no = str(rec.get("StudentNo") or rec.get("学号") or "").strip()
        name = str(rec.get("Name") or rec.get("姓名") or "").strip()
        class_name = str(rec.get("Class") or rec.get("班级") or "").strip()
        if not student_no or not name:
            continue
        sid = db.get_or_create_student(student_no, name, class_name)
        for h in headers:
            if h in ("StudentNo", "学号", "Name", "姓名", "Class", "班级"):
                continue
            if not h:
                continue
            val = rec.get(h)
            if val is None or str(val).strip() == "":
                continue
            try:
                score = float(val)
            except Exception:
                continue
            sub_id = db.get_or_create_subject(h.strip())
            db.upsert_score(sid, eid, sub_id, score)
    return ws.max_row - 1


@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
