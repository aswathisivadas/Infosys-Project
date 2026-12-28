
import json
from datetime import datetime, timedelta
from models import ChatMessage, ChatThread, FacultyStudent, ProjectIdea, AgentLog, User


class ChatbotMemory:

    def verify_project(self, db, project_id, user_id):

        project = db.query(ProjectIdea).filter_by(id=project_id).first()
        if not project:
            raise ValueError("Project not found")
        if project.user_id == user_id:
            return
        user = db.query(User).filter_by(id=user_id).first()
        if user and user.role == "faculty":
            in_roster = db.query(FacultyStudent).filter_by(
                faculty_id=user.id, student_id=project.user_id
            ).first()
            if in_roster:
                return
        raise ValueError("Project not found")

    def save_conversation(
        self, db, project_id, user_id,
        question, response, actions=None, thread_id=None, token_usage=None
    ):

        self.verify_project(db, project_id, user_id)

        student_message = ChatMessage(
            project_idea_id=project_id,
            user_id=user_id,
            thread_id=thread_id,
            role="student",
            content=question
        )

        assistant_message = ChatMessage(
            project_idea_id=project_id,
            user_id=user_id,
            thread_id=thread_id,
            role="assistant",
            content=response
        )
        if isinstance(token_usage, dict) and token_usage:
            assistant_message.token_usage = token_usage

        try:
            db.add_all([
                student_message,
                assistant_message
            ])

            db.flush()
            if thread_id is not None:
                thread = db.query(ChatThread).filter_by(
                    id=thread_id, project_id=project_id, user_id=user_id
                ).first()
                if not thread:
                    raise ValueError("Conversation not found")
                thread.updated_at = datetime.utcnow()

            if actions:
                db.add(AgentLog(
                    project_idea_id=project_id,
                    agent_name="Chatbot Message Actions",
                    response_payload=json.dumps({
                        "message_id": assistant_message.id,
                        "user_id": user_id,
                        "actions": actions
                    })
                ))

            db.commit()

        except Exception:
            db.rollback()
            raise

    def load_history(
        self, db, project_id, user_id, limit=20, thread_id=None
    ):

        self.verify_project(db, project_id, user_id)

        query = db.query(ChatMessage).filter_by(
            project_idea_id=project_id, user_id=user_id
        )
        if thread_id is not None:
            query = query.filter(ChatMessage.thread_id == thread_id)
        query = query.order_by(ChatMessage.id.desc())
        if limit is not None:
            query = query.limit(limit)
        messages = query.all()
        messages.reverse()

        return [
            {
                "id": message.id,
                "role": message.role,
                "content": message.content,
                "token_usage": message.token_usage if message.role == "assistant" else {},
                "created_at": (
                    message.created_at.isoformat() + "Z"
                    if message.created_at else None
                )
            }
            for message in messages
        ]

    def summarize_tokens(self, db, project_id, user_id, thread_id=None):
        query = db.query(ChatMessage).filter_by(
            project_idea_id=project_id,
            user_id=user_id,
            role="assistant",
        )
        if thread_id is not None:
            query = query.filter(ChatMessage.thread_id == thread_id)
        messages = query.all()
        prompt_tokens = 0
        response_tokens = 0
        total_tokens = 0
        models = []
        for message in messages:
            usage = message.token_usage or {}
            if not usage:
                continue
            p = int(usage.get("prompt_tokens", 0) or 0)
            r = int(usage.get("response_tokens", 0) or 0)
            t = int(usage.get("total_tokens", 0) or (p + r))
            prompt_tokens += p
            response_tokens += r
            total_tokens += t
            m = usage.get("model")
            if m and m not in models:
                models.append(m)
        return {
            "prompt_tokens": prompt_tokens,
            "response_tokens": response_tokens,
            "total_tokens": total_tokens,
            "models": models,
        }
    
    def load_saved_actions(self, db, project_id, user_id):

        self.verify_project(db, project_id, user_id)

        logs = (
            db.query(AgentLog)
            .filter_by(project_idea_id=project_id)
            .order_by(AgentLog.id.desc())
            .all()
        )

        actions = []
        seen_documents = set()

        for log in logs:

            name = log.agent_name or ""

            try:
                payload = json.loads(
                    log.response_payload or "{}"
                )
            except (ValueError, TypeError):
                continue

            if not isinstance(payload, dict):
                continue

            if name.startswith(
                "Documentation Generation Agent:"
            ):

                doc_type = payload.get("document_type")

                if doc_type not in {
                    "synopsis",
                    "methodology",
                    "progress_report"
                }:
                    continue

                if doc_type in seen_documents:
                    continue

                if not payload.get("content_markdown"):
                    continue

                seen_documents.add(doc_type)

                actions.append({
                    "response": (
                        "Saved " +
                        doc_type.replace("_", " ")
                    ),
                    "document": payload,
                    "document_type": doc_type,
                    "pdf_url": (
                        f"/api/project/{project_id}/"
                        f"documentation/{doc_type}/pdf"
                    )
                })

            elif name == "Chatbot Pending Revision":

                if payload.get("user_id") != user_id:
                    continue

                if not log.created_at:
                    continue

                if (
                    datetime.utcnow() - log.created_at
                    > timedelta(minutes=30)
                ):
                    continue

                actions.append({
                    "response": "Pending project revision",
                    "requires_confirmation": True,
                    "confirmation_id": log.id,
                    "report_type": payload.get("report_type"),
                    "preview": payload.get("report")
                })

        return actions[::-1]
    
    def load_message_actions(self, db, project_id, user_id):

        self.verify_project(db, project_id, user_id)

        logs = db.query(AgentLog).filter_by(
            project_idea_id=project_id,
            agent_name="Chatbot Message Actions"
        ).all()

        message_actions = {}

        for log in logs:

            try:
                payload = json.loads(log.response_payload)

                if payload.get("user_id") != user_id:
                    continue

                actions = payload.get("actions", {})
                message_id = payload.get("message_id")

                if actions.get("requires_confirmation"):

                    revision = db.query(AgentLog).filter_by(
                        id=actions.get("confirmation_id"),
                        project_idea_id=project_id
                    ).first()

                    status = "Revision unavailable"

                    if revision:

                        if revision.agent_name == "Chatbot Confirmed Revision":
                            status = "Revision confirmed and saved successfully."

                        elif revision.agent_name == "Chatbot Cancelled Revision":
                            status = "Revision cancelled."

                        elif revision.agent_name == "Chatbot Pending Revision":

                            if (
                                revision.created_at
                                and datetime.utcnow() - revision.created_at
                                <= timedelta(minutes=30)
                            ):
                                status = None
                            else:
                                status = "Revision expired."

                    if status:
                        actions["requires_confirmation"] = False
                        actions["revision_status"] = status

                message_actions[message_id] = actions

            except (ValueError, TypeError, AttributeError):
                continue

        return message_actions


