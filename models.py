from datetime import datetime
import json

from sqlalchemy import (
    Column,
    LargeBinary,
    Integer,
    String,
    Text,
    Boolean,
    DateTime,
    ForeignKey
)

from sqlalchemy.orm import declarative_base, relationship
from werkzeug.security import generate_password_hash, check_password_hash


Base = declarative_base()


# ============================================================
# USER MODEL
# ============================================================

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    role = Column(String(20), nullable=False, default="student")
    name = Column(String(120), nullable=False)
    email = Column(String(120), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)

    # Academic Qualifications & Profile Details
    degree = Column(String(120), default="")
    department = Column(String(120), default="")
    semester = Column(String(50), default="")
    institution = Column(String(150), default="")
    roll_number = Column(String(50), default="")

    # Skills, Interests, Achievements stored as JSON strings
    interests_json = Column(Text, default="[]")
    skills_json = Column(Text, default="[]")
    skill_profile_json = Column(Text, default="{}")
    skill_report_json = Column(Text, default="{}")
    achievements = Column(Text, default="")

    profile_completed = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    project_ideas = relationship(
        "ProjectIdea",
        back_populates="student",
        cascade="all, delete-orphan"
    )

    def set_password(self, password: str):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        if not self.password_hash:
            return False
        return check_password_hash(self.password_hash, password)

    @property
    def interests(self):
        try:
            return json.loads(self.interests_json or "[]")
        except Exception:
            return []

    @interests.setter
    def interests(self, value):
        self.interests_json = json.dumps(
            value if isinstance(value, list) else []
        )

    @property
    def skills(self):
        try:
            return json.loads(self.skills_json or "[]")
        except Exception:
            return []

    @skills.setter
    def skills(self, value):
        self.skills_json = json.dumps(
            value if isinstance(value, list) else []
        )

    @property
    def skill_profile(self):
        try:
            res = json.loads(self.skill_profile_json or "{}")
            return res if isinstance(res, dict) else {}
        except Exception:
            return {}

    @skill_profile.setter
    def skill_profile(self, value):
        self.skill_profile_json = json.dumps(
            value if isinstance(value, dict) else {}
        )

    @property
    def skill_report(self):
        try:
            res = json.loads(self.skill_report_json or "{}")
            return res if isinstance(res, dict) else {}
        except Exception:
            return {}

    @skill_report.setter
    def skill_report(self, value):
        self.skill_report_json = json.dumps(
            value if isinstance(value, dict) else {}
        )

    def to_dict(self):
        return {
            "id": self.id,
            "role": self.role,
            "name": self.name,
            "email": self.email,
            "degree": self.degree or "",
            "department": self.department or "",
            "semester": self.semester or "",
            "institution": self.institution or "",
            "roll_number": self.roll_number or "",
            "interests": self.interests,
            "skills": self.skills,
            "skill_profile": self.skill_profile,
            "skill_report": self.skill_report,
            "achievements": self.achievements or "",
            "profile_completed": self.profile_completed,
            "created_at": (
                self.created_at.isoformat()
                if self.created_at else None
            )
        }


# ============================================================
# PROJECT IDEA MODEL
# ============================================================

class ProjectIdea(Base):
    __tablename__ = "project_ideas"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    title = Column(String(200), nullable=False)
    raw_description = Column(Text, nullable=False)
    domain = Column(String(150), nullable=False)

    status = Column(String(50), default="reviewed")
    feasibility_score = Column(Integer, default=0)

    feasibility_report_json = Column(Text, default="{}")
    scope_json = Column(Text, nullable=True)
    timeline_json = Column(Text, nullable=True)

    technology_stack_report_json = Column(Text, default="{}")
    technology_stack_status = Column(String(50), default="not_started")
    risk_assessment_json = Column(Text, default="{}")

    created_at = Column(DateTime, default=datetime.utcnow)

    # Existing Relationships
    student = relationship(
        "User",
        back_populates="project_ideas"
    )

    agent_logs = relationship(
        "AgentLog",
        back_populates="project_idea",
        cascade="all, delete-orphan"
    )

    # NEW: Project Progress Tracking Relationships
    tasks = relationship(
        "ProjectTask",
        back_populates="project",
        cascade="all, delete-orphan"
    )

    progress_updates = relationship(
        "ProgressUpdate",
        back_populates="project",
        cascade="all, delete-orphan"
    )

    plan_adjustments = relationship(
        "PlanAdjustment",
        back_populates="project",
        cascade="all, delete-orphan"
    )

    @property
    def feasibility_report(self):
        try:
            return json.loads(self.feasibility_report_json or "{}")
        except Exception:
            return {}

    @feasibility_report.setter
    def feasibility_report(self, value):
        self.feasibility_report_json = json.dumps(
            value if isinstance(value, dict) else {}
        )

    @property
    def scope(self):
        try:
            return json.loads(self.scope_json or "null")
        except (TypeError, ValueError):
            return None

    @scope.setter
    def scope(self, value):
        self.scope_json = (
            json.dumps(value)
            if isinstance(value, dict) else None
        )

    @property
    def timeline(self):
        try:
            return json.loads(self.timeline_json or "null")
        except (TypeError, ValueError):
            return None

    @timeline.setter
    def timeline(self, value):
        self.timeline_json = (
            json.dumps(value)
            if isinstance(value, dict) else None
        )

    @property
    def technology_stack_report(self):
        try:
            return json.loads(
                self.technology_stack_report_json or "{}"
            )
        except (TypeError, ValueError):
            return {}

    @technology_stack_report.setter
    def technology_stack_report(self, value):
        self.technology_stack_report_json = json.dumps(
            value if isinstance(value, dict) else {}
        )

    @property
    def risk_assessment(self):
        try:
            return json.loads(self.risk_assessment_json or "{}")
        except (TypeError, ValueError):
            return {}

    @risk_assessment.setter
    def risk_assessment(self, value):
        self.risk_assessment_json = json.dumps(
            value if isinstance(value, dict) else {}
        )

    @property
    def token_summary(self):
        prompt_tokens = 0
        response_tokens = 0
        total_tokens = 0
        by_agent = {}
        models_used = []
        for log in self.agent_logs or []:
            usage = log.token_usage or {}
            if not usage:
                continue
            p = int(usage.get("prompt_tokens", 0) or 0)
            r = int(usage.get("response_tokens", 0) or 0)
            t = int(usage.get("total_tokens", 0) or (p + r))
            prompt_tokens += p
            response_tokens += r
            total_tokens += t
            model_name = usage.get("model")
            if model_name and model_name not in models_used:
                models_used.append(model_name)
            key = log.agent_name or "Agent"
            entry = by_agent.setdefault(
                key,
                {"prompt_tokens": 0, "response_tokens": 0, "total_tokens": 0, "calls": 0},
            )
            entry["prompt_tokens"] += p
            entry["response_tokens"] += r
            entry["total_tokens"] += t
            entry["calls"] += 1
        return {
            "prompt_tokens": prompt_tokens,
            "response_tokens": response_tokens,
            "total_tokens": total_tokens,
            "models": models_used,
            "by_agent": by_agent,
        }

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "student_name": (
                self.student.name if self.student else "Student"
            ),
            "student_dept": (
                self.student.department if self.student else ""
            ),
            "student_roll": (
                self.student.roll_number if self.student else ""
            ),
            "title": self.title,
            "raw_description": self.raw_description,
            "domain": self.domain,
            "status": self.status,
            "feasibility_score": self.feasibility_score,
            "feasibility_report": self.feasibility_report,
            "scope": self.scope,
            "timeline": self.timeline,
            "technology_stack_report": self.technology_stack_report,
            "technology_stack_status": (
                self.technology_stack_status or "not_started"
            ),
            "risk_assessment": self.risk_assessment,
            "token_summary": self.token_summary,
            "created_at": (
                self.created_at.strftime("%b %d, %Y - %H:%M")
                if self.created_at else ""
            )
        }


# ============================================================
# AGENT LOG MODEL
# ============================================================

class AgentLog(Base):
    __tablename__ = "agent_logs"

    id = Column(Integer, primary_key=True)
    project_idea_id = Column(
        Integer,
        ForeignKey("project_ideas.id"),
        nullable=False
    )

    agent_name = Column(String(80), nullable=False)
    prompt_used = Column(Text, nullable=True)
    thought_process = Column(Text, nullable=True)
    response_payload = Column(Text, nullable=True)
    token_usage_json = Column(Text, default="{}")

    created_at = Column(DateTime, default=datetime.utcnow)

    project_idea = relationship(
        "ProjectIdea",
        back_populates="agent_logs"
    )

    @property
    def token_usage(self):
        try:
            res = json.loads(self.token_usage_json or "{}")
            return res if isinstance(res, dict) else {}
        except (TypeError, ValueError):
            return {}

    @token_usage.setter
    def token_usage(self, value):
        self.token_usage_json = json.dumps(value if isinstance(value, dict) else {})


class ChatThread(Base):
    """A named conversation within one student's project."""
    __tablename__ = "chat_threads"
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("project_ideas.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    title = Column(String(80), nullable=False)
    active_document_id = Column(String(64), nullable=True)
    is_legacy = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True)

    project_idea_id = Column(
        Integer,
        ForeignKey("project_ideas.id"),
        nullable=False,
        index=True
    )

    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    thread_id = Column(Integer, ForeignKey("chat_threads.id"), nullable=True, index=True)

    role = Column(String(20), nullable=False)
    content = Column(Text, nullable=False)
    token_usage_json = Column(Text, default="{}")

    created_at = Column(
        DateTime,
        default=datetime.utcnow
    )

    @property
    def token_usage(self):
        try:
            res = json.loads(self.token_usage_json or "{}")
            return res if isinstance(res, dict) else {}
        except (TypeError, ValueError):
            return {}

    @token_usage.setter
    def token_usage(self, value):
        self.token_usage_json = json.dumps(value if isinstance(value, dict) else {})


# ============================================================
# PROJECT TASK MODEL
# ============================================================

class ProjectTask(Base):
    __tablename__ = "project_tasks"

    id = Column(Integer, primary_key=True)

    project_id = Column(
        Integer,
        ForeignKey("project_ideas.id"),
        nullable=False
    )

    week_number = Column(Integer, nullable=False)
    task_index = Column(Integer, nullable=False)
    task_title = Column(Text, nullable=False)

    status = Column(
        String(30),
        nullable=False,
        default="pending"
    )

    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    project = relationship(
        "ProjectIdea",
        back_populates="tasks"
    )


# ============================================================
# PROGRESS UPDATE MODEL
# ============================================================

class ProgressUpdate(Base):
    __tablename__ = "progress_updates"

    id = Column(Integer, primary_key=True)

    project_id = Column(
        Integer,
        ForeignKey("project_ideas.id"),
        nullable=False
    )

    week_number = Column(Integer, nullable=False)

    completed_summary = Column(Text, default="")
    pending_summary = Column(Text, default="")
    challenges = Column(Text, default="")
    student_comments = Column(Text, default="")

    created_at = Column(DateTime, default=datetime.utcnow)

    project = relationship(
        "ProjectIdea",
        back_populates="progress_updates"
    )


class FacultyStudent(Base):
    """A student included in a faculty member's supervision roster."""
    __tablename__ = "faculty_students"

    faculty_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    student_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    added_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class FacultyNote(Base):
    """A faculty member's meeting notes for a student."""
    __tablename__ = "faculty_notes"

    id = Column(Integer, primary_key=True)
    faculty_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    note = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class MentoringMessage(Base):
    """Guidance and help requests exchanged by a faculty member and student."""
    __tablename__ = "mentoring_messages"

    id = Column(Integer, primary_key=True)
    faculty_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    sender_role = Column(String(20), nullable=False)
    kind = Column(String(30), nullable=False, default="guidance")
    body = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    read_at = Column(DateTime, nullable=True)


class MentoringAttachment(Base):
    """A document deliberately shared in a mentoring conversation."""
    __tablename__ = "mentoring_attachments"

    id = Column(Integer, primary_key=True)
    message_id = Column(Integer, ForeignKey("mentoring_messages.id"), nullable=False, unique=True)
    filename = Column(String(255), nullable=False)
    content_type = Column(String(150), nullable=False)
    content = Column(LargeBinary, nullable=False)


class SupervisionRequest(Base):
    """A request that the other participant must accept."""
    __tablename__ = "supervision_requests"

    id = Column(Integer, primary_key=True)
    faculty_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    initiated_by = Column(String(20), nullable=False)
    status = Column(String(20), nullable=False, default="pending")
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    responded_at = Column(DateTime, nullable=True)


class NotificationReceipt(Base):
    """Records when a user opens a supervision notification."""
    __tablename__ = "notification_receipts"

    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    event_key = Column(String(100), primary_key=True)
    seen_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class ChatbotActivity(Base):
    """A dashboard notification for a chatbot check-in or saved progress change."""
    __tablename__ = "chatbot_activities"

    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("project_ideas.id"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    kind = Column(String(30), nullable=False)
    summary = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class PlanAdjustment(Base):
    __tablename__ = "plan_adjustments"

    id = Column(Integer, primary_key=True)
    project_id = Column(
        Integer,
        ForeignKey("project_ideas.id"),
        nullable=False,
        index=True,
    )
    trigger_source = Column(String(50), default="weekly_report")
    week_number = Column(Integer, default=1)
    schedule_health = Column(String(40), default="On Track")
    trigger_reason = Column(Text, default="")
    blockers_json = Column(Text, default="[]")
    mitigations_json = Column(Text, default="[]")
    changes_json = Column(Text, default="[]")
    previous_timeline_json = Column(Text, nullable=True)
    adjusted_timeline_json = Column(Text, nullable=True)
    token_usage_json = Column(Text, default="{}")
    created_at = Column(DateTime, default=datetime.utcnow)

    project = relationship(
        "ProjectIdea",
        back_populates="plan_adjustments",
    )

    def _load_list(self, raw):
        try:
            val = json.loads(raw or "[]")
            return val if isinstance(val, list) else []
        except (TypeError, ValueError):
            return []

    def to_dict(self):
        return {
            "id": self.id,
            "project_id": self.project_id,
            "trigger_source": self.trigger_source,
            "week_number": self.week_number,
            "schedule_health": self.schedule_health,
            "trigger_reason": self.trigger_reason,
            "blockers_identified": self._load_list(self.blockers_json),
            "mitigation_actions": self._load_list(self.mitigations_json),
            "changes_made": self._load_list(self.changes_json),
            "token_usage": json.loads(self.token_usage_json or "{}") if self.token_usage_json else {},
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class TokenUsageLog(Base):
    """Per-prompt and per-feature Gemini token audit log for Student and Faculty users."""
    __tablename__ = "token_usage_logs"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    role = Column(String(20), nullable=False, default="student")
    project_id = Column(Integer, ForeignKey("project_ideas.id"), nullable=True, index=True)
    feature_name = Column(String(80), nullable=False, index=True)
    prompt_preview = Column(String(240), default="")
    model = Column(String(80), default="gemini-3.5-flash-lite")
    prompt_tokens = Column(Integer, default=0)
    response_tokens = Column(Integer, default=0)
    thoughts_tokens = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)
    source = Column(String(50), default="gemini_usage_metadata")
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "role": self.role,
            "project_id": self.project_id,
            "feature_name": self.feature_name,
            "prompt_preview": self.prompt_preview,
            "model": self.model,
            "prompt_tokens": self.prompt_tokens or 0,
            "response_tokens": self.response_tokens or 0,
            "thoughts_tokens": self.thoughts_tokens or 0,
            "total_tokens": self.total_tokens or 0,
            "source": self.source,
            "created_at": self.created_at.isoformat() + "Z" if self.created_at else None,
        }


class FacultyChatMessage(Base):
    """Persistent conversation history for the Faculty AI Mentor Assistant."""
    __tablename__ = "faculty_chat_messages"

    id = Column(Integer, primary_key=True)
    faculty_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    project_id = Column(Integer, ForeignKey("project_ideas.id"), nullable=True)
    role = Column(String(20), nullable=False)
    content = Column(Text, nullable=False)
    token_usage_json = Column(Text, default="{}")
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    @property
    def token_usage(self):
        try:
            val = json.loads(self.token_usage_json or "{}")
            return val if isinstance(val, dict) else {}
        except (TypeError, ValueError):
            return {}

    @token_usage.setter
    def token_usage(self, value):
        self.token_usage_json = json.dumps(value if isinstance(value, dict) else {})
