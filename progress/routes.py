import json
from datetime import datetime

from flask import Blueprint, request, jsonify, session, current_app
from sqlalchemy.exc import IntegrityError

from database import SessionLocal
from agents.chatbot_activity import record_chatbot_activity
from models import AgentLog, PlanAdjustment, ProgressUpdate, ProjectIdea, ProjectTask, User


progress_bp = Blueprint("progress", __name__)


def _get_orchestrator():
    from agents.orchestrator import AgentOrchestrator

    orch = current_app.config.get("ADAPTIVE_ORCHESTRATOR")
    if orch is None:
        orch = AgentOrchestrator(mode="local")
    return orch


def get_current_user(db):
    user_id = session.get("user_id")

    if not user_id:
        return None

    return db.query(User).filter_by(id=user_id).first()


def get_owned_project(db, project_id, user):
    return db.query(ProjectIdea).filter_by(
        id=project_id,
        user_id=user.id
    ).first()


def sync_timeline_tasks(db, project):
    """
    Synchronize timeline tasks with ProjectTask records.
    Existing task statuses are preserved.
    """

    timeline = project.timeline

    if not isinstance(timeline, dict):
        return

    weeks = timeline.get("weeks", [])

    for week in weeks:

        if not isinstance(week, dict):
            continue

        week_number = week.get("week_number")

        if not isinstance(week_number, int):
            continue

        tasks = week.get("tasks", [])

        if not isinstance(tasks, list):
            continue

        for task_index, task_title in enumerate(tasks):

            if not isinstance(task_title, str) or not task_title.strip():
                continue

            existing_task = db.query(ProjectTask).filter_by(
                project_id=project.id,
                week_number=week_number,
                task_index=task_index
            ).first()

            if existing_task:
                continue

            db.add(ProjectTask(
                project_id=project.id,
                week_number=week_number,
                task_index=task_index,
                task_title=task_title.strip(),
                status="pending"
            ))

    db.flush()


def calculate_progress(tasks):
    total_tasks = len(tasks)

    if total_tasks == 0:
        return {
            "total_tasks": 0,
            "completed_tasks": 0,
            "in_progress_tasks": 0,
            "pending_tasks": 0,
            "completion_percentage": 0
        }

    completed = sum(
        1 for task in tasks
        if task.status == "completed"
    )

    in_progress = sum(
        1 for task in tasks
        if task.status == "in_progress"
    )

    pending = total_tasks - completed - in_progress

    return {
        "total_tasks": total_tasks,
        "completed_tasks": completed,
        "in_progress_tasks": in_progress,
        "pending_tasks": pending,
        "completion_percentage": round(
            completed / total_tasks * 100, 2
        )
    }


def _serialize_task(task):
    return {
        "id": task.id,
        "week_number": task.week_number,
        "task_index": task.task_index,
        "task_title": task.task_title,
        "status": task.status,
        "completed_at": (
            task.completed_at.isoformat()
            if task.completed_at else None
        ),
    }


def _resync_adjusted_tasks(db, project):
    """Preserve completed ProjectTask rows while regenerating pending/in-progress tasks."""
    timeline = project.timeline
    if not isinstance(timeline, dict):
        return []

    existing = db.query(ProjectTask).filter_by(project_id=project.id).all()
    completed_keys = set()
    completed_titles = set()

    for t in existing:
        if t.status == "completed":
            completed_keys.add((t.week_number, t.task_index))
            completed_titles.add((t.week_number, (t.task_title or "").strip().lower()))
        else:
            db.delete(t)
    db.flush()

    for week in timeline.get("weeks", []) or []:
        if not isinstance(week, dict):
            continue
        wk = week.get("week_number")
        if not isinstance(wk, int):
            continue
        used_indices = {idx for (w, idx) in completed_keys if w == wk}
        next_idx = 0
        for raw_title in week.get("tasks", []) or []:
            if not isinstance(raw_title, str) or not raw_title.strip():
                continue
            title = raw_title.strip()
            if (wk, title.lower()) in completed_titles:
                continue
            while next_idx in used_indices:
                next_idx += 1
            used_indices.add(next_idx)
            db.add(ProjectTask(
                project_id=project.id,
                week_number=wk,
                task_index=next_idx,
                task_title=title,
                status="pending",
            ))
            next_idx += 1

    db.flush()
    return db.query(ProjectTask).filter_by(
        project_id=project.id
    ).order_by(
        ProjectTask.week_number,
        ProjectTask.task_index
    ).all()


def apply_plan_adjustment(
    db,
    project,
    user,
    trigger_source="weekly_update",
    latest_update=None,
    force_adjust=False,
    orchestrator=None,
):
    """Run AdaptivePlannerAgent against current tasks/updates and persist timeline changes."""
    if not isinstance(project.timeline, dict) or not project.timeline.get("weeks"):
        return {
            "adjustment_applied": False,
            "schedule_health": "Not Scheduled",
            "trigger_reason": "No baseline timeline exists yet for this project.",
            "changes_made": [],
            "blockers_identified": [],
            "mitigation_actions": [],
            "token_usage": {},
        }

    sync_timeline_tasks(db, project)
    tasks = db.query(ProjectTask).filter_by(
        project_id=project.id
    ).order_by(
        ProjectTask.week_number,
        ProjectTask.task_index
    ).all()

    task_dicts = [_serialize_task(t) for t in tasks]
    updates = db.query(ProgressUpdate).filter_by(
        project_id=project.id
    ).order_by(
        ProgressUpdate.created_at.desc()
    ).all()
    update_dicts = [
        {
            "id": u.id,
            "week_number": u.week_number,
            "completed_summary": u.completed_summary,
            "pending_summary": u.pending_summary,
            "challenges": u.challenges,
            "student_comments": u.student_comments,
        }
        for u in updates
    ]

    orch = orchestrator or _get_orchestrator()
    student_skills = user.skills if user and isinstance(user.skills, list) else []
    previous_timeline = project.timeline or {}
    project_dict = project.to_dict()

    result = orch.adjust_project_plan(
        project=project_dict,
        tasks=task_dicts,
        progress_updates=update_dicts,
        latest_update=latest_update,
        student_skills=student_skills,
        risk_report=project.risk_assessment or {},
        force_adjust=force_adjust,
    )

    adjustment_record = None
    token_usage = result.get("token_usage") or {}
    if result.get("adjustment_applied") and isinstance(result.get("adjusted_timeline"), dict):
        project.timeline = result["adjusted_timeline"]
        _resync_adjusted_tasks(db, project)

        week_num = (
            latest_update.get("week_number")
            if isinstance(latest_update, dict) and isinstance(latest_update.get("week_number"), int)
            else int((result.get("signals") or {}).get("current_week", 1) or 1)
        )
        adj = PlanAdjustment(
            project_id=project.id,
            trigger_source=trigger_source,
            week_number=week_num,
            schedule_health=result.get("schedule_health", "At Risk"),
            trigger_reason=result.get("trigger_reason", ""),
            blockers_json=json.dumps(result.get("blockers_identified", [])),
            mitigations_json=json.dumps(result.get("mitigation_actions", [])),
            changes_json=json.dumps(result.get("changes_made", [])),
            previous_timeline_json=json.dumps(previous_timeline),
            adjusted_timeline_json=json.dumps(result["adjusted_timeline"]),
            token_usage_json=json.dumps(token_usage),
        )
        db.add(adj)
        db.flush()
        adjustment_record = adj.to_dict()

        record_chatbot_activity(
            db,
            project.id,
            user.id,
            "progress",
            f"Adaptive plan adjusted ({result.get('schedule_health', 'At Risk')}): {(result.get('trigger_reason') or '')[:140]}",
        )

    if result.get("adjustment_applied") or token_usage.get("total_tokens", 0) > 0:
        from agents.token_tracker import log_token_usage

        db.add(AgentLog(
            project_idea_id=project.id,
            agent_name="Adaptive Planner Agent",
            prompt_used=f"Trigger: {trigger_source} | Health: {result.get('schedule_health', '')}",
            thought_process=result.get("trigger_reason", "Evaluated project progress."),
            response_payload=json.dumps(result, ensure_ascii=False, default=str),
            token_usage=token_usage,
        ))
        log_token_usage(
            db,
            user_id=user.id,
            role=user.role or "student",
            feature_name="Adaptive Plan Adjustment",
            token_usage=token_usage,
            prompt_preview=(latest_update or {}).get("challenges") or trigger_source,
            project_id=project.id,
        )

    if adjustment_record:
        result["saved_adjustment"] = adjustment_record
    return result


@progress_bp.route(
    "/api/project/<int:project_id>/progress",
    methods=["GET"]
)
def get_project_progress(project_id):

    db = SessionLocal()

    try:
        user = get_current_user(db)

        if not user:
            return jsonify({
                "success": False,
                "error": "Please sign in first."
            }), 401

        project = get_owned_project(db, project_id, user)

        if not project:
            return jsonify({
                "success": False,
                "error": "Project not found."
            }), 404

        sync_timeline_tasks(db, project)
        db.commit()

        tasks = db.query(ProjectTask).filter_by(
            project_id=project.id
        ).order_by(
            ProjectTask.week_number,
            ProjectTask.task_index
        ).all()

        updates = db.query(ProgressUpdate).filter_by(
            project_id=project.id
        ).order_by(
            ProgressUpdate.created_at.desc()
        ).all()

        orch = _get_orchestrator()
        task_dicts = [_serialize_task(t) for t in tasks]
        update_dicts = [
            {
                "id": u.id,
                "week_number": u.week_number,
                "completed_summary": u.completed_summary,
                "pending_summary": u.pending_summary,
                "challenges": u.challenges,
                "student_comments": u.student_comments,
            }
            for u in updates
        ]
        signals = orch.adaptive_planner_agent.assess_progress_signals(
            timeline=project.timeline or {},
            tasks=task_dicts,
            progress_updates=update_dicts,
        )

        adjustments = db.query(PlanAdjustment).filter_by(
            project_id=project.id
        ).order_by(
            PlanAdjustment.created_at.desc()
        ).all()

        return jsonify({
            "success": True,
            "project_id": project.id,
            "project_title": project.title,
            "progress": calculate_progress(tasks),
            "schedule_health": signals.get("schedule_health", "On Track"),
            "signals": signals,
            "tasks": task_dicts,
            "plan_adjustments": [a.to_dict() for a in adjustments],
        })

    except Exception:
        db.rollback()
        return jsonify({
            "success": False,
            "error": "Unable to retrieve project progress."
        }), 500

    finally:
        db.close()


@progress_bp.route(
    "/api/project/<int:project_id>/tasks/<int:task_id>",
    methods=["PATCH"]
)
def update_task_status(project_id, task_id):

    db = SessionLocal()

    try:
        user = get_current_user(db)

        if not user:
            return jsonify({
                "success": False,
                "error": "Please sign in first."
            }), 401

        project = get_owned_project(db, project_id, user)

        if not project:
            return jsonify({
                "success": False,
                "error": "Project not found."
            }), 404

        data = request.get_json(silent=True) or {}
        new_status = data.get("status")

        allowed_statuses = {
            "pending",
            "in_progress",
            "completed"
        }

        if new_status not in allowed_statuses:
            return jsonify({
                "success": False,
                "error": "Invalid task status."
            }), 400

        task = db.query(ProjectTask).filter_by(
            id=task_id,
            project_id=project.id
        ).first()

        if not task:
            return jsonify({
                "success": False,
                "error": "Task not found."
            }), 404

        if task.status != new_status:
            task.status = new_status
            task.completed_at = datetime.utcnow() if new_status == "completed" else None
            record_chatbot_activity(
                db, project.id, user.id, "progress",
                f"Task status changed to {new_status.replace('_', ' ')}: {task.task_title}"
            )
        db.commit()
        db.refresh(task)

        tasks = db.query(ProjectTask).filter_by(
            project_id=project.id
        ).all()

        return jsonify({
            "success": True,
            "message": "Task status updated successfully.",
            "task": {
                "id": task.id,
                "status": task.status,
                "completed_at": (
                    task.completed_at.isoformat()
                    if task.completed_at else None
                )
            },
            "progress": calculate_progress(tasks)
        })

    except Exception:
        db.rollback()
        return jsonify({
            "success": False,
            "error": "Unable to update task status."
        }), 500

    finally:
        db.close()
# ============================================================
# WEEKLY PROGRESS REPORT APIs
# ============================================================

@progress_bp.route(
    "/api/project/<int:project_id>/progress-updates",
    methods=["POST"]
)
def submit_progress_update(project_id):

    db = SessionLocal()

    try:
        user = get_current_user(db)

        if not user:
            return jsonify({
                "success": False,
                "error": "Please sign in first."
            }), 401

        project = get_owned_project(db, project_id, user)

        if not project:
            return jsonify({
                "success": False,
                "error": "Project not found."
            }), 404

        data = request.get_json(silent=True) or {}

        week_number = data.get("week_number")

        if (
            not isinstance(week_number, int)
            or isinstance(week_number, bool)
            or week_number < 1
        ):
            return jsonify({
                "success": False,
                "error": "A valid week number is required."
            }), 400

        completed_summary = data.get("completed_summary", "")
        pending_summary = data.get("pending_summary", "")
        challenges = data.get("challenges", "")
        student_comments = data.get("student_comments", "")

        fields = {
            "completed_summary": completed_summary,
            "pending_summary": pending_summary,
            "challenges": challenges,
            "student_comments": student_comments
        }

        if not all(isinstance(value, str) for value in fields.values()):
            return jsonify({
                "success": False,
                "error": "Progress report fields must contain text."
            }), 400

        if not completed_summary.strip():
            return jsonify({
                "success": False,
                "error": "Please describe the work you completed."
            }), 400

        update = ProgressUpdate(
            project_id=project.id,
            week_number=week_number,
            completed_summary=completed_summary.strip(),
            pending_summary=pending_summary.strip(),
            challenges=challenges.strip(),
            student_comments=student_comments.strip()
        )

        db.add(update)
        db.flush()

        latest_update_dict = {
            "id": update.id,
            "project_id": update.project_id,
            "week_number": update.week_number,
            "completed_summary": update.completed_summary,
            "pending_summary": update.pending_summary,
            "challenges": update.challenges,
            "student_comments": update.student_comments,
        }

        auto_adjust = bool(data.get("auto_adjust", True))
        force_adjust = bool(data.get("force_adjust", False))
        plan_adjustment = None
        if auto_adjust:
            try:
                plan_adjustment = apply_plan_adjustment(
                    db=db,
                    project=project,
                    user=user,
                    trigger_source="weekly_update",
                    latest_update=latest_update_dict,
                    force_adjust=force_adjust,
                )
            except Exception as adj_err:
                current_app.logger.warning(
                    "Adaptive plan adjustment skipped on weekly update: %s",
                    adj_err,
                )
                plan_adjustment = {
                    "adjustment_applied": False,
                    "schedule_health": "Review Suggested",
                    "trigger_reason": str(adj_err),
                    "changes_made": [],
                }

        db.commit()
        db.refresh(update)

        tasks = db.query(ProjectTask).filter_by(
            project_id=project.id
        ).order_by(
            ProjectTask.week_number,
            ProjectTask.task_index
        ).all()

        return jsonify({
            "success": True,
            "message": (
                "Weekly progress submitted and project plan adjusted by AI Mentor."
                if plan_adjustment and plan_adjustment.get("adjustment_applied")
                else "Weekly progress submitted successfully."
            ),
            "progress_update": {
                "id": update.id,
                "project_id": update.project_id,
                "week_number": update.week_number,
                "completed_summary": update.completed_summary,
                "pending_summary": update.pending_summary,
                "challenges": update.challenges,
                "student_comments": update.student_comments,
                "created_at": update.created_at.isoformat()
            },
            "plan_adjustment": plan_adjustment,
            "timeline": project.timeline,
            "progress": calculate_progress(tasks),
            "tasks": [_serialize_task(t) for t in tasks],
            "token_usage": (plan_adjustment or {}).get("token_usage", {}),
        }), 201

    except Exception:
        db.rollback()
        current_app.logger.exception("Failed to submit weekly progress")

        return jsonify({
            "success": False,
            "error": "Unable to submit weekly progress."
        }), 500

    finally:
        db.close()


@progress_bp.route(
    "/api/project/<int:project_id>/progress-updates",
    methods=["GET"]
)
def get_progress_updates(project_id):

    db = SessionLocal()

    try:
        user = get_current_user(db)

        if not user:
            return jsonify({
                "success": False,
                "error": "Please sign in first."
            }), 401

        project = get_owned_project(db, project_id, user)

        if not project:
            return jsonify({
                "success": False,
                "error": "Project not found."
            }), 404

        updates = db.query(ProgressUpdate).filter_by(
            project_id=project.id
        ).order_by(
            ProgressUpdate.created_at.desc()
        ).all()

        return jsonify({
            "success": True,
            "project_id": project.id,
            "total_updates": len(updates),
            "updates": [
                {
                    "id": update.id,
                    "week_number": update.week_number,
                    "completed_summary": update.completed_summary,
                    "pending_summary": update.pending_summary,
                    "challenges": update.challenges,
                    "student_comments": update.student_comments,
                    "created_at": (
                        update.created_at.isoformat()
                        if update.created_at else None
                    )
                }
                for update in updates
            ]
        })

    except Exception:
        current_app.logger.exception("Failed to retrieve progress updates")

        return jsonify({
            "success": False,
            "error": "Unable to retrieve progress updates."
        }), 500

    finally:
        db.close()


@progress_bp.route(
    "/api/project/<int:project_id>/progress/adjust-plan",
    methods=["POST"]
)
def adjust_project_plan_route(project_id):
    """Evaluate student progress signals and adjust remaining weeks via AdaptivePlannerAgent."""
    db = SessionLocal()

    try:
        user = get_current_user(db)
        if not user:
            return jsonify({"success": False, "error": "Please sign in first."}), 401

        project = get_owned_project(db, project_id, user)
        if not project:
            return jsonify({"success": False, "error": "Project not found."}), 404

        data = request.get_json(silent=True) or {}
        force_adjust = bool(data.get("force_adjust", True))
        custom_note = (data.get("reason") or "").strip()

        latest_update = None
        if custom_note:
            latest_update = {
                "week_number": data.get("week_number") or 1,
                "completed_summary": "",
                "pending_summary": "",
                "challenges": custom_note,
                "student_comments": custom_note,
            }

        result = apply_plan_adjustment(
            db=db,
            project=project,
            user=user,
            trigger_source=data.get("trigger_source") or "manual_replan",
            latest_update=latest_update,
            force_adjust=force_adjust,
        )
        db.commit()

        tasks = db.query(ProjectTask).filter_by(
            project_id=project.id
        ).order_by(
            ProjectTask.week_number,
            ProjectTask.task_index
        ).all()

        return jsonify({
            "success": True,
            "project_id": project.id,
            "plan_adjustment": result,
            "timeline": project.timeline,
            "progress": calculate_progress(tasks),
            "tasks": [_serialize_task(t) for t in tasks],
            "token_usage": result.get("token_usage", {}),
        })

    except Exception as exc:
        db.rollback()
        current_app.logger.exception("Failed to adjust project plan")
        return jsonify({
            "success": False,
            "error": f"Unable to adjust project plan: {exc}"
        }), 500

    finally:
        db.close()


@progress_bp.route(
    "/api/project/<int:project_id>/plan-adjustments",
    methods=["GET"]
)
def get_plan_adjustments(project_id):
    """Return adaptive plan adjustment history for the owned project."""
    db = SessionLocal()

    try:
        user = get_current_user(db)
        if not user:
            return jsonify({"success": False, "error": "Please sign in first."}), 401

        project = get_owned_project(db, project_id, user)
        if not project:
            return jsonify({"success": False, "error": "Project not found."}), 404

        adjustments = db.query(PlanAdjustment).filter_by(
            project_id=project.id
        ).order_by(
            PlanAdjustment.created_at.desc()
        ).all()

        return jsonify({
            "success": True,
            "project_id": project.id,
            "adjustments": [a.to_dict() for a in adjustments],
        })

    except Exception:
        current_app.logger.exception("Failed to load plan adjustments")
        return jsonify({
            "success": False,
            "error": "Unable to retrieve plan adjustments."
        }), 500

    finally:
        db.close()