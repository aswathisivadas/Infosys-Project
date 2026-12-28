# Mentora — Technical Architecture & API Documentation

## 1. System Overview
Mentora is a Flask + SQLAlchemy + Gemini multi-agent academic project mentorship platform serving both **Students** and **Faculty Advisors**.

### Technology Stack
- **Backend**: Python 3.11, Flask, Flask-CORS, SQLAlchemy (`sqlite` default, `DATABASE_URL` configurable)
- **AI & Validation**: `google-genai`, `langchain-google-genai`, Pydantic v2 schemas
- **Document & RAG Pipeline**: `pypdf`, `faiss-cpu`, `reportlab` (PDF export), `python-docx` + `Pillow` (Word export & diagram rendering)
- **Frontend**: HTML templates (Jinja2), Tailwind CSS / custom modular stylesheets (`static/css/`), vanilla ES6 modules (`static/js/`)

---

## 2. Multi-Agent Architecture

| Agent Module | Class / Schema | Purpose |
|---|---|---|
| `agents/feasibility_agent.py` | `FeasibilityAgent` | Evaluates student project ideas and generates academic feasibility scores, matched skills, constraints, and action items. |
| `agents/skill_analysis_agent.py` | `SkillAnalysisAgent`, `SkillReportSchema` | Assesses categorized skills (`languages`, `frameworks`, `tools`, `technologies`) and identifies skill gaps and readiness scores. |
| `agents/scope_definition_agent.py` | `ProjectScope` | Defines formal problem statements, objectives, in-scope/out-of-scope boundaries, requirements, and deliverables. |
| `agents/technology_stack_agent.py` | `TechnologyStackAgent`, `TechnologyStackReport` | Recommends cohesive software stacks using skill-gap analysis and learning-effort estimation tools. |
| `agents/timeline_agent.py` | `TimelineAgent`, `TimelinePlan` | Synthesizes all upstream reports into a 4-to-16-week structured milestone schedule with week dependencies. |
| `agents/Risk_assessment_agent.py` | `RiskAssessmentAgent`, `RiskAssessmentReport` | Identifies technical, schedule, and skill risks with likelihood/impact scores, mitigations, and contingency plans. |
| `agents/adaptive_planner_agent.py` | `AdaptivePlannerAgent`, `AdaptivePlanOutput` | Evaluates overdue tasks, blocker signals, and weekly progress reports to dynamically re-plan remaining weeks while preserving completed tasks. |
| `agents/documentation_agent.py` | `DocumentationAgent`, `GeneratedDocument` | Generates academic drafts (`synopsis`, `methodology`, `progress_report`, `project_proposal`, `srs`, `system_design`, `test_plan`, `final_report`) and structured diagrams. |
| `agents/mentor_chatbot_agent.py` | `MentorChatbotAgent` + `ChatbotIntentRouter` + `ChatbotAgentController` | Multi-thread RAG mentor chatbot supporting PDF grounding, task updates, confirmation-gated report revisions, and blocker re-planning. |
| `agents/faculty_mentor_agent.py` | `FacultyMentorAgent` | Generates context-aware faculty mentoring agenda items and powers the Faculty AI Co-Mentor Assistant across the supervised roster. |
| `agents/token_tracker.py` | `extract_usage_metadata`, `count_gemini_tokens`, `log_token_usage` | Extracts Gemini `usage_metadata` / `count_tokens`, aggregates pipeline steps, and records per-prompt audit logs. |

---

## 3. Database Schema (`models.py`, `database.py`)
- **`users`**: Student and faculty accounts, academic profile fields, JSON skills (`skills_json`, `skill_profile_json`, `skill_report_json`).
- **`project_ideas`**: Submitted proposals, feasibility/scope/timeline/tech-stack/risk JSON columns, and relationships to tasks, updates, logs, and plan adjustments.
- **`agent_logs`**: Audit trail of every specialist agent run including `token_usage_json`.
- **`project_tasks` & `progress_updates`**: Synchronized milestone tasks (`pending`, `in_progress`, `completed`) and weekly student progress reflections.
- **`plan_adjustments`**: History of adaptive re-plans (`trigger_source`, `week_number`, `schedule_health`, `trigger_reason`, `blockers_json`, `mitigations_json`, `changes_json`, timelines, `token_usage_json`).
- **`chat_threads` & `chat_messages`**: Named project conversation threads, persistent PDF attachment context (`active_document_id`), and per-message `token_usage_json`.
- **`faculty_students`, `faculty_notes`, `mentoring_messages`, `mentoring_attachments`, `supervision_requests`, `notification_receipts`, `chatbot_activities`**: Full faculty-student supervision workflow.
- **`faculty_chat_messages`**: Persistent Faculty AI Co-Mentor conversation history with `token_usage_json`.
- **`token_usage_logs`**: Universal per-prompt/per-feature token ledger (`user_id`, `role`, `project_id`, `feature_name`, `prompt_preview`, `model`, `prompt_tokens`, `response_tokens`, `thoughts_tokens`, `total_tokens`).

---

## 4. Key API Endpoints
- **Auth & Profile**: `/api/auth/register`, `/api/auth/login`, `/api/auth/logout`, `/api/auth/current-user`, `/api/user/profile`
- **Student Studio**: `/api/skills/save`, `/api/skills/report`, `/api/project/submit`, `/api/project/<id>/scope`, `/api/project/<id>/technology-stack`, `/api/project/<id>/timeline`, `/api/project/<id>/risk-assessment`, `/api/project/<id>/documentation`
- **Adaptive Progress**: `/api/project/<id>/progress`, `/api/project/<id>/tasks/<task_id>`, `/api/project/<id>/progress-updates`, `/api/project/<id>/progress/adjust-plan`, `/api/project/<id>/plan-adjustments`
- **Chatbot (Student & Supervising Faculty)**: `/project/<id>/chatbot`, `/api/project/<id>/chat`, `/api/project/<id>/chat/history`, `/api/project/<id>/chat/threads`, `/api/project/<id>/chat/upload`
- **Faculty Supervision, AI Co-Mentor & QA**: `/api/faculty/overview`, `/api/faculty/chat`, `/api/faculty/chat/history`, `/api/faculty/diagnostics`, `/api/faculty/deliverables`, `/api/mentoring/*`, `/api/supervision/*`
- **Universal Token Analytics**: `GET /api/tokens/summary` (personal per-feature/per-prompt ledger for both roles + supervised roster totals for faculty)
