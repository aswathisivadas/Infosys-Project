# Mentora — Academic Project Report

## 1. Executive Summary & Problem Statement
University capstone and final-year academic projects frequently suffer from unrealistic scoping, misaligned technology choices, late discovery of skill gaps, inconsistent weekly progress tracking, and fragmented faculty feedback. **Mentora** solves this with an integrated multi-agent AI mentorship system that guides students from initial idea evaluation through adaptive weekly execution and formal documentation, while equipping faculty advisors with live risk analytics, supervision tools, AI co-mentoring, and full token transparency.

---

## 2. Methodology & Milestone Implementation

### Milestone 1 & 2 — Core Foundations & Blueprint Studio
- Student & Faculty authentication with role-based workspaces (`templates/index.html`, `app.py`).
- **Skill Assessment Hub** (`SkillAnalysisAgent`): Categorizes languages, frameworks, tools, and technologies; computes readiness scores (`0-100`) and actionable learning paths.
- **Idea & Blueprint Studio**:
  1. **Feasibility Agent** (`FeasibilityAgent`): Scores project concepts, matches student skills, and highlights constraints.
  2. **Technology Stack Agent** (`TechnologyStackAgent`): Recommends cohesive stacks via `analyze_skill_gap` and `assess_learning_effort` tools, backed by structured Gemini fallback (`TechnologyStackReport`).
  3. **Scope Definition Agent** (`ProjectScope`): Formalizes objectives, in-scope vs. out-of-scope exclusions, and functional/non-functional requirements.
  4. **Timeline Planning Agent** (`TimelineAgent`): Builds sequential 4–16 week roadmaps with effort days and week dependencies.

### Milestone 3 — Risk, Mentor Chatbot, Adaptive Progress & Documentation
1. **Risk Assessment & Mitigation** (`RiskAssessmentAgent`): Evaluates project context across technical, schedule, and skill dimensions (`Overall Risk Level`, `identified_risks`, mitigations, contingencies).
2. **Conversational RAG Mentor & Multi-Thread Chat** (`MentorChatbotAgent`, `ChatbotIntentRouter`, `ChatbotAgentController`, `chat_workspace.py`): Multi-thread workspace supporting PDF document grounding, intent-routed revisions with user confirmation, and automatic task tracking.
3. **Adaptive Progress Tracking & Plan Adjustments** (`AdaptivePlannerAgent`, `progress/routes.py`): Synchronizes timeline milestones into `ProjectTask` records, evaluates overdue tasks and blocker signals (`On Track`, `At Risk`, `Behind Schedule`), re-plans remaining weeks via Gemini while preserving completed tasks, and persists every revision in `plan_adjustments`.
4. **On-Demand Academic Documentation** (`DocumentationAgent`, `document_pdf.py`, `document_word.py`, `document_diagrams.py`): Generates evidence-grounded drafts across 8 academic document types with downloadable PDF and Word `.docx` exports.

### Faculty Supervision Workspace, Charts, Co-Mentor Chatbot & Universal Token Tracking
- **Visual Faculty Dashboard**: Interactive SVG Donut Chart (Project Health), Grouped Bar Chart (Completion vs Feasibility), Risk & Milestone Charts, and 7-Agent Pipeline Diagram with live token/call annotations.
- **Faculty Chatbot Access**: Roster-scoped access to supervised student project chats (`/project/<id>/chatbot`) plus a dedicated **Faculty AI Co-Mentor Chat** (`/api/faculty/chat`) in Mentor Studio.
- **Universal Token Monitoring**: Tracks Gemini prompt, response, and total tokens per feature and per prompt across both Student and Faculty roles via `TokenUsageLog` and `/api/tokens/summary`.

---

## 3. Pipeline Reliability & Prompt Optimization
- **Model Fallback Resilience**: `gemini_fallback.py`, `orchestrator.py`, `skill_analysis_agent.py`, `documentation_agent.py`, `chatbot_intent_router.py`, and `mentor_chatbot_agent.py` bypass free-tier exhausted model names (`gemini-3.8-flash`, `gemini-3.7-flash`) in favor of `gemini-3.5-flash-lite` -> `gemini-3.1-flash-lite` with fast timeouts (`15s-25s`).
- **Schema Validation**: Outputs from Scope, Tech Stack, Timeline, Risk, Adaptive Planner, Documentation, Skill Analysis, and Faculty Suggestions are validated via Pydantic v2 models (`response_schema`).
- **Data Grounding**: Prompts explicitly isolate user/PDF content as untrusted data and forbid inventing unrecorded metrics, deadlines, or completed tasks.

---

## 4. Verification Summary
- Automated `unittest` suites cover Feasibility, Auth & Profile, Faculty Overview/Supervision, Chat Thread Persistence, Adaptive Plan Re-Planning (preserving completed tasks), Risk Assessment, Faculty Chatbot & Suggestions, Universal Token Summary, Diagnostics, and Deliverables.
- Live Gemini API end-to-end checks verify real `usage_metadata` / `count_tokens` extraction across every pipeline stage.
