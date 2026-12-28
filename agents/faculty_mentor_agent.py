"""Faculty mentoring suggestions and conversational AI supervision assistant."""

import json
import os
from typing import Any, Dict, List

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from .gemini_fallback import generate_with_fallback
from .token_tracker import count_gemini_tokens, extract_usage_metadata

load_dotenv()


class SuggestionItem(BaseModel):
    title: str
    message: str


class FacultySuggestionsSchema(BaseModel):
    suggestions: List[SuggestionItem] = Field(default_factory=list)


class FacultyMentorAgent:
    def __init__(self):
        self.api_key = os.getenv("GEMINI_API_KEY")
        configured = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
        self.model = (
            "gemini-3.5-flash-lite"
            if configured in ("gemini-3.8-flash", "gemini-3.7-flash", "local-feasibility-v1")
            else configured
        )
        self.last_token_usage: Dict[str, Any] = {}

    def _rule_based_suggest(self, student: Dict[str, Any], projects: List[Dict[str, Any]]) -> List[Dict[str, str]]:
        suggestions = []
        for project in projects:
            title = project["title"]
            latest = project.get("latest_update")
            if latest and latest.get("challenges") and latest["challenges"].strip().lower() not in (
                "none", "no", "n/a", "no challenges", "no blockers"
            ):
                suggestions.append({
                    "title": f"Discuss blockers in {title}",
                    "message": f"Let's review the challenges you reported for {title}: "
                               f"{latest['challenges'][:400]}. Bring a small example of the issue "
                               "to our next meeting so we can agree on a next step."
                })
            if project.get("health") in ("At risk", "Needs attention"):
                suggestions.append({
                    "title": f"Review the risk plan for {title}",
                    "message": f"Please review the recorded risks for {title} and propose one "
                               "mitigation and an owner for the highest priority risk."
                })
            pending = [task["title"] for task in project.get("tasks", [])
                       if task["status"] == "in_progress"]
            if pending:
                suggestions.append({
                    "title": f"Plan the next step for {title}",
                    "message": f"Please share your next step for {pending[0]} in {title}. "
                               "Break it into a small deliverable we can review together."
                })
            if not latest:
                suggestions.append({
                    "title": f"Request an update for {title}",
                    "message": f"Please submit a weekly update for {title} covering completed "
                               "work, pending tasks and any help you need."
                })
        if not suggestions:
            gaps = (student.get("skill_report") or {}).get("skill_gaps") or []
            message = (f"Let's discuss a learning plan for {', '.join(map(str, gaps[:3]))}."
                       if gaps else "Please share your current goals and any support you need "
                       "before our next mentoring meeting.")
            suggestions.append({"title": "Prepare for the next meeting", "message": message})
        return suggestions[:6]

    def suggest(self, student: Dict[str, Any], projects: List[Dict[str, Any]]) -> List[Dict[str, str]]:
        self.last_token_usage = {}
        fallback = self._rule_based_suggest(student, projects)
        if not self.api_key:
            return fallback

        compact_projects = [
            {
                "title": p.get("title"),
                "health": p.get("health"),
                "completion_percentage": p.get("completion_percentage"),
                "risk_level": p.get("risk_level"),
                "risk_summary": p.get("risk_summary"),
                "latest_update": p.get("latest_update"),
                "in_progress_tasks": [t.get("title") for t in p.get("tasks", []) if t.get("status") == "in_progress"][:4],
            }
            for p in (projects or [])[:4]
        ]
        prompt = (
            "You are Mentora's Faculty Supervision Assistant.\n"
            "Write 3 to 5 specific, actionable, supportive mentoring agenda items for the faculty advisor "
            "grounded ONLY in the student profile and project telemetry below.\n"
            "Rules:\n"
            "- Reference concrete task names, blockers, risk levels, or missing updates when present.\n"
            "- Keep each suggestion concise (1-2 sentences) and ready for a faculty advisor to send.\n"
            "- Never invent unrecorded metrics or task statuses.\n\n"
            f"Student: {json.dumps(student, ensure_ascii=False, default=str)}\n"
            f"Projects: {json.dumps(compact_projects, ensure_ascii=False, default=str)}"
        )

        try:
            client = genai.Client(
                api_key=self.api_key,
                http_options=types.HttpOptions(
                    retry_options=types.HttpRetryOptions(attempts=1),
                    timeout=15000,
                ),
            )
            response = generate_with_fallback(
                client=client,
                primary_model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=FacultySuggestionsSchema,
                ),
            )
            parsed = FacultySuggestionsSchema.model_validate_json(response.text)
            used_model = getattr(response, "model_version", None) or self.model
            self.last_token_usage = extract_usage_metadata(response, model_name=used_model)
            items = [{"title": s.title, "message": s.message} for s in parsed.suggestions if s.title and s.message]
            return items[:6] if items else fallback
        except Exception:
            self.last_token_usage = count_gemini_tokens(
                prompt_text=prompt,
                response_text=json.dumps(fallback, ensure_ascii=False),
                model_name=self.model,
            )
            return fallback

    def chat(
        self,
        *,
        faculty_name: str,
        question: str,
        roster_context: Dict[str, Any],
        history: List[Dict[str, str]] | None = None,
    ) -> tuple[str, Dict[str, Any]]:
        """Answer faculty supervision, risk, progress, or mentoring questions with Gemini."""
        self.last_token_usage = {}
        if not self.api_key:
            raise ValueError("Gemini API key is missing. Add GEMINI_API_KEY to your .env file.")

        prompt = (
            "You are Mentora Faculty AI Co-Mentor, assisting university faculty advisors supervising capstone students.\n"
            "Instructions:\n"
            "- Answer accurately using ONLY the live student roster, monitoring telemetry, task progress, weekly reports, "
            "and saved agent outputs provided below.\n"
            "- Identify specific students/projects at risk, overdue tasks, reported blockers, or concrete rubric/mentoring next steps.\n"
            "- If data is missing for a student or project, state that clearly instead of guessing.\n"
            "- Format responses clearly with Markdown bullet points or short headings.\n\n"
            f"Faculty Advisor: {faculty_name}\n"
            f"Roster & Project Telemetry (JSON): {json.dumps(roster_context, ensure_ascii=False, default=str)}\n"
            f"Recent Conversation (JSON): {json.dumps((history or [])[-6:], ensure_ascii=False, default=str)}\n\n"
            f"Faculty Question: {question}"
        )

        client = genai.Client(
            api_key=self.api_key,
            http_options=types.HttpOptions(
                retry_options=types.HttpRetryOptions(attempts=1),
                timeout=20000,
            ),
        )
        response = generate_with_fallback(
            client=client,
            primary_model=self.model,
            contents=prompt,
        )
        used_model = getattr(response, "model_version", None) or self.model
        token_usage = extract_usage_metadata(response, model_name=used_model)
        self.last_token_usage = token_usage
        text = (getattr(response, "text", None) or "").strip() or "I could not generate a response right now."
        return text, token_usage
