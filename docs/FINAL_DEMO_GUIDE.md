# Mentora — Final Demonstration & Walkthrough Guide

## Pre-Demo Verification Checklist
1. Ensure `.env` contains `GEMINI_API_KEY`.
2. Install requirements: `python -m pip install -r requirements.txt`
3. Start server: `python app.py` and open `http://127.0.0.1:5000/`

---

## Part 1 — Student End-to-End Flow
1. **Sign Up / Academic Profile**: Register a student account and fill in degree, semester, and interests.
2. **Skill Assessment Hub**:
   - Add categorized skills (`Python`, `Flask`, `React`, `SQLite`) and click **Generate Report**.
   - Highlight the structured readiness score, skill gaps, **and live Gemini Token Usage card** (Prompt / Response / Total / Model).
3. **Idea & Blueprint Studio (5 Tabs)**:
   - Submit a 2–3 line project concept in **Feasibility**: show the Feasibility Score and **Idea Submission Token Usage card**.
   - Generate **Tech Stack**, **Scope**, **Timeline**, and **Risk Assessment**: observe how each downstream agent enriches its context from previous stages and logs tokens.
4. **Adaptive Progress Tracking (Milestone 3 Task #3)**:
   - Mark a Week 1 task as **Completed** in the Timeline / Progress tracker.
   - Submit a Week 2 weekly report mentioning a delay or blocker (e.g., *"Blocked by API schema issues and behind schedule"*).
   - Observe **Adaptive Plan Updated** (`Behind Schedule` / `At Risk`), rebalanced future weeks, preserved Week 1 completed task status, and the **Plan adjustment log**.
5. **RAG Mentor Chatbot & Documentation**:
   - Open AI Mentor Chat, ask a project question or report progress, upload a PDF, and inspect **per-message Gemini tokens** (`Model | Prompt | Response | Total`) and header session totals.
   - Generate a **Synopsis** or **System Design** document and export as PDF or Word `.docx`.
6. **Student Token Usage Monitor**: Click the **Token Monitor** button in the Student Workspace header to view all features and recent prompts used.

---

## Part 2 — Faculty Supervision, Analytics, Chatbot & QA Flow
1. **Accept / Supervise Student Roster**: Sign in with a Faculty account and open **Mentor Studio**.
2. **Analytics & Charts Tab**:
   - Showcase the **Project Health Donut Chart**, **Student Progress vs Feasibility Bar Chart**, **Risk Severity Distribution**, and **Agent Pipeline Architecture Diagram** annotated with live usage & token metrics.
3. **Faculty AI Co-Mentor Chatbot**:
   - Open the **AI Mentor Chat** tab inside Mentor Studio, filter optionally by student/project, and ask: *"Which student has blockers right now and what should we review next?"*
   - Also click **Open Student Project Chat** to launch the full multi-thread `/project/<id>/chatbot` directly for any supervised student project.
   - Show per-prompt Gemini token counts underneath every response.
4. **Token Usage Monitor (Faculty + Roster)**:
   - Inspect both Faculty prompt usage (`Faculty AI Co-Mentor Chat`, `Faculty Mentor Suggestions`) and supervised cohort pipeline token consumption by feature and recent prompt table.
5. **Pipeline QA & Project Deliverables Tab**:
   - Click **Run End-to-End Diagnostics** to verify all 11 agent modules, DB schema tables, and Gemini fallback configuration live.
   - Preview or download the **Technical Documentation**, **Project Report**, and **Final Demo Guide** directly from the dashboard.
