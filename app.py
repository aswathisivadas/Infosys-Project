from flask import Flask, abort, render_template, request, jsonify, session, send_file, redirect
from flask_cors import CORS
import json
import os
from io import BytesIO

from config import Config
from database import init_db, SessionLocal
from models import (
    User,
    ProjectIdea,
    AgentLog,
    ProgressUpdate,
    ProjectTask,
    ChatThread,
    FacultyStudent,
    TokenUsageLog,
)
from agents.orchestrator import AgentOrchestrator
from agents.token_tracker import count_gemini_tokens, log_token_usage, merge_token_usage
from progress.routes import progress_bp, apply_plan_adjustment
from agents.documentation_agent import DocumentationAgent
from agents.document_pdf import render_document_pdf
from agents.document_word import render_document_word
from agents.mentor_chatbot_agent import MentorChatbotAgent
from agents.chatbot_context import ChatbotContext
from agents.chatbot_memory import ChatbotMemory
from agents.chatbot_weekly_checkin import ChatbotWeeklyCheckin
from agents.chatbot_pdf import ChatbotPDF
from agents.chatbot_progress import ChatbotProgress
from agents.chatbot_task_matcher import ChatbotTaskMatcher
from agents.chatbot_intent_router import ChatbotIntentRouter
from agents.chatbot_agent_controller import ChatbotAgentController
from agents.chatbot_confirmation import ChatbotConfirmation
from faculty.routes import faculty_bp
from faculty.mentoring import mentoring_bp
from faculty.workspace import workspace_bp
from faculty.notifications import notifications_bp
from chat_workspace import chat_workspace_bp



app = Flask(__name__, static_folder="static", template_folder="templates")
app.config.from_object(Config)
CORS(app)

# Register Project Progress Tracking APIs
app.register_blueprint(progress_bp)
app.register_blueprint(faculty_bp)
app.register_blueprint(mentoring_bp)
app.register_blueprint(workspace_bp)
app.register_blueprint(notifications_bp)
app.register_blueprint(chat_workspace_bp)

orchestrator = AgentOrchestrator(mode=Config.AGENT_MODE)
documentation_agent = DocumentationAgent()

with app.app_context():
    init_db()


def get_session_user(db):
    """Retrieves current logged-in user from session, or None."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    return db.query(User).filter_by(id=user_id).first()


def _get_accessible_project(db, project_id, user):
    """Return ProjectIdea if owned by student OR supervised by logged-in faculty."""
    if not user:
        return None
    project = db.query(ProjectIdea).filter_by(id=project_id).first()
    if not project:
        return None
    if project.user_id == user.id:
        return project
    if user.role == "faculty":
        in_roster = db.query(FacultyStudent).filter_by(
            faculty_id=user.id, student_id=project.user_id
        ).first()
        if in_roster:
            return project
    return None


def normalize_skill_profile(data: dict) -> tuple[dict, list[str]]:
    """Normalize categorized skills and return (skill_profile, flattened_skills)."""
    categories = ("languages", "frameworks", "tools", "technologies")
    normalized = {}
    flattened = []
    seen = set()

    for cat in categories:
        raw_items = data.get(cat, [])
        if isinstance(raw_items, str):
            raw_items = [part.strip() for part in raw_items.split(",")]
        elif not isinstance(raw_items, list):
            raw_items = []

        cat_items = []
        cat_seen = set()
        for item in raw_items:
            if not isinstance(item, str):
                continue
            val = item.strip()
            if val and val.casefold() not in cat_seen:
                cat_items.append(val)
                cat_seen.add(val.casefold())
            if val and val.casefold() not in seen:
                flattened.append(val)
                seen.add(val.casefold())
        normalized[cat] = cat_items

    normalized["notes"] = str(data.get("notes", "") or "").strip()
    return normalized, flattened


@app.route("/")
def index():
    return render_template("index.html")


# @app.route("/project/<int:project_id>/review")
# def project_review_page(project_id):
#     """Show the latest saved agent output for one project owned by the user."""
#     db = SessionLocal()
#     try:
#         user = get_session_user(db)
#         if not user:
#             abort(401)

#         project = db.query(ProjectIdea).filter_by(
#             id=project_id,
#             user_id=user.id,
#         ).first()
#         if not project:
#             abort(404)

#         return redirect("/")
#     finally:
#         db.close()


@app.route("/project/<int:project_id>/timeline")
def timeline_page(project_id):
    """Show the timeline page for a project owned by the signed-in student."""
    db = SessionLocal()
    try:
        user = get_session_user(db)
        if not user:
            abort(401)

        project = _get_accessible_project(db, project_id, user)

        if not project:
            abort(404)

        return render_template("timeline.html", project=project)
    finally:
        db.close()


@app.route("/project/<int:project_id>/documentation")
def documentation_page(project_id):
    """Show the on-demand document workspace for a project owned by the user."""
    db = SessionLocal()
    try:
        user = get_session_user(db)
        if not user:
            abort(401)

        project = db.query(ProjectIdea).filter_by(
            id=project_id,
            user_id=user.id,
        ).first()
        if not project:
            abort(404)

        return render_template("documentation.html", project=project.to_dict())
    finally:
        db.close()


@app.route("/api/config", methods=["GET"])
def get_system_config():
    return jsonify({
        "domains": Config.DOMAINS,
        "common_skills": Config.COMMON_SKILLS
    })


# --- Authentication Routes ---
@app.route("/api/auth/register", methods=["POST"])
def register():
    data = request.get_json() or {}
    name = data.get("name", "").strip()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "").strip()
    role = data.get("role", "student").strip().lower()

    if not name or not email or not password:
        return jsonify({
            "success": False,
            "error": "Name, email, and password are required."
        }), 400

    if role not in ("student", "faculty"):
        role = "student"

    db = SessionLocal()
    try:
        existing = db.query(User).filter_by(email=email).first()
        if existing:
            return jsonify({
                "success": False,
                "error": "An account with this email already exists. Please sign in."
            }), 400

        user = User(
            name=name,
            email=email,
            role=role,
            profile_completed=False
        )
        user.set_password(password)
        db.add(user)
        db.commit()
        db.refresh(user)

        session["user_id"] = user.id
        return jsonify({
            "success": True,
            "message": f"Welcome, {user.name}!",
            "user": user.to_dict()
        })
    except Exception as error:
        db.rollback()
        return jsonify({"success": False, "error": str(error)}), 500
    finally:
        db.close()


@app.route("/api/auth/login", methods=["POST"])
def login():
    data = request.get_json() or {}
    email = data.get("email", "").strip().lower()
    password = data.get("password", "").strip()

    if not email or not password:
        return jsonify({
            "success": False,
            "error": "Email and password are required."
        }), 400

    db = SessionLocal()
    try:
        user = db.query(User).filter_by(email=email).first()
        if not user or not user.check_password(password):
            return jsonify({
                "success": False,
                "error": "Invalid email or password."
            }), 401

        session["user_id"] = user.id
        return jsonify({
            "success": True,
            "message": f"Welcome back, {user.name}!",
            "user": user.to_dict()
        })
    finally:
        db.close()


@app.route("/api/auth/logout", methods=["POST"])
def logout():
    session.pop("user_id", None)
    return jsonify({
        "success": True,
        "message": "Signed out successfully."
    })


@app.route("/api/auth/current-user", methods=["GET"])
def current_user_api():
    db = SessionLocal()
    try:
        user = get_session_user(db)
        return jsonify({
            "success": True,
            "user": user.to_dict() if user else None
        })
    finally:
        db.close()


# --- Profile Management ---
@app.route("/api/user/profile", methods=["GET", "POST"])
def profile_api():
    db = SessionLocal()
    try:
        user = get_session_user(db)
        if not user:
            return jsonify({
                "success": False,
                "error": "Please sign in to access your profile."
            }), 401

        if request.method == "POST":
            data = request.get_json() or {}

            user.name = data.get("name", user.name)
            user.degree = data.get("degree", user.degree)
            user.department = data.get("department", user.department)
            user.semester = data.get("semester", user.semester)
            user.institution = data.get("institution", user.institution)
            user.roll_number = data.get("roll_number", user.roll_number)

            if "interests" in data:
                user.interests = data["interests"]
            if "skill_profile" in data and isinstance(data["skill_profile"], dict):
                skill_profile, flat_skills = normalize_skill_profile(data["skill_profile"])
                user.skill_profile = skill_profile
                user.skills = flat_skills
            elif "skills" in data:
                user.skills = data["skills"]
            if "achievements" in data:
                user.achievements = data["achievements"]

            user.profile_completed = True
            db.commit()
            db.refresh(user)

            return jsonify({
                "success": True,
                "message": "Academic profile completed successfully!",
                "user": user.to_dict()
            })

        return jsonify({
            "success": True,
            "user": user.to_dict()
        })
    finally:
        db.close()


# --- Skill Assessment Hub ---
@app.route("/api/skills/save", methods=["POST"])
def save_skill_profile():
    db = SessionLocal()
    try:
        user = get_session_user(db)
        if not user:
            return jsonify({"success": False, "error": "Please sign in first."}), 401

        data = request.get_json() or {}
        skill_profile, flat_skills = normalize_skill_profile(data)
        user.skill_profile = skill_profile
        user.skills = flat_skills
        db.commit()
        db.refresh(user)

        return jsonify({
            "success": True,
            "message": "Skills saved successfully.",
            "user": user.to_dict(),
        })
    except Exception as error:
        db.rollback()
        return jsonify({"success": False, "error": str(error)}), 500
    finally:
        db.close()


@app.route("/api/skills/report", methods=["POST"])
def generate_skill_report():
    db = SessionLocal()
    try:
        user = get_session_user(db)
        if not user:
            return jsonify({"success": False, "error": "Please sign in first."}), 401

        data = request.get_json() or {}
        skill_profile, flat_skills = normalize_skill_profile(data)
        if not flat_skills:
            return jsonify({
                "success": False,
                "error": "Add at least one programming language, framework, tool, or technology before generating a report.",
            }), 400

        user.skill_profile = skill_profile
        user.skills = flat_skills

        report = orchestrator.analyze_skills(
            student_profile=user.to_dict(),
            skill_profile=skill_profile,
        )
        skill_tokens = (
            report.get("token_usage") or {}
            if isinstance(report, dict) else {}
        )
        user.skill_report = report
        log_token_usage(
            db,
            user_id=user.id,
            role=user.role or "student",
            feature_name="Skill Assessment",
            token_usage=skill_tokens,
            prompt_preview=f"Skills: {', '.join(flat_skills[:8])}",
            project_id=None,
        )
        db.commit()
        db.refresh(user)

        return jsonify({
            "success": True,
            "skill_report": report,
            "user": user.to_dict(),
            "token_usage": skill_tokens,
        })
    except ValueError as error:
        db.rollback()
        return jsonify({"success": False, "error": str(error)}), 400
    except Exception:
        db.rollback()
        app.logger.exception("Failed to generate skill assessment report")
        return jsonify({
            "success": False,
            "error": "Unable to generate the skill assessment report right now.",
        }), 500
    finally:
        db.close()


@app.route("/api/tokens/summary", methods=["GET"])
def get_token_usage_summary():
    """Return universal per-feature and per-prompt Gemini token usage for Student or Faculty."""
    db = SessionLocal()
    try:
        user = get_session_user(db)
        if not user:
            return jsonify({"success": False, "error": "Please sign in first."}), 401

        def _summarize(rows):
            totals = {"prompt_tokens": 0, "response_tokens": 0, "thoughts_tokens": 0, "total_tokens": 0, "calls": 0, "models": []}
            by_feature = {}
            for row in rows:
                p = int(row.prompt_tokens or 0)
                r = int(row.response_tokens or 0)
                th = int(row.thoughts_tokens or 0)
                t = int(row.total_tokens or (p + r + th))
                totals["prompt_tokens"] += p
                totals["response_tokens"] += r
                totals["thoughts_tokens"] += th
                totals["total_tokens"] += t
                totals["calls"] += 1
                if row.model and row.model not in totals["models"]:
                    totals["models"].append(row.model)

                feat = by_feature.setdefault(
                    row.feature_name,
                    {"feature": row.feature_name, "prompt_tokens": 0, "response_tokens": 0, "total_tokens": 0, "calls": 0, "models": []},
                )
                feat["prompt_tokens"] += p
                feat["response_tokens"] += r
                feat["total_tokens"] += t
                feat["calls"] += 1
                if row.model and row.model not in feat["models"]:
                    feat["models"].append(row.model)

            features_list = sorted(by_feature.values(), key=lambda x: x["total_tokens"], reverse=True)
            recent = [row.to_dict() for row in rows[:25]]
            return totals, features_list, recent

        own_rows = (
            db.query(TokenUsageLog)
            .filter_by(user_id=user.id)
            .order_by(TokenUsageLog.created_at.desc(), TokenUsageLog.id.desc())
            .limit(250)
            .all()
        )
        totals, by_feature, recent_prompts = _summarize(own_rows)

        payload = {
            "success": True,
            "role": user.role,
            "totals": totals,
            "by_feature": by_feature,
            "recent_prompts": recent_prompts,
        }

        if user.role == "faculty":
            student_ids = [
                row.student_id
                for row in db.query(FacultyStudent).filter_by(faculty_id=user.id).all()
            ]
            roster_rows = (
                db.query(TokenUsageLog)
                .filter(TokenUsageLog.user_id.in_(student_ids))
                .order_by(TokenUsageLog.created_at.desc(), TokenUsageLog.id.desc())
                .limit(250)
                .all()
                if student_ids else []
            )
            r_totals, r_by_feature, r_recent = _summarize(roster_rows)
            payload["roster_totals"] = r_totals
            payload["roster_by_feature"] = r_by_feature
            payload["roster_recent_prompts"] = r_recent

        return jsonify(payload)
    finally:
        db.close()


# --- Project Idea Intake & Feasibility Review ---
@app.route("/api/project/submit", methods=["POST"])
def submit_project_idea():
    data = request.get_json() or {}
    idea_text = data.get("idea_text", "").strip()
    title = data.get("title", "").strip()
    domain = data.get("domain", "Computer Science & Engineering")

    if not idea_text:
        return jsonify({
            "success": False,
            "error": "Please write a few lines describing your project idea."
        }), 400

    if not title:
        title = " ".join(idea_text.split()[:5]).capitalize() + "..."

    db = SessionLocal()
    try:
        user = get_session_user(db)
        if not user:
            return jsonify({
                "success": False,
                "error": "Please sign in before submitting an idea."
            }), 401

        student_profile_dict = user.to_dict()

        # Run AI mentorship feasibility engine.
        mentor_result = orchestrator.process_new_project_idea(
            idea_text=idea_text,
            domain=domain,
            student_profile=student_profile_dict
        )

        feasibility_report = mentor_result["feasibility_report"]
        score = mentor_result["feasibility_score"]
        token_usage = mentor_result.get("token_usage") or {}

        # Persist project proposal.
        project = ProjectIdea(
            user_id=user.id,
            title=title,
            raw_description=idea_text,
            domain=domain,
            status="reviewed",
            feasibility_score=score,
            feasibility_report_json=json.dumps(feasibility_report)
        )
        db.add(project)
        db.flush()

        # Audit log.
        agent_log = AgentLog(
            project_idea_id=project.id,
            agent_name="AI Project Mentor Feasibility Engine",
            prompt_used=f"Idea: {idea_text} | Domain: {domain}",
            thought_process=feasibility_report.get("reasoning_trace", ""),
            response_payload=json.dumps(feasibility_report),
            token_usage=token_usage,
        )
        db.add(agent_log)
        log_token_usage(
            db,
            user_id=user.id,
            role=user.role or "student",
            feature_name="Idea Submission (Feasibility)",
            token_usage=token_usage,
            prompt_preview=f"{title}: {idea_text}",
            project_id=project.id,
        )
        db.commit()
        db.refresh(project)

        return jsonify({
            "success": True,
            "welcome_banner": "Let's start working on it!",
            "message": "Project idea evaluated by your AI Mentor.",
            "project": project.to_dict(),
            "evaluation": mentor_result,
            "token_usage": token_usage,
        })
    except Exception as error:
        db.rollback()
        return jsonify({
            "success": False,
            "error": str(error)
        }), 500
    finally:
        db.close()


@app.route("/api/project/<int:project_id>/timeline", methods=["GET", "POST"])
def project_timeline(project_id):
    """Read or generate the signed-in student's timeline for one project."""
    db = SessionLocal()
    try:
        user = get_session_user(db)
        if not user:
            return jsonify({
                "success": False,
                "error": "Please sign in to access this project."
            }), 401

        project = db.query(ProjectIdea).filter_by(
            id=project_id,
            user_id=user.id
        ).first()

        if not project:
            return jsonify({
                "success": False,
                "error": "Project not found."
            }), 404

        if request.method == "GET":
            saved_timeline = project.timeline

            # Ignore plans created by the earlier template-based version.
            if (
                not saved_timeline
                or saved_timeline.get("generated_by") != "Gemini"
            ):
                return jsonify({
                    "success": False,
                    "error": "No Gemini-generated timeline exists yet."
                }), 404

            return jsonify({
                "success": True,
                "timeline": saved_timeline
            })

        try:
            timeline = orchestrator.create_timeline({
                "title": project.title,
                "raw_description": project.raw_description,
                "domain": project.domain,
                "feasibility_report": project.feasibility_report,
                "feasibility_score": project.feasibility_score,
                "student_skills": user.skills,
                "skill_report": user.skill_report,
                "scope_report": project.scope,
                "technology_stack_report": project.technology_stack_report,
            })
        except ValueError as error:
            return jsonify({
                "success": False,
                "error": str(error)
            }), 400

        project.timeline = timeline
        timeline_tokens = (
            timeline.get("token_usage") or {}
            if isinstance(timeline, dict) else {}
        )

        db.add(AgentLog(
            project_idea_id=project.id,
            agent_name="Milestone & Timeline Planning Agent",
            prompt_used=f"Project: {project.title} | Domain: {project.domain}",
            thought_process="Generated and validated the project timeline using Gemini.",
            response_payload=json.dumps(timeline),
            token_usage=timeline_tokens,
        ))
        log_token_usage(
            db,
            user_id=user.id,
            role=user.role or "student",
            feature_name="Timeline Planning",
            token_usage=timeline_tokens,
            prompt_preview=f"Timeline for {project.title} ({project.domain})",
            project_id=project.id,
        )

        db.commit()
        db.refresh(project)
        return jsonify({
            "success": True,
            "timeline": timeline,
            "project": project.to_dict(),
            "token_usage": timeline_tokens,
        })

    except Exception:
        db.rollback()
        app.logger.exception("Failed to load or create project timeline")
        return jsonify({
            "success": False,
            "error": "Unable to load or create the timeline."
        }), 500
    finally:
        db.close()


@app.route("/api/project/<int:project_id>/documentation", methods=["GET", "POST", "PUT"])
def project_documentation(project_id):
    """Read the latest generated drafts or create one for the signed-in owner."""
    db = SessionLocal()
    try:
        user = get_session_user(db)
        if not user:
            return jsonify({"success": False, "error": "Please sign in to access this project."}), 401

        project = db.query(ProjectIdea).filter_by(
            id=project_id,
            user_id=user.id,
        ).first()
        if not project:
            return jsonify({"success": False, "error": "Project not found."}), 404

        if request.method == "GET":
            logs = (
                db.query(AgentLog)
                .filter(
                    AgentLog.project_idea_id == project.id,
                    AgentLog.agent_name.like("Documentation Generation Agent:%"),
                )
                .order_by(AgentLog.created_at.desc(), AgentLog.id.desc())
                .all()
            )
            latest = {}
            for log in logs:
                try:
                    payload = json.loads(log.response_payload or "{}")
                    doc_type = payload.get("document_type")
                    if doc_type and doc_type not in latest:
                        latest[doc_type] = payload
                except (TypeError, ValueError):
                    app.logger.warning("Skipping malformed documentation log %s", log.id)
            return jsonify({"success": True, "documents": latest})

        if request.method == "PUT":
            data = request.get_json(silent=True) or {}
            doc_type = data.get("document_type")
            title = str(data.get("title") or "").strip()
            content = str(data.get("content_markdown") or "").strip()
            if doc_type not in {
                "synopsis",
                "methodology",
                "progress_report",
                "project_proposal",
                "srs",
                "system_design",
                "test_plan",
                "final_report",
            }:
                return jsonify({"success": False, "error": "Unknown document type."}), 400
            if len(title) < 3 or len(title) > 180 or len(content) < 100 or len(content) > 60000:
                return jsonify({"success": False, "error": "The title or document content is empty or too long."}), 400

            latest_log = (
                db.query(AgentLog)
                .filter_by(
                    project_idea_id=project.id,
                    agent_name=f"Documentation Generation Agent: {doc_type}",
                )
                .order_by(AgentLog.created_at.desc(), AgentLog.id.desc())
                .first()
            )
            if not latest_log:
                return jsonify({"success": False, "error": "Generate this document before saving edits."}), 404
            try:
                saved_document = json.loads(latest_log.response_payload or "{}")
            except (TypeError, ValueError):
                saved_document = {}
            saved_document.update({"title": title, "content_markdown": content})
            latest_log.response_payload = json.dumps(saved_document, ensure_ascii=False)
            db.commit()
            return jsonify({"success": True, "document": saved_document})

        data = request.get_json(silent=True) or {}
        doc_type = data.get("document_type")
        allowed_types = {
            "synopsis",
            "methodology",
            "progress_report",
            "project_proposal",
            "srs",
            "system_design",
            "test_plan",
            "final_report",
        }
        if doc_type not in allowed_types:
            return jsonify({
                "success": False,
                "error": "Choose a supported document type.",
            }), 400

        revision_instructions = str(data.get("revision_instructions") or "").strip()
        if len(revision_instructions) > 2000:
            return jsonify({"success": False, "error": "The revision instructions are too long."}), 400

        student = {
            "name": user.name,
            "degree": user.degree or "",
            "department": user.department or "",
            "semester": user.semester or "",
            "institution": user.institution or "",
            "skills": user.skills,
            "skill_assessment": user.skill_report,
        }

        logs = (
            db.query(AgentLog)
            .filter(AgentLog.project_idea_id == project.id)
            .order_by(AgentLog.created_at.desc(), AgentLog.id.desc())
            .limit(50)
            .all()
        )
        agent_outputs = {}
        progress_records = (
    db.query(ProgressUpdate)
    .filter(ProgressUpdate.project_id == project.id)
    .order_by(ProgressUpdate.created_at.desc(), ProgressUpdate.id.desc())
    .limit(50)
    .all()
)

        progress_updates = [
            {
                "week_number": update.week_number,
                "completed_summary": update.completed_summary or "",
                "pending_summary": update.pending_summary or "",
                "challenges": update.challenges or "",
                "student_comments": update.student_comments or "",
                "recorded_at": (
                    update.created_at.isoformat() if update.created_at else None
                ),
            }
            for update in reversed(progress_records)
        ]
        project_tasks = (
            db.query(ProjectTask)
            .filter(ProjectTask.project_id == project.id)
            .order_by(ProjectTask.week_number.asc(), ProjectTask.task_index.asc())
            .all()
        )

        def normalize_task_status(task):
            return (task.status or "").strip().casefold().replace("_", " ")

        progress_updates.append({
            "source": "Current timeline task tracker",
            "task_counts": {
                "total": len(project_tasks),
                "completed": sum(
                    normalize_task_status(task) == "completed"
                    for task in project_tasks
                ),
                "in_progress": sum(
                    normalize_task_status(task) == "in progress"
                    for task in project_tasks
                ),
                "pending": sum(
                    normalize_task_status(task) == "pending"
                    for task in project_tasks
                ),
            },
            "tasks": [
                {
                    "week_number": task.week_number,
                    "title": task.task_title,
                    "status": task.status,
                    "completed_at": (
                        task.completed_at.isoformat()
                        if task.completed_at else None
                    ),
                }
                for task in project_tasks
            ],
        })
        for log in logs:
            if log.agent_name.startswith("Documentation Generation Agent:"):
                continue
            try:
                payload = json.loads(log.response_payload or "{}")
            except (TypeError, ValueError):
                continue

            if log.agent_name not in agent_outputs:
                agent_outputs[log.agent_name] = {
                    "recorded_at": log.created_at.isoformat() if log.created_at else None,
                    "output": payload,
                }

        try:
            document = documentation_agent.generate(
                document_type=doc_type,
                project=project.to_dict(),
                student=student,
                agent_outputs=agent_outputs,
                progress_updates=progress_updates,
                revision_instructions=revision_instructions,
                diagram_request=data.get("diagram_request", "auto"),
            )
        except ValueError as error:
            message = str(error)
            status_code = 400 if "API key is missing" in message else 502
            return jsonify({"success": False, "error": message}), status_code
        except Exception:
            app.logger.exception("Documentation Generation Agent failed")
            return jsonify({
                "success": False,
                "error": "Unable to generate the document. Please try again.",
            }), 502

        doc_tokens = document.get("token_usage") or {} if isinstance(document, dict) else {}
        db.add(AgentLog(
            project_idea_id=project.id,
            agent_name=f"Documentation Generation Agent: {doc_type}",
            prompt_used=(
                f"Document type: {doc_type}; project: {project.title}; "
                f"revision instructions supplied: {bool(revision_instructions)}"
            ),
            thought_process=(
                "Generated a structured academic document from saved project-agent outputs "
                "and saved weekly progress reports."
            ),
            response_payload=json.dumps(document, ensure_ascii=False),
            token_usage=doc_tokens,
        ))
        log_token_usage(
            db,
            user_id=user.id,
            role=user.role or "student",
            feature_name=f"Documentation ({doc_type})",
            token_usage=doc_tokens,
            prompt_preview=f"Generate {doc_type} for {project.title}",
            project_id=project.id,
        )
        db.commit()
        return jsonify({"success": True, "document": document, "token_usage": doc_tokens})
    except Exception:
        db.rollback()
        app.logger.exception("Failed to load or generate project documentation")
        return jsonify({"success": False, "error": "Unable to process the documentation request."}), 500
    finally:
        db.close()


@app.route(
    "/api/project/<int:project_id>/documentation/<document_type>/pdf",
    methods=["POST"],
)
def download_project_document_pdf(project_id, document_type):
    """Render the user's current document draft as a downloadable PDF."""
    db = SessionLocal()
    try:
        user = get_session_user(db)
        if not user:
            return jsonify({"success": False, "error": "Please sign in to access this project."}), 401

        project = db.query(ProjectIdea).filter_by(
            id=project_id,
            user_id=user.id,
        ).first()
        if not project:
            return jsonify({"success": False, "error": "Project not found."}), 404

        if document_type not in {
            "synopsis",
            "methodology",
            "progress_report",
            "project_proposal",
            "srs",
            "system_design",
            "test_plan",
            "final_report",
        }:
            return jsonify({"success": False, "error": "Unknown document type."}), 400

        data = request.get_json(silent=True) or {}
        content = str(data.get("content_markdown") or "").strip()
        title = str(data.get("title") or "Project Document").strip()[:180]
        if len(content) < 100 or len(content) > 60000:
            return jsonify({"success": False, "error": "The document draft is empty or too long to export."}), 400

        pdf_bytes = render_document_pdf(
            title=title or "Project Document",
            document_type=document_type,
            project_title=project.title,
            markdown=content,
            diagrams=data.get("diagrams", []),
        )
        safe_project = "".join(ch.lower() if ch.isalnum() else "-" for ch in project.title)
        safe_project = "-".join(part for part in safe_project.split("-") if part)[:60] or "project"
        filename = f"{safe_project}-{document_type.replace('_', '-')}.pdf"
        return send_file(
            BytesIO(pdf_bytes),
            mimetype="application/pdf",
            as_attachment=True,
            download_name=filename,
        )
    except Exception:
        app.logger.exception("Failed to render project document PDF")
        return jsonify({"success": False, "error": "Unable to create the PDF. Please try again."}), 500
    finally:
        db.close()


@app.route(
    "/api/project/<int:project_id>/documentation/<document_type>/word",
    methods=["POST"],
)
def download_project_document_word(project_id, document_type):
    """Render the user's current document draft as a downloadable Word document."""
    db = SessionLocal()
    try:
        user = get_session_user(db)
        if not user:
            return jsonify({"success": False, "error": "Please sign in to access this project."}), 401

        project = db.query(ProjectIdea).filter_by(
            id=project_id,
            user_id=user.id,
        ).first()
        if not project:
            return jsonify({"success": False, "error": "Project not found."}), 404

        if document_type not in {
            "synopsis",
            "methodology",
            "progress_report",
            "project_proposal",
            "srs",
            "system_design",
            "test_plan",
            "final_report",
        }:
            return jsonify({"success": False, "error": "Unknown document type."}), 400

        data = request.get_json(silent=True) or {}
        content = str(data.get("content_markdown") or "").strip()
        title = str(data.get("title") or "Project Document").strip()[:180]
        if len(content) < 100 or len(content) > 60000:
            return jsonify({"success": False, "error": "The document draft is empty or too long to export."}), 400

        word_bytes = render_document_word(
            title=title or "Project Document",
            document_type=document_type,
            project_title=project.title,
            markdown=content,
            diagrams=data.get("diagrams", []),
        )
        safe_project = "".join(ch.lower() if ch.isalnum() else "-" for ch in project.title)
        safe_project = "-".join(part for part in safe_project.split("-") if part)[:60] or "project"
        filename = f"{safe_project}-{document_type.replace('_', '-')}.docx"
        return send_file(
            BytesIO(word_bytes),
            mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            as_attachment=True,
            download_name=filename,
        )
    except Exception:
        app.logger.exception("Failed to render project document Word file")
        return jsonify({"success": False, "error": "Unable to create the Word document. Please try again."}), 500
    finally:
        db.close()


@app.route("/api/project/<int:project_id>/scope", methods=["GET", "POST"])
def project_scope(project_id):
    """Read or generate project scope via the untouched Scope Definition Agent."""
    db = SessionLocal()
    try:
        user = get_session_user(db)
        if not user:
            return jsonify({
                "success": False,
                "error": "Please sign in to access this project."
            }), 401

        project = db.query(ProjectIdea).filter_by(
            id=project_id,
            user_id=user.id
        ).first()

        if not project:
            return jsonify({
                "success": False,
                "error": "Project not found."
            }), 404

        if request.method == "GET":
            saved_scope = project.scope
            if not saved_scope:
                return jsonify({
                    "success": False,
                    "error": "No scope definition has been generated yet."
                }), 404
            return jsonify({
                "success": True,
                "scope": saved_scope
            })

        try:
            scope = orchestrator.create_scope(
                project=project.to_dict(),
                student_skills=user.skills,
            )
        except ValueError as error:
            return jsonify({"success": False, "error": str(error)}), 400
        except Exception as error:
            app.logger.exception("Scope Definition Agent failed")
            return jsonify({
                "success": False,
                "error": f"Scope Definition Agent error: {error}"
            }), 502

        scope_tokens = scope.get("token_usage") or {} if isinstance(scope, dict) else {}
        project.scope = scope
        db.add(AgentLog(
            project_idea_id=project.id,
            agent_name="Scope Definition Agent",
            prompt_used=f"Project: {project.title} | Domain: {project.domain}",
            thought_process="Generated and validated structured project scope via Scope Definition Agent.",
            response_payload=json.dumps(scope),
            token_usage=scope_tokens,
        ))
        log_token_usage(
            db,
            user_id=user.id,
            role=user.role or "student",
            feature_name="Scope Definition",
            token_usage=scope_tokens,
            prompt_preview=f"Scope for {project.title}",
            project_id=project.id,
        )
        db.commit()
        db.refresh(project)

        return jsonify({
            "success": True,
            "scope": scope,
            "project": project.to_dict(),
            "token_usage": scope_tokens,
        })
    except Exception:
        db.rollback()
        app.logger.exception("Failed to load or create project scope")
        return jsonify({
            "success": False,
            "error": "Unable to load or create project scope."
        }), 500
    finally:
        db.close()

@app.route("/api/project/<int:project_id>/technology-stack", methods=["GET", "POST"])
def project_technology_stack(project_id):
    """Retrieve or generate a technology stack report."""

    db = SessionLocal()

    try:
        user = get_session_user(db)

        if not user:
            return jsonify({
                "success": False,
                "error": "Please sign in to access this project."
            }), 401

        project = db.query(ProjectIdea).filter_by(
            id=project_id,
            user_id=user.id
        ).first()

        if not project:
            return jsonify({
                "success": False,
                "error": "Project not found."
            }), 404

        # Retrieve previously saved report
        if request.method == "GET":
            saved_report = project.technology_stack_report

            if not saved_report:
                return jsonify({
                    "success": False,
                    "error": "No technology stack report has been generated yet."
                }), 404

            return jsonify({
                "success": True,
                "technology_stack_report": saved_report,
                "technology_stack_status": project.technology_stack_status
            })

        # Prepare student profile
        student_profile = {
            "degree": user.degree,
            "department": user.department,
            "semester": user.semester,
            "institution": user.institution,
            "skills": user.skills,
            "interests": user.interests
        }

        # Generate technology stack report
        try:
            technology_report = orchestrator.create_technology_stack(
                idea_text=project.raw_description,
                domain=project.domain,
                student_profile=student_profile,
                feasibility_report=project.feasibility_report,
                scope_report=project.scope or {}
            )

        except Exception:
            app.logger.exception("Technology Stack Agent failed")

            if not project.technology_stack_report:
                project.technology_stack_status = "failed"
                db.commit()

            return jsonify({
                "success": False,
                "error": "Unable to generate technology stack. Please try again."
            }), 502

        tech_tokens = (
            technology_report.get("token_usage") or {}
            if isinstance(technology_report, dict) else {}
        )

        # Save generated report
        project.technology_stack_report = technology_report
        project.technology_stack_status = "completed"

        # Record agent activity
        db.add(AgentLog(
            project_idea_id=project.id,
            agent_name="Technology Stack Agent",
            prompt_used=f"Project: {project.title} | Domain: {project.domain}",
            thought_process="Generated structured technology recommendations using skill gap analysis and learning effort estimation tools.",
            response_payload=json.dumps(technology_report),
            token_usage=tech_tokens,
        ))
        log_token_usage(
            db,
            user_id=user.id,
            role=user.role or "student",
            feature_name="Technology Stack",
            token_usage=tech_tokens,
            prompt_preview=f"Tech stack for {project.title} ({project.domain})",
            project_id=project.id,
        )

        db.commit()
        db.refresh(project)

        return jsonify({
            "success": True,
            "technology_stack_report": technology_report,
            "technology_stack_status": "completed",
            "project": project.to_dict(),
            "token_usage": tech_tokens,
        })

    except Exception:
        db.rollback()
        app.logger.exception("Failed to load or generate technology stack")

        return jsonify({
            "success": False,
            "error": "Unable to process technology stack request."
        }), 500

    finally:
        db.close()
# ============================================================
# RISK ASSESSMENT AGENT
# ============================================================

@app.route(
    "/api/project/<int:project_id>/risk-assessment",
    methods=["GET", "POST"]
)
def project_risk_assessment(project_id):

    db = SessionLocal()

    try:
        # 1. Verify logged-in student
        user = get_session_user(db)

        if not user:
            return jsonify({
                "success": False,
                "error": "Please sign in to access this project."
            }), 401

        # 2. Verify project ownership
        project = db.query(ProjectIdea).filter_by(
            id=project_id,
            user_id=user.id
        ).first()

        if not project:
            return jsonify({
                "success": False,
                "error": "Project not found."
            }), 404

        # 3. Retrieve previously generated report
        if request.method == "GET":

            log = (
                db.query(AgentLog)
                .filter_by(
                    project_idea_id=project.id,
                    agent_name="Risk Assessment Agent"
                )
                .order_by(
                    AgentLog.created_at.desc(),
                    AgentLog.id.desc()
                )
                .first()
            )

            if not log:
                return jsonify({
                    "success": False,
                    "error": "No risk assessment report found."
                }), 404

            risk_report = json.loads(
                log.response_payload or "{}"
            )

            return jsonify({
                "success": True,
                "risk_assessment": risk_report
            })

        # 4. Prepare project information
        project_data = {
            "title": project.title,
            "raw_description": project.raw_description,
            "domain": project.domain,
            "student_profile": user.to_dict(),
            "feasibility_report": project.feasibility_report or {},
            "scope_report": project.scope or {},
            "technology_stack_report": project.technology_stack_report or {},
            "timeline_report": project.timeline or {}
        }

        # 5. Generate Risk Assessment
        try:
            risk_result = orchestrator.create_risk_assessment(
                project_data
            )

        except ValueError as error:
            return jsonify({
                "success": False,
                "error": str(error)
            }), 400

        except Exception:
            app.logger.exception("Risk Assessment Agent failed")

            return jsonify({
                "success": False,
                "error": "Unable to generate risk assessment."
            }), 502

        # 6. Validate agent response
        if (
            not isinstance(risk_result, dict)
            or risk_result.get("status") != "success"
        ):
            return jsonify({
                "success": False,
                "error": "Risk Assessment Agent returned an invalid response."
            }), 502

        risk_tokens = (
            risk_result.get("token_usage") or {}
            if isinstance(risk_result, dict) else {}
        )
        project.risk_assessment = risk_result

        # 7. Save report in existing AgentLog table
        db.add(AgentLog(
            project_idea_id=project.id,
            agent_name="Risk Assessment Agent",
            prompt_used=f"Project: {project.title}",
            thought_process="Generated structured project risk assessment.",
            response_payload=json.dumps(
                risk_result,
                ensure_ascii=False,
                default=str
            ),
            token_usage=risk_tokens,
        ))
        log_token_usage(
            db,
            user_id=user.id,
            role=user.role or "student",
            feature_name="Risk Assessment",
            token_usage=risk_tokens,
            prompt_preview=f"Risk assessment for {project.title}",
            project_id=project.id,
        )

        db.commit()
        db.refresh(project)

        # 8. Return report to frontend
        return jsonify({
            "success": True,
            "message": "Risk assessment generated successfully.",
            "risk_assessment": risk_result,
            "project": project.to_dict(),
            "token_usage": risk_tokens,
        })

    except Exception:
        db.rollback()
        app.logger.exception("Risk Assessment API failed")

        return jsonify({
            "success": False,
            "error": "Unable to process risk assessment."
        }), 500

    finally:
        db.close()
        
@app.route("/api/project/my-ideas", methods=["GET"])
def get_user_ideas():
    db = SessionLocal()
    try:
        user = get_session_user(db)
        if not user:
            return jsonify({
                "success": False,
                "ideas": []
            })

        if user.role == "faculty":
            projects = db.query(ProjectIdea).order_by(
                ProjectIdea.created_at.desc()
            ).all()
        else:
            projects = db.query(ProjectIdea).filter_by(
                user_id=user.id
            ).order_by(ProjectIdea.created_at.desc()).all()

        return jsonify({
            "success": True,
            "ideas": [project.to_dict() for project in projects]
        })
    finally:
        db.close()


@app.route("/api/project/<int:project_id>/chat", methods=["POST"])
def mentor_chat(project_id):

    db = SessionLocal()

    try:
        user = get_session_user(db)

        if not user:
            return jsonify({
                "success": False,
                "error": "Please log in"
            }), 401

        project = _get_accessible_project(db, project_id, user)

        if not project:
            return jsonify({
                "success": False,
                "error": "Project not found"
            }), 404

        project_owner_id = project.user_id

        data = request.get_json(silent=True)

        if not isinstance(data, dict):
            return jsonify({
                "success": False,
                "error": "Invalid request"
            }), 400

        thread_id = data.get("thread_id")
        chat_thread = None

        if thread_id is not None:
            if type(thread_id) is not int:
                return jsonify(
                    success=False,
                    error="Conversation not found"
                ), 404

            chat_thread = db.query(ChatThread).filter_by(
                id=thread_id,
                project_id=project_id,
                user_id=user.id
            ).first()

            if not chat_thread:
                return jsonify(
                    success=False,
                    error="Conversation not found"
                ), 404

        question = data.get("message", "")

        if not isinstance(question, str) or not question.strip():
            return jsonify({
                "success": False,
                "error": "Message cannot be empty"
            }), 400

        question = question.strip()

        if len(question) > 5000:
            return jsonify({
                "success": False,
                "error": "Message is too long"
            }), 400

        user_id = user.id
        document_id = data.get("document_id")

        # Restore the PDF associated with this conversation
        if document_id is None and chat_thread is not None:
            document_id = chat_thread.active_document_id

        selected_documents = []

        if document_id is not None:
            if not isinstance(document_id, str):
                return jsonify(
                    success=False,
                    error="Invalid document ID"
                ), 400

            selected_documents = ChatbotPDF().load_documents(
                user_id=project_owner_id,
                project_id=project_id,
                document_id=document_id
            )

            if not selected_documents:
                return jsonify(
                    success=False,
                    error="Selected PDF not found"
                ), 404

            # Persist the validated PDF ID against the thread
            if chat_thread is not None:
                if chat_thread.active_document_id != document_id:
                    chat_thread.active_document_id = document_id
                    db.commit()

        collector = ChatbotContext()
        memory = ChatbotMemory()
        confirmation = ChatbotConfirmation()

        if "confirmation_id" in data:

            confirmation_id = data.get("confirmation_id")
            approved = data.get("approved")

            if (
                type(confirmation_id) is not int
                or type(approved) is not bool
            ):
                return jsonify({
                    "success": False,
                    "error": "Invalid confirmation request"
                }), 400

            try:
                result = confirmation.resolve(
                    db=db,
                    project_id=project_id,
                    user_id=user_id,
                    confirmation_id=confirmation_id,
                    approved=approved
                )

                if result.get("success"):
                    memory.save_conversation(
                        db=db,
                        thread_id=thread_id,
                        project_id=project_id,
                        user_id=user_id,
                        question=(
                            "Confirm revision"
                            if approved
                            else "Cancel revision"
                        ),
                        response=result["response"]
                    )

                return jsonify(result)

            except ValueError as error:
                db.rollback()

                return jsonify({
                    "success": False,
                    "error": str(error)
                }), 400

        # Automatic progress tracking
        progress_handler = ChatbotProgress()

        project_progress = progress_handler.get_project_tasks(
            db=db,
            project_id=project_id,
            user_id=project_owner_id
        )

        tasks = project_progress["tasks"]
        
        context = collector.collect(
            db=db,
            project_id=project_id,
            user_id=project_owner_id
        )





        context["project_progress"] = project_progress
        recent_history = memory.load_history(
            db=db,
            thread_id=thread_id,
            project_id=project_id,
            user_id=user_id,
            limit=10
        )

        resolved_instruction = question
        router_tokens = {}

        try:
            router = ChatbotIntentRouter()
            intent = router.identify_intent(
                message=question,
                project_context={
                    "title": context["title"],
                    "domain": context["domain"],
                    "raw_description": context["raw_description"],
                    "technology_stack": context.get(
                        "technology_stack_report"
                    ),
                    "timeline": context.get("timeline"),
                    "tasks": tasks,
                    "active_document_id": document_id
                },
                history=recent_history
            )
            router_tokens = getattr(router, "last_token_usage", {}) or {}

            action = intent.get("action")

            resolved_instruction = intent.get(
                "instruction", question
            )

            print("Gemini intent result:", intent)

        except Exception:
            app.logger.exception("Intent routing failed")
            action = "routing_failed"
        if action == "routing_failed":

            return jsonify({
                "success": True,
                "response": (
                    "I am temporarily unable to process "
                    "your request because the AI service "
                    "is unavailable. No project changes "
                    "have been made. Please try again shortly."
                ),
                "requires_confirmation": False
            })

        controller = ChatbotAgentController()
        if action == "reopen_tasks":

            matcher = ChatbotTaskMatcher()

            task_ids = matcher.identify_reopened_tasks(
                message=resolved_instruction,
                tasks=tasks
            )

            if not task_ids:
                return jsonify({
                    "success": True,
                    "response": (
                        "Could you clarify which completed "
                        "task you want to mark as pending?"
                    )
                })

            selected_tasks = [
                task["task_title"]
                for task in tasks
                if task["id"] in task_ids
            ]

            result = {
                "report_type": "reopen_tasks",
                "report": {
                    "task_ids": task_ids,
                    "tasks_to_reopen": selected_tasks
                },
                "requires_confirmation": True
            }

            confirmation_id = confirmation.create_pending(
                db=db,
                project_id=project_id,
                user_id=user_id,
                result=result,
                instruction=question
            )

            output = {
                "success": True,
                "response": (
                    "I have identified the completed tasks "
                    "you want to reopen. Please confirm "
                    "before I update your progress tracker."
                ),
                "requires_confirmation": True,
                "confirmation_id": confirmation_id,
                "report_type": "reopen_tasks",
                "preview": {
                    "Tasks to mark as pending": selected_tasks
                }
            }

            memory.save_conversation(
                db=db,
                        thread_id=thread_id,
                project_id=project_id,
                user_id=user_id,
                question=question,
                response=output["response"],
                actions=output
            )

            return jsonify(output)
        if action in controller.handlers:

            try:
                if action == "generate_documentation":

                    progress_records = (
                        db.query(ProgressUpdate)
                        .filter(
                            ProgressUpdate.project_id == project_id
                        )
                        .order_by(
                            ProgressUpdate.created_at.desc(),
                            ProgressUpdate.id.desc()
                        )
                        .limit(50)
                        .all()
                    )

                    context["weekly_progress_reports"] = [
                        {
                            "week_number": update.week_number,
                            "completed_summary": update.completed_summary or "",
                            "pending_summary": update.pending_summary or "",
                            "challenges": update.challenges or "",
                            "student_comments": update.student_comments or "",
                            "recorded_at": (
                                update.created_at.isoformat()
                                if update.created_at else None
                            )
                        }
                        for update in reversed(progress_records)
                    ]

                result = controller.execute(
                    action=action,
                    instruction=resolved_instruction,
                    project=context,
                    tasks=tasks,
                    document_type=intent.get("document_type"),
                    output_format=intent.get("output_format")
                )
                if result.get("requires_confirmation"):

                    confirmation_id = confirmation.create_pending(
                        db=db,
                        project_id=project_id,
                        user_id=user_id,
                        result=result,
                        instruction=question
                    )

                    related_reports = result.get(
                        "related_reports", {}
                    )

                    impact_analysis = result.get(
                        "impact_analysis", {}
                    )

                    response = (
                        "I have prepared the requested revision "
                        "and reviewed its impact on your project. "
                        "Please review all proposed changes "
                        "before confirming."
                    )

                    if impact_analysis.get("pending_reviews"):
                        response += (
                            "\n\nSome affected components require "
                            "further review and will not be "
                            "automatically updated."
                        )

                    output = {
                        "success": True,
                        "response": response,
                        "requires_confirmation": True,
                        "confirmation_id": confirmation_id,
                        "report_type": result["report_type"],
                        "preview": result["report"],
                        "related_reports": related_reports,
                        "impact_analysis": impact_analysis
                    }
               
                elif result["action"] == "generate_documentation":

                    document = result["report"]
                    doc_type = document["document_type"]

                    db.add(AgentLog(
                        project_idea_id=project_id,
                        agent_name=(
                            f"Documentation Generation Agent: {doc_type}"
                        ),
                        prompt_used=question,
                        thought_process="Generated through mentor chatbot",
                        response_payload=json.dumps(document)
                    ))

                    import re

                    pdf_requested = (
                        result.get("output_format") == "pdf"
                    )

                    if pdf_requested:

                        response = (
                            f"I have generated your "
                            f"{doc_type.replace('_', ' ')}. "
                            "You can download it as a PDF."
                        )

                        output = {
                            "success": True,
                            "response": response,
                            "document": document,
                            "document_type": doc_type,
                            "pdf_url": (
                                f"/api/project/{project_id}/"
                                f"documentation/{doc_type}/pdf"
                            )
                        }

                    else:

                        response = document["content_markdown"]

                        output = {
                            "success": True,
                            "response": response
                        }


                else:

                    response = result.get(
                        "message",
                        "Please clarify your request."
                    )

                    output = {
                        "success": True,
                        "response": response
                    }

                report_tokens = (
                    (result.get("report") or {}).get("token_usage")
                    if isinstance(result.get("report"), dict) else None
                )
                turn_tokens = merge_token_usage(router_tokens, report_tokens or {})

                memory.save_conversation(
                    db=db,
                    thread_id=thread_id,
                    project_id=project_id,
                    user_id=user_id,
                    question=question,
                    response=response,
                    actions=output,
                    token_usage=turn_tokens,
                )

                output["token_usage"] = turn_tokens
                output["token_totals"] = memory.summarize_tokens(
                    db=db, project_id=project_id, user_id=user_id, thread_id=thread_id
                )

                return jsonify(output)

            except Exception:
                db.rollback()
                app.logger.exception("Chatbot agent execution failed")

                return jsonify({
                    "success": False,
                    "error": (
                        "Unable to process the requested action. "
                        "Please try again."
                    )
                }), 502

        if action in {
            "out_of_scope",
            "clarification_required",
            "revise_risk",
            "revise_learning_path"
        }:

            messages = {
                "out_of_scope": (
                    "I can assist you with your academic project "
                    "and related technical guidance."
                ),
                "clarification_required": (
                    "Please clarify your request or request "
                    "one modification at a time."
                ),
                "revise_risk": (
                    "Automatic risk revision is not currently supported."
                ),
                "revise_learning_path": (
                    "I can recommend learning resources, but automatic "
                    "learning path updates are not currently supported."
                )
            }

            response = messages[action]

            memory.save_conversation(
                db=db,
                thread_id=thread_id,
                project_id=project_id,
                user_id=user_id,
                question=question,
                response=response,
                token_usage=router_tokens,
            )

            token_totals = memory.summarize_tokens(
                db=db, project_id=project_id, user_id=user_id, thread_id=thread_id
            )

            return jsonify({
                "success": True,
                "response": response,
                "token_usage": router_tokens,
                "token_totals": token_totals,
            })

        if action == "update_progress":
            matcher = ChatbotTaskMatcher()
            updates = matcher.identify_status_updates(resolved_instruction, tasks)
            result = progress_handler.apply_status_updates(db, project_id, user_id, updates)
            changes = result["changes"]
            if changes:
                lines = ["Your task tracker and weekly reports have been updated."]
                lines.extend(f"- {c['status'].replace('_', ' ').title()}: {c['title']} (Week {c['week']})" for c in changes)
                lines.append(f"Overall progress: {result['progress']['completion_percentage']}%.")
                response = "\n".join(lines)
            else:
                response = "I couldn't identify a new, clear task status change. Please mention the task name and whether it is completed or in progress."
            turn_tokens = merge_token_usage(
                router_tokens, getattr(matcher, "last_token_usage", {}) or {}
            )
            memory.save_conversation(
                db=db, thread_id=thread_id, project_id=project_id,
                user_id=user_id, question=question, response=response,
                token_usage=turn_tokens,
            )
            token_totals = memory.summarize_tokens(
                db=db, project_id=project_id, user_id=user_id, thread_id=thread_id
            )
            return jsonify({
                "success": True,
                "response": response,
                "progress_updated": bool(changes),
                "progress": result["progress"],
                "token_usage": turn_tokens,
                "token_totals": token_totals,
            })

        # Milestone 3 Task #3: detect delays/blockers/replan check-in messages
        plan_adjustment = None
        q_lower = question.lower()
        replan_triggers = (
            "blocked", "blocker", "stuck", "delay", "delayed",
            "behind schedule", "fell behind", "adjust plan",
            "adjust timeline", "replan", "reschedule",
            "extend deadline", "extend timeline", "cannot finish",
        )
        if (
            isinstance(project.timeline, dict)
            and project.timeline.get("weeks")
            and any(term in q_lower for term in replan_triggers)
        ):
            try:
                pending_weeks = [
                    t.get("week_number")
                    for t in (tasks or [])
                    if t.get("status") != "completed" and isinstance(t.get("week_number"), int)
                ]
                active_week = min(pending_weeks) if pending_weeks else 1
                force_replan = any(
                    term in q_lower
                    for term in ("replan", "adjust plan", "adjust timeline", "reschedule")
                )
                plan_adjustment = apply_plan_adjustment(
                    db=db,
                    project=project,
                    user=user,
                    trigger_source="chatbot_checkin",
                    latest_update={
                        "week_number": active_week,
                        "completed_summary": "",
                        "pending_summary": "",
                        "challenges": question,
                        "student_comments": question,
                    },
                    force_adjust=force_replan,
                )
                db.commit()
            except Exception as adj_err:
                db.rollback()
                app.logger.warning("Chatbot adaptive replan check skipped: %s", adj_err)

        context = collector.collect(
            db=db,
            project_id=project_id,
            user_id=project_owner_id
        )
        context["uploaded_documents"] = selected_documents
        context["active_document_id"] = document_id

        context["project_progress"] = project_progress
        history = memory.load_history(
            db=db,
            thread_id=thread_id,
            project_id=project_id,
            user_id=user_id
        )

        chatbot = MentorChatbotAgent()

        response = chatbot.chat(
            question=question,
            project_context=context,
            history=history
        )

        chat_tokens = merge_token_usage(
            router_tokens,
            chatbot.last_token_usage or {},
            (plan_adjustment or {}).get("token_usage") or {},
        )
        if (chatbot.last_token_usage or {}).get("model"):
            chat_tokens["model"] = chatbot.last_token_usage["model"]

        memory.save_conversation(
            db=db,
            thread_id=thread_id,
            project_id=project_id,
            user_id=user_id,
            question=question,
            response=response,
            token_usage=chat_tokens,
        )

        log_token_usage(
            db,
            user_id=user_id,
            role=user.role or "student",
            feature_name="Mentor Chatbot",
            token_usage=chat_tokens,
            prompt_preview=question,
            project_id=project_id,
        )
        db.commit()

        token_totals = memory.summarize_tokens(
            db=db, project_id=project_id, user_id=user_id, thread_id=thread_id
        )

        return jsonify({
            "success": True,
            "response": response,
            "token_usage": chat_tokens,
            "token_totals": token_totals,
            "plan_adjustment": plan_adjustment,
        })

    except Exception:
        db.rollback()
        app.logger.exception("Mentor chatbot failed")

        return jsonify({
            "success": False,
            "error": "Unable to process your message"
        }), 500

    finally:
        db.close()

@app.route(
    "/api/project/<int:project_id>/chat/weekly-checkin",
    methods=["POST"]
)
def mentor_weekly_checkin(project_id):

    db = SessionLocal()

    try:
        user = get_session_user(db)

        if not user:
            return jsonify({
                "success": False,
                "error": "Please log in"
            }), 401

        project = _get_accessible_project(db, project_id, user)

        if not project:
            return jsonify({
                "success": False,
                "error": "Project not found"
            }), 404

        project_owner_id = project.user_id

        message = ChatbotWeeklyCheckin().generate_if_due(
            db=db,
            project_id=project_id,
            user_id=user.id
        )

        return jsonify({
            "success": True,
            "generated": message is not None
        })

    except Exception:

        db.rollback()

        app.logger.exception(
            "Weekly check-in failed"
        )

        return jsonify({
            "success": False,
            "error": "Unable to generate weekly check-in"
        }), 500

    finally:
        db.close()
@app.route(
    "/api/project/<int:project_id>/chat/history",
    methods=["GET"]
)
def mentor_chat_history(project_id):

    db = SessionLocal()

    try:
        user = get_session_user(db)

        if not user:
            return jsonify({
                "success": False,
                "error": "Please log in"
            }), 401

        project = _get_accessible_project(db, project_id, user)

        if not project:
            return jsonify({
                "success": False,
                "error": "Project not found"
            }), 404

        project_owner_id = project.user_id

        memory = ChatbotMemory()

        history = memory.load_history(
            db=db,
            project_id=project_id,
            user_id=user.id,
            limit=None
        )

        message_actions = memory.load_message_actions(
            db=db,
            project_id=project_id,
            user_id=user.id
        )

        for message in history:
            message["actions"] = message_actions.get(
                message["id"]
            )

        token_totals = memory.summarize_tokens(
            db=db,
            project_id=project_id,
            user_id=user.id,
        )

        return jsonify({
            "success": True,
            "history": history,
            "token_totals": token_totals,
        })

    except Exception:
        app.logger.exception("Chat history retrieval failed")

        return jsonify({
            "success": False,
            "error": "Unable to retrieve chat history"
        }), 500

    finally:
        db.close()

@app.route("/project/<int:project_id>/chatbot")
def chatbot_page(project_id):

    db = SessionLocal()

    try:
        user = get_session_user(db)

        if not user:
            abort(401)

        project = _get_accessible_project(db, project_id, user)

        if not project:
            abort(404)

        return render_template(
            "chatbot.html",
            project=project
        )

    finally:
        db.close()

@app.route("/api/project/<int:project_id>/chat/upload", methods=["POST"])
def upload_chatbot_pdf(project_id):

    db = SessionLocal()

    try:
        user = get_session_user(db)

        if not user:
            return jsonify({
                "success": False,
                "error": "Please log in"
            }), 401

        project = _get_accessible_project(db, project_id, user)

        if not project:
            return jsonify({
                "success": False,
                "error": "Project not found"
            }), 404

        project_owner_id = project.user_id

        if request.content_length and request.content_length > 11 * 1024 * 1024:
            return jsonify({
                "success": False,
                "error": "File is too large"
            }), 413

        file = request.files.get("file")

        if not file or not file.filename:
            return jsonify({
                "success": False,
                "error": "Please select a PDF file"
            }), 400

        processor = ChatbotPDF()

        result = processor.process_pdf(
            file=file,
            user_id=project_owner_id,
            project_id=project_id
        )

        return jsonify({
            "success": True,
            "document": result,
            "message": "PDF uploaded successfully"
        })

    except ValueError as error:
        return jsonify({
            "success": False,
            "error": str(error)
        }), 400

    except Exception:
        app.logger.exception("Chatbot PDF upload failed")

        return jsonify({
            "success": False,
            "error": "Unable to process PDF"
        }), 500

    finally:
        db.close()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print("\n==================================================================")
    print(" Mentora AI - Academic Project Mentorship Platform")
    print(f" Running on http://127.0.0.1:{port}")
    print("==================================================================\n")
    app.run(host="127.0.0.1", port=port, debug=True)
