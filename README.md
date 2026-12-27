# Mentora — AI Academic Project Studio

Mentora is a Flask-based academic project workspace for students and faculty. Students can develop project ideas, plan and track work, create documents and consult an AI mentor. Faculty can manage supervised students, review project progress and communicate with them.

## What is included

### Student workspace

- **Academic profile** — Maintain academic details, interests and skills.
- **Skill Assessment Hub** — Record skills and generate a skill analysis report with gaps and learning recommendations.
- **Idea & Blueprint Studio** — Submit project ideas and view feasibility analysis, recommended technology stacks, scope, timelines and risk assessments.
- **Progress tracking** — View the project timeline and task completion, update task statuses and submit weekly progress reports.
- **Documentation** — Generate and edit project synopses, proposals, methodologies, SRS, system designs, test plans, progress reports and final reports. Saved drafts can be exported as Word or PDF. System designs can include diagrams.
- **Mentora AI** — Ask project-specific questions, switch projects, revisit chat history and attach PDFs. Chat interactions can help update tasks and weekly progress when the relevant intent is recognized and confirmed where required.
- **Mentoring** — Request faculty supervision, view mentoring updates and exchange messages or shared attachments with assigned faculty.

### Faculty workspace

- **Faculty dashboard** — Review the student directory and supervised student roster.
- **Student and project views** — Open individual student profiles and project details, including progress, weekly reports and task information.
- **Supervision** — Manage student requests and active supervision relationships.
- **Mentoring** — Send messages, share guidance and notes, and use suggested responses where available.
- **Faculty profile** — Edit faculty academic details.

### Shared interface

- **Notifications** — View messages, supervision events and project updates in the notification center and history.
- **Appearance settings** — Choose light, dark or system theme, text size, font style and spacing. Preferences are saved in the browser.
- **Chat launcher** — Open the Mentora AI drawer from the dashboard or open the full chatbot page.

## How it works

The browser uses HTML templates, CSS and JavaScript to display workspaces and call Flask endpoints. Flask coordinates project, progress, mentoring and document operations. SQLAlchemy stores application records in SQLite by default.

The agent orchestrator connects feasibility, technology stack, timeline, skill analysis and risk assessment components. Documentation generation and the project chatbot use their own components. Chatbot support modules handle project context, conversation history, intent routing, task matching, confirmations, progress updates and PDF input.

Faculty and student relationships, messages, notes, reports, tasks and chat threads are stored in the application database. Notification views use the recorded workspace events and read receipts.

## Technology stack

| Area | Technologies |
| --- | --- |
| Backend | Python, Flask, Flask blueprints |
| Frontend | HTML, CSS, JavaScript, Tailwind CSS |
| Persistence | SQLAlchemy, SQLite by default |
| AI integration | Google Gemini SDK, LangChain components |
| Validation | Pydantic |
| Documents | python-docx, ReportLab |
| PDF input | pypdf |
| Images | Pillow |

## Run locally

### 1. Open the project

Open a terminal in the directory containing `app.py` and `requirements.txt`.

### 2. Create and activate a virtual environment

Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

macOS or Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
python -m pip install -r requirements.txt
```

### 4. Configure the application

Create a `.env` file in the project root if needed. For Gemini-powered features, set your own key:

```dotenv
GEMINI_API_KEY=your_key_here
```

Optional settings supported by the project include `GEMINI_MODEL`, `GEMINI_FALLBACK_MODEL`, `DATABASE_URL`, `AGENT_MODE` and `PORT`. The default database is `academic_mentor.db` in the project directory and the default port is 5000. Some AI features require a working Gemini configuration. The default agent mode is `local`, and behavior depends on the individual agent.

### 5. Start the application

```bash
python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000). The application initializes database tables on startup.

## Suggested workflow

1. Register as a student or faculty member and complete the relevant profile.
2. As a student, add skills and create a project idea in the Blueprint Studio.
3. Review the generated project analysis and timeline. Update tasks or submit a weekly report.
4. Open Mentora AI for project guidance or a weekly check-in.
5. Request supervision from a faculty member. Faculty can respond through the supervision workspace.
6. Use the mentoring inbox for messages and review notifications for updates.
7. Generate and review project documents from the Documentation page, then export a Word or PDF copy.

## Project structure

```text
Infosys-Project/
├── app.py                     Flask application and project endpoints
├── config.py                  Application configuration and presets
├── database.py                Database setup and table initialization
├── models.py                  SQLAlchemy models
├── chat_workspace.py          Chat project and thread endpoints
├── chat_titles.py             Chat title helpers
├── notification_periods.py    Notification date and period helpers
├── agents/                    Project, chatbot and document components
├── faculty/                   Faculty, mentoring and notification routes
├── progress/                  Project progress routes
├── templates/                 HTML pages and shared partials
├── static/
│   ├── css/                   Styles and themes
│   ├── js/                    Browser interactions
│   └── mascot/                Mentora mascot artwork
├── chatbot_uploads/           Chat PDF uploads
├── tests/                     Application tests
└── requirements.txt           Python dependencies
```

## Useful pages

| Page | Path |
| --- | --- |
| Main dashboard | `/` |
| Supervision | `/supervision` |
| Mentoring messages | `/mentoring` |
| Faculty profile | `/faculty/profile` |
| Notification history | `/notifications` |
| Project timeline | `/project/<project_id>/timeline` |
| Project documentation | `/project/<project_id>/documentation` |
| Project chatbot | `/project/<project_id>/chatbot` |

## Tests

The repository includes tests under `tests/`. Run them from the project root:

```bash
python -m unittest discover -s tests
```

Tests may initialize or use the configured database. Use a separate test database when running against data you want to keep.
