"""Adaptive Progress & Plan Re-Planning Agent (Milestone 3).

Analyzes student task completion, weekly progress reports, blockers/challenges,
and risk signals, then invokes the Gemini agent pipeline to dynamically adjust
remaining timeline weeks while preserving completed milestones.
"""

import json
import os
from typing import Any, Dict, List

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from .timeline_agent import TimelinePlan
from .token_tracker import extract_usage_metadata

load_dotenv()

FALLBACK_MODELS = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite")

BLOCKER_TERMS = (
    "stuck",
    "block",
    "blocked",
    "blocker",
    "delay",
    "delayed",
    "behind",
    "unable",
    "cannot",
    "can't",
    "error",
    "issue",
    "problem",
    "difficult",
    "struggling",
    "unavailable",
    "missing",
    "failed",
    "crash",
    "bug",
    "slow",
    "deadline",
    "extend",
    "reschedule",
    "adjust",
)


class AdaptivePlanOutput(BaseModel):
    schedule_health: str = Field(
        description="One of: On Track, At Risk, Behind Schedule"
    )
    trigger_reason: str = Field(
        description="Clear explanation of why the plan was adjusted or kept steady."
    )
    blockers_identified: List[str] = Field(default_factory=list)
    mitigation_actions: List[str] = Field(default_factory=list)
    changes_made: List[str] = Field(default_factory=list)
    adjusted_timeline: TimelinePlan


class AdaptivePlannerAgent:
    """Evaluates project progress and triggers adaptive timeline adjustments."""

    def __init__(self):
        self.api_key = os.getenv("GEMINI_API_KEY")
        self.preferred_model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

    def _candidate_models(self) -> List[str]:
        models: List[str] = []
        if self.preferred_model and self.preferred_model not in ("gemini-3.8-flash", "gemini-3.7-flash"):
            models.append(self.preferred_model)
        for m in FALLBACK_MODELS:
            if m not in models:
                models.append(m)
        models.append("gemini-3.5-flash-lite")
        return models

    @staticmethod
    def assess_progress_signals(
        timeline: Dict[str, Any],
        tasks: List[Dict[str, Any]],
        progress_updates: List[Dict[str, Any]],
        latest_update: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        """Deterministically evaluate schedule health, lag, and reported blockers."""
        current_week = 1
        if latest_update and isinstance(latest_update.get("week_number"), int):
            current_week = latest_update["week_number"]
        elif progress_updates:
            current_week = max(
                int(u.get("week_number", 1))
                for u in progress_updates
                if isinstance(u.get("week_number"), int)
            )
        else:
            in_prog_weeks = [
                int(t.get("week_number", 1))
                for t in tasks
                if t.get("status") in ("in_progress", "completed")
            ]
            if in_prog_weeks:
                current_week = max(in_prog_weeks)

        total_tasks = len(tasks)
        completed_tasks = sum(1 for t in tasks if t.get("status") == "completed")
        completion_pct = round((completed_tasks / total_tasks) * 100, 1) if total_tasks else 0.0

        overdue_tasks = [
            t for t in tasks
            if int(t.get("week_number", 1)) < current_week
            and t.get("status") != "completed"
        ]

        challenges_text = ""
        pending_text = ""
        comments_text = ""
        if latest_update:
            challenges_text = str(latest_update.get("challenges") or "").strip()
            pending_text = str(latest_update.get("pending_summary") or "").strip()
            comments_text = str(latest_update.get("student_comments") or "").strip()

        combined_text = f"{challenges_text} {pending_text} {comments_text}".lower()
        has_blocker_keywords = any(term in combined_text for term in BLOCKER_TERMS)
        has_challenges = bool(challenges_text) or has_blocker_keywords

        if len(overdue_tasks) >= 2 or (has_challenges and overdue_tasks):
            health = "Behind Schedule"
        elif overdue_tasks or has_challenges or (pending_text and current_week >= 2):
            health = "At Risk"
        else:
            health = "On Track"

        should_adjust = bool(overdue_tasks or has_challenges or pending_text)

        return {
            "current_week": current_week,
            "total_tasks": total_tasks,
            "completed_tasks": completed_tasks,
            "completion_percentage": completion_pct,
            "overdue_task_count": len(overdue_tasks),
            "overdue_tasks": [
                f"Week {t.get('week_number')}: {t.get('task_title')}"
                for t in overdue_tasks[:10]
            ],
            "has_challenges": has_challenges,
            "schedule_health": health,
            "should_adjust": should_adjust,
        }

    def adjust_plan(
        self,
        *,
        project: Dict[str, Any],
        tasks: List[Dict[str, Any]],
        progress_updates: List[Dict[str, Any]],
        latest_update: Dict[str, Any] | None = None,
        student_skills: List[str] | None = None,
        risk_report: Dict[str, Any] | None = None,
        force_adjust: bool = False,
    ) -> Dict[str, Any]:
        """Run adaptive re-planning on the project's timeline via Gemini."""
        timeline = project.get("timeline")
        if not isinstance(timeline, dict) or not timeline.get("weeks"):
            raise ValueError("Generate a project timeline before running adaptive plan adjustments.")

        signals = self.assess_progress_signals(
            timeline=timeline,
            tasks=tasks,
            progress_updates=progress_updates,
            latest_update=latest_update,
        )

        if not force_adjust and not signals["should_adjust"]:
            return {
                "adjustment_applied": False,
                "schedule_health": signals["schedule_health"],
                "trigger_reason": (
                    f"Week {signals['current_week']} progress is on track with "
                    f"{signals['overdue_task_count']} overdue tasks and no blockers reported."
                ),
                "blockers_identified": [],
                "mitigation_actions": [
                    "Continue executing upcoming tasks as scheduled in your current timeline."
                ],
                "changes_made": [],
                "signals": signals,
                "adjusted_timeline": None,
                "token_usage": {
                    "model": "none",
                    "prompt_tokens": 0,
                    "response_tokens": 0,
                    "thoughts_tokens": 0,
                    "total_tokens": 0,
                    "source": "deterministic_check",
                },
            }

        if not self.api_key:
            raise ValueError("Gemini API key is missing. Add GEMINI_API_KEY to your .env file.")

        context = {
            "project_title": project.get("title", "Academic Project"),
            "domain": project.get("domain", "Computing"),
            "student_skills": student_skills or [],
            "progress_signals": signals,
            "current_timeline": timeline,
            "task_statuses": [
                {
                    "week_number": t.get("week_number"),
                    "task_title": t.get("task_title"),
                    "status": t.get("status"),
                }
                for t in tasks
            ],
            "latest_progress_update": latest_update or (progress_updates[0] if progress_updates else {}),
            "recent_updates": progress_updates[:5],
            "saved_risk_summary": (risk_report or {}).get("risk_summary", ""),
            "saved_risks": [
                {
                    "category": r.get("risk_category"),
                    "description": r.get("risk_description"),
                    "mitigation": r.get("mitigation_strategy"),
                }
                for r in ((risk_report or {}).get("identified_risks") or [])[:5]
            ],
        }

        prompt = f"""
You are Mentora's Adaptive Project Re-Planning Agent (Milestone 3).
A student has submitted a progress update / task status / blocker report.
Analyze their actual progress against the saved timeline and adapt the remaining plan.

Project & Progress Context (JSON):
{json.dumps(context, ensure_ascii=False, default=str)}

Rules:
1. Keep the project_title equal to "{project.get('title', 'Academic Project')}".
2. Preserve already-completed weeks and completed task titles so prior progress is never erased.
3. For overdue tasks from earlier weeks (before Week {signals['current_week']}) or reported blockers/challenges:
   - Re-allocate incomplete tasks into Week {signals['current_week']} and subsequent weeks sensibly.
   - Add concrete blocker-resolution / mitigation tasks where needed.
   - Adjust week effort (duration_days 1..7), dependencies (only earlier weeks), or extend duration_weeks within 4..16 weeks if needed to keep workload realistic.
4. Set schedule_health accurately to "On Track", "At Risk", or "Behind Schedule".
5. Provide concise, actionable blockers_identified, mitigation_actions, and changes_made summarizing exactly what changed from the previous plan.
6. Ensure adjusted_timeline has sequential week_number values 1..duration_weeks with valid backward-only dependencies.
"""

        client = genai.Client(
            api_key=self.api_key,
            http_options=types.HttpOptions(
                retry_options=types.HttpRetryOptions(attempts=1),
                timeout=25000,
            ),
        )

        last_error = None
        for model_name in self._candidate_models():
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=AdaptivePlanOutput,
                    ),
                )
                text = getattr(response, "text", None)
                if not text:
                    raise ValueError("Gemini returned an empty adaptive plan adjustment.")

                parsed = AdaptivePlanOutput.model_validate_json(text)
                parsed.adjusted_timeline.project_title = project.get("title", "Academic Project")
                adjusted_tl = parsed.adjusted_timeline.model_dump()
                adjusted_tl["generated_by"] = "Gemini"
                adjusted_tl["model"] = model_name
                adjusted_tl["adjusted_from_progress"] = True

                token_usage = extract_usage_metadata(response, model_name=model_name)

                return {
                    "adjustment_applied": True,
                    "schedule_health": parsed.schedule_health,
                    "trigger_reason": parsed.trigger_reason,
                    "blockers_identified": parsed.blockers_identified,
                    "mitigation_actions": parsed.mitigation_actions,
                    "changes_made": parsed.changes_made,
                    "signals": signals,
                    "adjusted_timeline": adjusted_tl,
                    "token_usage": token_usage,
                }
            except Exception as err:
                last_error = err

        raise ValueError(f"Adaptive re-planning failed across Gemini models: {last_error}")
