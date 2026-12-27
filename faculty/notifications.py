"""Dashboard notifications for mentoring messages and supervision requests."""

from flask import Blueprint, current_app, jsonify, render_template, request

from notification_periods import history_period, in_history_period, local_event_date, local_event_label
from database import SessionLocal
from faculty.mentoring import _current
from models import (
    ChatbotActivity, FacultyStudent, MentoringMessage, NotificationReceipt,
    ProjectIdea, ProgressUpdate, SupervisionRequest, User,
)

notifications_bp = Blueprint("notifications", __name__)


def _request_events(db, user, history=False):
    if history:
        rows = db.query(SupervisionRequest).filter(
            getattr(SupervisionRequest, user.role + "_id") == user.id,
            SupervisionRequest.initiated_by == "student",
        ).all()
    elif user.role == "faculty":
        rows = db.query(SupervisionRequest).filter_by(
            faculty_id=user.id, initiated_by="student", status="pending"
        ).all()
    else:
        rows = db.query(SupervisionRequest).filter(
            SupervisionRequest.student_id == user.id,
            SupervisionRequest.initiated_by == "student",
            SupervisionRequest.status.in_(("accepted", "declined")),
        ).all()
    seen = {r.event_key for r in db.query(NotificationReceipt).filter_by(user_id=user.id)}
    events = []
    for row in rows:
        key = f"request:{row.id}:{row.status}"
        if key in seen and not history:
            continue
        other_id = row.student_id if user.role == "faculty" else row.faculty_id
        other = db.query(User).filter_by(id=other_id).first()
        name = other.name if other else "Mentor"
        title = (f"{name} requested supervision" if user.role == "faculty"
                 else f"{name} {row.status} your request")
        if history:
            title = f"Supervision with {name} - {row.status}"
        events.append({
            "key": key, "type": "request", "read": key in seen or (
                history and ((user.role == "faculty" and row.status != "pending") or
                             (user.role == "student" and row.status == "pending"))
            ), "title": title, "preview": "Open supervision to view details.",
            "created_at": (row.responded_at or row.created_at).isoformat() + "Z", "href": "/supervision",
        })
    return events


def _activity_events(db, user, history=False):
    seen = {r.event_key for r in db.query(NotificationReceipt).filter_by(user_id=user.id)}
    query = db.query(ChatbotActivity, ProjectIdea.title).join(
        ProjectIdea, ProjectIdea.id == ChatbotActivity.project_id
    )
    if user.role == "student":
        query = query.filter(ChatbotActivity.student_id == user.id)
    else:
        query = query.join(
            FacultyStudent, FacultyStudent.student_id == ChatbotActivity.student_id
        ).filter(FacultyStudent.faculty_id == user.id, ChatbotActivity.kind == "progress")
    events = []
    for activity, title in query.order_by(ChatbotActivity.created_at.desc()).all():
        key = f"activity:{activity.id}"
        if key in seen and not history:
            continue
        weekly = activity.kind == "weekly_checkin"
        if user.role == "faculty":
            href = f"/faculty/students/{activity.student_id}?section=updates&project={activity.project_id}"
        elif weekly:
            href = f"/project/{activity.project_id}/chatbot"
        else:
            href = f"/project/{activity.project_id}/timeline"
        if user.role == "faculty":
            heading = f"Progress updated · {title}"
            preview = ""
            icon = "progress"
        elif weekly:
            heading = f"Weekly check-in · {title}"
            preview = "Your weekly check-in is ready."
            icon = "chatbot"
        else:
            heading = f"Progress updated · {title}"
            preview = activity.summary.removeprefix("Chatbot ")
            icon = "progress"
        events.append({
            "key": key, "type": "activity", "icon": icon, "read": key in seen,
            "title": heading, "preview": preview,
            "created_at": activity.created_at.isoformat() + "Z", "href": href,
        })
    return events


def _weekly_events(db, user, history=False):
    seen = {r.event_key for r in db.query(NotificationReceipt).filter_by(user_id=user.id)}
    query = db.query(ProgressUpdate, ProjectIdea, User).join(
        ProjectIdea, ProjectIdea.id == ProgressUpdate.project_id
    ).join(User, User.id == ProjectIdea.user_id)
    if user.role == "faculty":
        query = query.join(FacultyStudent, FacultyStudent.student_id == User.id).filter(
            FacultyStudent.faculty_id == user.id)
    else:
        query = query.filter(ProjectIdea.user_id == user.id)
    events = []
    for update, project, student in query.order_by(ProgressUpdate.created_at.desc()).all():
        key = f"weekly:{update.id}"
        if key in seen and not history:
            continue
        faculty = user.role == "faculty"
        events.append({
            "key": key, "type": "activity", "icon": "progress", "read": key in seen,
            "title": f"Weekly report · {project.title}",
            "preview": f"{student.name} submitted Week {update.week_number}." if faculty
                       else f"Your Week {update.week_number} report was saved.",
            "created_at": update.created_at.isoformat() + "Z",
            "href": f"/faculty/students/{student.id}?section=updates&project={project.id}"
                    if faculty else f"/project/{project.id}/timeline",
        })
    return events


def _notification_feed(db, user):
    """One ordered feed for the bell and history, including read entries."""
    events = (_request_events(db, user, history=True)
              + _activity_events(db, user, history=True)
              + _weekly_events(db, user, history=True))
    messages = db.query(MentoringMessage).filter(
        getattr(MentoringMessage, user.role + "_id") == user.id,
        MentoringMessage.sender_role != user.role,
    ).all()
    for row in messages:
        other_id = row.student_id if user.role == "faculty" else row.faculty_id
        other = db.query(User).filter_by(id=other_id).first()
        events.append({
            "key": f"message:{row.id}", "type": "message", "read": row.read_at is not None,
            "title": f"Message from {other.name if other else 'Mentor'}",
            "preview": (row.body or "")[:120], "created_at": row.created_at.isoformat() + "Z",
            "href": f"/mentoring?person={other_id}",
        })
    for event in events:
        event["display_date"] = local_event_date(event["created_at"])
        event["display_label"] = local_event_label(event["created_at"])
    return sorted(events, key=lambda event: (event["created_at"], event["key"]), reverse=True)


@notifications_bp.route("/notifications")
def notification_history():
    db = SessionLocal()
    try:
        user = _current(db)
        if not user or user.role not in ("student", "faculty"):
            return "", 302, {"Location": "/"}
        events = _notification_feed(db, user)
        period = history_period(request.args.get("period"), request.args.get("date"))
        events = [event for event in events if in_history_period(event["created_at"], period)]
        size = 30
        page = min(max(1, request.args.get("page", 1, type=int)), max(1, (len(events) + size - 1) // size))
        start = (page - 1) * size
        context = dict(role=user.role, events=events[start:start + size], page=page,
                       has_next=start + size < len(events), period=period)
        if request.args.get("fragment") == "1":
            return jsonify(success=True, html=render_template("partials/notification_history_results.html", **context))
        return render_template("notification_history.html", **context)
    finally:
        db.close()


@notifications_bp.route("/api/notifications")
def notifications():
    db = SessionLocal()
    try:
        user = _current(db)
        if not user or user.role not in ("student", "faculty"):
            return jsonify(success=False, error="Please sign in."), 401
        events = _notification_feed(db, user)
        unread = [event for event in events if not event["read"]]
        return jsonify(success=True,
                       unread_messages=sum(e["type"] == "message" for e in unread),
                       unread_requests=sum(e["type"] == "request" for e in unread),
                       unread_activities=sum(e["type"] == "activity" for e in unread),
                       total=len(unread), items=events[:40])
    finally:
        db.close()


@notifications_bp.route("/api/notifications/checkins", methods=["POST"])
def dashboard_checkins():
    from agents.chatbot_weekly_checkin import ChatbotWeeklyCheckin

    db = SessionLocal()
    try:
        user = _current(db)
        if not user or user.role != "student":
            return jsonify(success=False, error="Student account required."), 403
        project_ids = [row[0] for row in db.query(ProjectIdea.id).filter_by(user_id=user.id)]
        generated = 0
        for project_id in project_ids:
            try:
                message = ChatbotWeeklyCheckin().generate_if_due(db, project_id, user.id)
                generated += int(message is not None)
            except Exception:
                db.rollback()
                current_app.logger.exception("Dashboard chatbot check-in failed")
        return jsonify(success=True, generated=generated)
    finally:
        db.close()


@notifications_bp.route("/api/notifications/seen", methods=["POST"])
def seen():
    db = SessionLocal()
    try:
        user = _current(db)
        if not user or user.role not in ("student", "faculty"):
            return jsonify(success=False, error="Please sign in."), 401
        key = (request.get_json(silent=True) or {}).get("key")
        events = _request_events(db, user) + _activity_events(db, user) + _weekly_events(db, user)
        if key in {event["key"] for event in events}:
            db.add(NotificationReceipt(user_id=user.id, event_key=key))
            db.commit()
        return jsonify(success=True)
    finally:
        db.close()
