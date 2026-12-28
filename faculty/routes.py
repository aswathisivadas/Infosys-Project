"""Faculty roster and monitoring views."""

from flask import Blueprint, jsonify, request, session, render_template, redirect, url_for

from database import SessionLocal
from faculty.monitoring import build_monitoring_projects
from models import FacultyNote, FacultyStudent, MentoringMessage, ProjectIdea, User

faculty_bp = Blueprint("faculty", __name__)


@faculty_bp.route("/faculty/profile", methods=["GET", "POST"])
def edit_profile():
    db = SessionLocal()
    try:
        faculty = _faculty(db)
        if not faculty:
            return redirect("/")
        errors = {}
        fields = ("name", "department", "institution", "degree")
        values = {field: getattr(faculty, field) or "" for field in fields}
        if request.method == "POST":
            values = {field: request.form.get(field, "").strip() for field in fields}
            for field, value in values.items():
                if len(value) > 120 or (field == "name" and not value):
                    errors[field] = "Enter a name of up to 120 characters." if field == "name" else "Use up to 120 characters."
            if not errors:
                for field, value in values.items():
                    setattr(faculty, field, value)
                db.commit()
                return redirect(url_for("faculty.edit_profile", saved="1"))
        return render_template("faculty_profile.html", values=values, errors=errors,
                               email=faculty.email, saved=request.args.get("saved") == "1")
    finally:
        db.close()


def _faculty(db):
    user = db.query(User).filter_by(id=session.get("user_id")).first()
    return user if user and user.role == "faculty" else None


def _student_profile(student):
    return {
        "id": student.id, "name": student.name, "department": student.department or "",
        "degree": student.degree or "", "semester": student.semester or "",
        "institution": student.institution or "", "roll_number": student.roll_number or "",
        "skills": student.skills, "interests": student.interests,
        "achievements": student.achievements or "", "skill_report": student.skill_report,
    }


def _in_roster(db, faculty_id, student_id):
    return db.query(FacultyStudent).filter_by(
        faculty_id=faculty_id, student_id=student_id
    ).first()


@faculty_bp.route("/api/faculty/overview")
def overview():
    db = SessionLocal()
    try:
        faculty = _faculty(db)
        if not faculty:
            return jsonify(success=False, error="Faculty account required."), 403
        students = db.query(User).join(
            FacultyStudent, FacultyStudent.student_id == User.id
        ).filter(FacultyStudent.faculty_id == faculty.id, User.role == "student").order_by(User.name).all()
        ids = [student.id for student in students]
        projects = db.query(ProjectIdea).filter(ProjectIdea.user_id.in_(ids)).order_by(
            ProjectIdea.created_at.desc()
        ).all() if ids else []
        notes = db.query(FacultyNote).filter_by(faculty_id=faculty.id).order_by(
            FacultyNote.created_at.desc(), FacultyNote.id.desc()
        ).all()
        notes_by_student = {}
        for note in notes:
            notes_by_student.setdefault(note.student_id, []).append({
                "id": note.id, "note": note.note, "created_at": note.created_at.isoformat()
            })
        profiles = []
        for student in students:
            profile = _student_profile(student)
            profile["notes"] = notes_by_student.get(student.id, [])
            profile["unread_requests"] = db.query(MentoringMessage).filter_by(
                faculty_id=faculty.id, student_id=student.id, sender_role="student", read_at=None
            ).count()
            profiles.append(profile)
        monitoring = build_monitoring_projects(db, projects)
        for item, project in zip(monitoring, projects):
            item["student_id"] = project.user_id
        avg_feas = round(sum((p.feasibility_score or 0) for p in projects) / len(projects), 1) if projects else 0
        completion_vals = [m["completion_percentage"] for m in monitoring if m.get("completion_percentage") is not None]
        avg_completion = round(sum(completion_vals) / len(completion_vals), 1) if completion_vals else 0

        health_counts = {"On track": 0, "Needs attention": 0, "At risk": 0, "No tracking": 0}
        risk_counts = {"Low": 0, "Medium": 0, "High": 0, "Critical": 0, "Unassessed": 0}
        domain_counts = {}
        stage_counts = {
            "Feasibility": 0, "Scope": 0, "Tech Stack": 0,
            "Timeline": 0, "Risk": 0, "Tracking": 0,
        }
        student_names = {s.id: s.name for s in students}
        project_bars = []
        for item, project in zip(monitoring, projects):
            h = item.get("health") or "No tracking"
            health_counts[h] = health_counts.get(h, 0) + 1
            rl = str(item.get("risk_level") or "").strip().title()
            if rl in ("Low", "Medium", "High", "Critical"):
                risk_counts[rl] += 1
            else:
                risk_counts["Unassessed"] += 1
            dom = project.domain or "General"
            domain_counts[dom] = domain_counts.get(dom, 0) + 1
            if project.feasibility_score is not None:
                stage_counts["Feasibility"] += 1
            if project.scope:
                stage_counts["Scope"] += 1
            if project.technology_stack_report:
                stage_counts["Tech Stack"] += 1
            if project.timeline:
                stage_counts["Timeline"] += 1
            if rl in ("Low", "Medium", "High", "Critical"):
                stage_counts["Risk"] += 1
            if item.get("task_counts", {}).get("total", 0) > 0:
                stage_counts["Tracking"] += 1
            project_bars.append({
                "project_id": project.id,
                "title": project.title,
                "student_name": student_names.get(project.user_id, "Student"),
                "feasibility": project.feasibility_score or 0,
                "completion": item.get("completion_percentage") or 0,
                "health": h,
            })

        metrics = {
            "total_students": len(profiles),
            "total_projects": len(projects),
            "average_feasibility": avg_feas,
            "average_completion": avg_completion,
        }
        analytics = {
            "health_counts": health_counts,
            "risk_counts": risk_counts,
            "domain_counts": domain_counts,
            "stage_counts": stage_counts,
            "project_bars": project_bars[:8],
            "average_completion": avg_completion,
            "average_feasibility": avg_feas,
        }
        return jsonify(
            success=True,
            students=profiles,
            monitoring_projects=monitoring,
            metrics=metrics,
            analytics=analytics,
        )
    finally:
        db.close()


@faculty_bp.route("/api/faculty/student-directory")
def directory():
    db = SessionLocal()
    try:
        faculty = _faculty(db)
        if not faculty:
            return jsonify(success=False, error="Faculty account required."), 403
        enrolled = {row.student_id for row in db.query(FacultyStudent).filter_by(faculty_id=faculty.id)}
        students = db.query(User).filter_by(role="student").order_by(User.name).all()
        return jsonify(success=True, students=[{
            "id": student.id, "name": student.name, "department": student.department or "",
            "roll_number": student.roll_number or ""
        } for student in students if student.id not in enrolled])
    finally:
        db.close()


@faculty_bp.route("/api/faculty/students/<int:student_id>", methods=["POST", "DELETE"])
def roster_student(student_id):
    db = SessionLocal()
    try:
        faculty = _faculty(db)
        if not faculty:
            return jsonify(success=False, error="Faculty account required."), 403
        student = db.query(User).filter_by(id=student_id, role="student").first()
        if not student:
            return jsonify(success=False, error="Student not found."), 404
        membership = _in_roster(db, faculty.id, student_id)
        if request.method == "POST":
            return jsonify(success=False, error="Use Supervision to send a request."), 400
        if membership:
            db.delete(membership)
        db.commit()
        return jsonify(success=True)
    finally:
        db.close()


@faculty_bp.route("/api/faculty/students/<int:student_id>/notes", methods=["POST"])
def add_note(student_id):
    db = SessionLocal()
    try:
        faculty = _faculty(db)
        if not faculty:
            return jsonify(success=False, error="Faculty account required."), 403
        if not _in_roster(db, faculty.id, student_id):
            return jsonify(success=False, error="Student is not in your roster."), 404
        note = str((request.get_json(silent=True) or {}).get("note") or "").strip()
        if not note or len(note) > 4000:
            return jsonify(success=False, error="Enter a note of up to 4,000 characters."), 400
        db.add(FacultyNote(faculty_id=faculty.id, student_id=student_id, note=note))
        db.commit()
        return jsonify(success=True)
    finally:
        db.close()


@faculty_bp.route("/api/faculty/chat/history", methods=["GET"])
def faculty_chat_history():
    from models import FacultyChatMessage

    db = SessionLocal()
    try:
        faculty = _faculty(db)
        if not faculty:
            return jsonify(success=False, error="Faculty account required."), 403
        messages = (
            db.query(FacultyChatMessage)
            .filter_by(faculty_id=faculty.id)
            .order_by(FacultyChatMessage.id.asc())
            .limit(100)
            .all()
        )
        prompt_tokens = 0
        response_tokens = 0
        total_tokens = 0
        models = []
        history = []
        for m in messages:
            usage = m.token_usage if m.role == "assistant" else {}
            if usage:
                prompt_tokens += int(usage.get("prompt_tokens", 0) or 0)
                response_tokens += int(usage.get("response_tokens", 0) or 0)
                total_tokens += int(usage.get("total_tokens", 0) or 0)
                mod = usage.get("model")
                if mod and mod not in models:
                    models.append(mod)
            history.append({
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "student_id": m.student_id,
                "project_id": m.project_id,
                "token_usage": usage,
                "created_at": m.created_at.isoformat() + "Z" if m.created_at else None,
            })
        return jsonify(
            success=True,
            history=history,
            token_totals={
                "prompt_tokens": prompt_tokens,
                "response_tokens": response_tokens,
                "total_tokens": total_tokens,
                "models": models,
            },
        )
    finally:
        db.close()


@faculty_bp.route("/api/faculty/chat", methods=["POST"])
def faculty_chat():
    from agents.faculty_mentor_agent import FacultyMentorAgent
    from agents.token_tracker import log_token_usage
    from models import FacultyChatMessage

    db = SessionLocal()
    try:
        faculty = _faculty(db)
        if not faculty:
            return jsonify(success=False, error="Faculty account required."), 403

        data = request.get_json(silent=True) or {}
        question = str(data.get("message") or "").strip()
        if not question:
            return jsonify(success=False, error="Message cannot be empty."), 400
        if len(question) > 4000:
            return jsonify(success=False, error="Message is too long."), 400

        student_id = data.get("student_id")
        project_id = data.get("project_id")

        roster_ids = [
            row.student_id
            for row in db.query(FacultyStudent).filter_by(faculty_id=faculty.id).all()
        ]
        if student_id is not None:
            try:
                student_id = int(student_id)
            except (TypeError, ValueError):
                return jsonify(success=False, error="Invalid student ID."), 400
            if student_id not in roster_ids:
                return jsonify(success=False, error="Student is not in your roster."), 403
            target_student_ids = [student_id]
        else:
            target_student_ids = roster_ids

        students = (
            db.query(User).filter(User.id.in_(target_student_ids)).all()
            if target_student_ids else []
        )
        projects_query = (
            db.query(ProjectIdea).filter(ProjectIdea.user_id.in_(target_student_ids))
            if target_student_ids else None
        )
        projects = projects_query.all() if projects_query is not None else []
        if project_id is not None:
            try:
                project_id = int(project_id)
            except (TypeError, ValueError):
                return jsonify(success=False, error="Invalid project ID."), 400
            projects = [p for p in projects if p.id == project_id]

        monitoring = build_monitoring_projects(db, projects)
        roster_context = {
            "total_supervised_students": len(students),
            "students": [
                {
                    "id": s.id,
                    "name": s.name,
                    "department": s.department or "",
                    "semester": s.semester or "",
                    "skills": s.skills,
                    "readiness": (s.skill_report or {}).get("readiness_level"),
                }
                for s in students
            ],
            "projects": monitoring[:12],
        }

        recent_msgs = (
            db.query(FacultyChatMessage)
            .filter_by(faculty_id=faculty.id)
            .order_by(FacultyChatMessage.id.desc())
            .limit(8)
            .all()
        )
        history = [
            {"role": m.role, "content": m.content}
            for m in reversed(recent_msgs)
        ]

        agent = FacultyMentorAgent()
        reply, token_usage = agent.chat(
            faculty_name=faculty.name,
            question=question,
            roster_context=roster_context,
            history=history,
        )

        db.add(FacultyChatMessage(
            faculty_id=faculty.id,
            student_id=student_id,
            project_id=project_id,
            role="faculty",
            content=question,
        ))
        assistant_msg = FacultyChatMessage(
            faculty_id=faculty.id,
            student_id=student_id,
            project_id=project_id,
            role="assistant",
            content=reply,
        )
        assistant_msg.token_usage = token_usage
        db.add(assistant_msg)
        log_token_usage(
            db,
            user_id=faculty.id,
            role="faculty",
            feature_name="Faculty AI Co-Mentor Chat",
            token_usage=token_usage,
            prompt_preview=question,
            project_id=project_id,
        )
        db.commit()

        all_assistant = db.query(FacultyChatMessage).filter_by(
            faculty_id=faculty.id, role="assistant"
        ).all()
        totals = {"prompt_tokens": 0, "response_tokens": 0, "total_tokens": 0, "models": []}
        for msg in all_assistant:
            u = msg.token_usage or {}
            totals["prompt_tokens"] += int(u.get("prompt_tokens", 0) or 0)
            totals["response_tokens"] += int(u.get("response_tokens", 0) or 0)
            totals["total_tokens"] += int(u.get("total_tokens", 0) or 0)
            mod = u.get("model")
            if mod and mod not in totals["models"]:
                totals["models"].append(mod)

        return jsonify(
            success=True,
            response=reply,
            token_usage=token_usage,
            token_totals=totals,
        )
    except ValueError as err:
        db.rollback()
        return jsonify(success=False, error=str(err)), 400
    except Exception:
        db.rollback()
        from flask import current_app
        current_app.logger.exception("Faculty AI chatbot failed")
        return jsonify(success=False, error="Unable to generate faculty mentor response."), 502
    finally:
        db.close()


@faculty_bp.route("/api/faculty/diagnostics", methods=["GET"])
def faculty_diagnostics():
    """End-to-end readiness & agent pipeline diagnostic checks for Faculty QA."""
    import importlib
    import os
    from sqlalchemy import inspect
    from database import engine

    db = SessionLocal()
    try:
        faculty = _faculty(db)
        if not faculty:
            return jsonify(success=False, error="Faculty account required."), 403

        checks = []
        agent_modules = [
            ("Feasibility Agent", "agents.feasibility_agent", "FeasibilityAgent"),
            ("Skill Analysis Agent", "agents.skill_analysis_agent", "SkillAnalysisAgent"),
            ("Scope Definition Agent", "agents.scope_definition_agent", "ProjectScope"),
            ("Technology Stack Agent", "agents.technology_stack_agent", "TechnologyStackAgent"),
            ("Timeline Planning Agent", "agents.timeline_agent", "TimelineAgent"),
            ("Risk Assessment Agent", "agents.Risk_assessment_agent", "RiskAssessmentAgent"),
            ("Adaptive Planner Agent", "agents.adaptive_planner_agent", "AdaptivePlannerAgent"),
            ("Documentation Agent", "agents.documentation_agent", "DocumentationAgent"),
            ("Mentor Chatbot Agent", "agents.mentor_chatbot_agent", "MentorChatbotAgent"),
            ("Faculty Mentor Agent", "agents.faculty_mentor_agent", "FacultyMentorAgent"),
            ("Token Tracker", "agents.token_tracker", "count_gemini_tokens"),
        ]
        for label, mod_name, symbol in agent_modules:
            try:
                mod = importlib.import_module(mod_name)
                ok = hasattr(mod, symbol)
                checks.append({
                    "component": label,
                    "status": "pass" if ok else "fail",
                    "detail": f"{mod_name}.{symbol} ready" if ok else f"Missing {symbol}",
                })
            except Exception as err:
                checks.append({"component": label, "status": "fail", "detail": str(err)})

        tables = set(inspect(engine).get_table_names())
        required_tables = {
            "users", "project_ideas", "agent_logs", "project_tasks",
            "progress_updates", "plan_adjustments", "chat_messages",
            "chat_threads", "faculty_students", "token_usage_logs",
            "faculty_chat_messages",
        }
        missing_tables = sorted(required_tables - tables)
        checks.append({
            "component": "Database Schema & Migrations",
            "status": "pass" if not missing_tables else "fail",
            "detail": (
                f"{len(required_tables)} core tables verified"
                if not missing_tables
                else f"Missing tables: {', '.join(missing_tables)}"
            ),
        })

        has_key = bool(os.getenv("GEMINI_API_KEY"))
        checks.append({
            "component": "Gemini API Configuration",
            "status": "pass" if has_key else "warn",
            "detail": "GEMINI_API_KEY configured with fallback chain (gemini-3.5-flash-lite -> gemini-3.1-flash-lite)" if has_key else "GEMINI_API_KEY not set",
        })

        passed = sum(1 for c in checks if c["status"] == "pass")
        return jsonify(
            success=True,
            summary={
                "total": len(checks),
                "passed": passed,
                "healthy": passed == len(checks),
            },
            checks=checks,
        )
    finally:
        db.close()


@faculty_bp.route("/api/faculty/deliverables", methods=["GET"])
@faculty_bp.route("/api/faculty/deliverables/<slug>", methods=["GET"])
def faculty_deliverables(slug=None):
    """List or serve Technical Documentation, Project Report, and Final Demo Guide."""
    import os

    docs_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "docs"))
    catalog = {
        "technical-documentation": {
            "slug": "technical-documentation",
            "title": "Technical Architecture & API Documentation",
            "filename": "TECHNICAL_DOCUMENTATION.md",
            "description": "System architecture, database schema, agent pipeline, API endpoints, and token tracking design.",
        },
        "project-report": {
            "slug": "project-report",
            "title": "Academic Project Report",
            "filename": "PROJECT_REPORT.md",
            "description": "Problem formulation, methodology, Milestone 1-3 implementation, E2E verification, and results.",
        },
        "final-demo-guide": {
            "slug": "final-demo-guide",
            "title": "Final Demonstration & Walkthrough Script",
            "filename": "FINAL_DEMO_GUIDE.md",
            "description": "Step-by-step live demo walkthrough for Student Workspace, Adaptive Planner, Faculty Studio, Chatbot, and Token Monitor.",
        },
    }

    db = SessionLocal()
    try:
        faculty = _faculty(db)
        if not faculty:
            return jsonify(success=False, error="Faculty account required."), 403

        if slug is None:
            items = []
            for item in catalog.values():
                path = os.path.join(docs_dir, item["filename"])
                items.append({**item, "available": os.path.isfile(path)})
            return jsonify(success=True, deliverables=items)

        entry = catalog.get(slug)
        if not entry:
            return jsonify(success=False, error="Deliverable not found."), 404
        path = os.path.join(docs_dir, entry["filename"])
        if not os.path.isfile(path):
            return jsonify(success=False, error="Document file not generated yet."), 404
        with open(path, "r", encoding="utf-8") as fh:
            content = fh.read()
        return jsonify(success=True, deliverable={**entry, "content": content})
    finally:
        db.close()

