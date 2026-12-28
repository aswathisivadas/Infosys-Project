"""Project selection and persistent conversation navigation for the mentor chat."""
from datetime import datetime
from flask import Blueprint, jsonify, request, session
from database import SessionLocal
from models import ChatMessage, ChatThread, ProjectIdea
from agents.chatbot_memory import ChatbotMemory
from chat_titles import conversation_title

chat_workspace_bp = Blueprint("chat_workspace", __name__)


def _title(text):
    words = " ".join((text or "").split()).strip(" .?!")
    if not words:
        return "New conversation"
    if len(words) <= 42:
        return words
    return words[:42].rsplit(" ", 1)[0].rstrip(" ,:;") + "…"


def _project(db, project_id):
    user_id = session.get("user_id")
    return db.query(ProjectIdea).filter_by(id=project_id, user_id=user_id).first() if user_id else None


def _thread_data(thread):
    return {"id": thread.id, "title": thread.title,
            "updated_at": thread.updated_at.isoformat() + "Z"}


def _import_legacy(db, project):
    # Older chats had no thread IDs. Keep them together as one conversation.
    query = db.query(ChatMessage).filter_by(project_idea_id=project.id, user_id=project.user_id)
    old = query.filter(ChatMessage.thread_id.is_(None)).order_by(ChatMessage.id).all()
    if not old:
        return
    thread = db.query(ChatThread).filter_by(
        project_id=project.id, user_id=project.user_id, is_legacy=True
    ).first()
    if not thread:
        first = next((m.content for m in old if m.role == "student"), "Weekly check-ins")
        thread = ChatThread(project_id=project.id, user_id=project.user_id,
                            title=_title(first), is_legacy=True,
                            created_at=old[0].created_at or datetime.utcnow())
        db.add(thread)
        db.flush()
    for message in old:
        message.thread_id = thread.id
    thread.updated_at = max(thread.updated_at or datetime.min,
                            old[-1].created_at or datetime.utcnow())
    db.commit()


@chat_workspace_bp.route("/api/chat-workspace/projects")
def projects():
    db = SessionLocal()
    try:
        user_id = session.get("user_id")
        if not user_id:
            return jsonify(success=False, error="Please sign in."), 401
        rows = db.query(ProjectIdea).filter_by(user_id=user_id).order_by(ProjectIdea.id.desc()).all()
        return jsonify(success=True, projects=[{"id": p.id, "title": p.title} for p in rows])
    finally:
        db.close()


@chat_workspace_bp.route("/api/project/<int:project_id>/chat/threads", methods=["GET", "POST"])
def threads(project_id):
    db = SessionLocal()
    try:
        project = _project(db, project_id)
        if not project:
            return jsonify(success=False, error="Project not found."), 404
        if request.method == "POST":
            title = conversation_title([(request.get_json(silent=True) or {}).get("title") or ""])
            thread = ChatThread(project_id=project.id, user_id=project.user_id, title=title)
            db.add(thread)
            db.commit()
            return jsonify(success=True, thread=_thread_data(thread))
        _import_legacy(db, project)
        rows = db.query(ChatThread).filter_by(project_id=project.id, user_id=project.user_id).order_by(
            ChatThread.updated_at.desc(), ChatThread.id.desc()
        ).all()
        changed = False
        for thread in rows:
            recent = db.query(ChatMessage.content).filter_by(
                thread_id=thread.id, project_idea_id=project.id,
                user_id=project.user_id, role="student"
            ).order_by(ChatMessage.id.desc()).limit(24).all()
            if recent:
                title = conversation_title([row[0] for row in reversed(recent)])
                if title != thread.title:
                    thread.title = title
                    changed = True
        if changed:
            db.commit()
        return jsonify(success=True, threads=[_thread_data(t) for t in rows])
    finally:
        db.close()


@chat_workspace_bp.route("/api/project/<int:project_id>/chat/threads/<int:thread_id>")
def thread_history(project_id, thread_id):
    db = SessionLocal()
    try:
        project = _project(db, project_id)
        thread = db.query(ChatThread).filter_by(
            id=thread_id, project_id=project_id, user_id=project.user_id
        ).first() if project else None
        if not thread:
            return jsonify(success=False, error="Conversation not found."), 404
        memory = ChatbotMemory()
        history = memory.load_history(db, project_id, project.user_id, limit=500, thread_id=thread_id)
        actions = memory.load_message_actions(db, project_id, project.user_id)
        for message in history:
            message["actions"] = actions.get(message["id"])
        return jsonify(
            success=True,
            history=history,
            active_document_id=thread.active_document_id
        )
    finally:
        db.close()
