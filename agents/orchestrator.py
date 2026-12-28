"""
Academic Project Mentorship Orchestrator
Coordinates the workflow across Feasibility, Scope Definition, Timeline,
and Skill Assessment Hub agents on a compatible common ground without modifying
the specialized agent implementations.
"""

import json
import os
from typing import Dict, Any, List

from google import genai
from google.genai import types
from .adaptive_planner_agent import AdaptivePlannerAgent
from .feasibility_agent import FeasibilityAgent
from .technology_stack_agent import TechnologyStackAgent, TechnologyStackReport
from .timeline_agent import TimelineAgent
from .skill_analysis_agent import SkillAnalysisAgent
from .Risk_assessment_agent import RiskAssessmentAgent
from .token_tracker import count_gemini_tokens, extract_usage_metadata

FALLBACK_MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]


class AgentOrchestrator:
    def __init__(self, mode: str = "local"):
        self.mode = mode
        self.feasibility_agent = FeasibilityAgent(mode=mode)
        self.timeline_agent = TimelineAgent()
        self.skill_analysis_agent = SkillAnalysisAgent()
        self.adaptive_planner_agent = AdaptivePlannerAgent()
        self.technology_stack_agent = None
        self.risk_assessment_agent = RiskAssessmentAgent()

    def _build_fast_client(self, api_key: str) -> genai.Client:
        return genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                retry_options=types.HttpRetryOptions(attempts=1),
                timeout=25000,
            ),
        )

    def _candidate_models(self, preferred: str | None = None) -> List[str]:
        ordered = []
        if preferred and preferred not in ("gemini-3.8-flash", "gemini-3.7-flash"):
            ordered.append(preferred)
        ordered.extend(FALLBACK_MODELS)
        if preferred and preferred not in ordered:
            ordered.append(preferred)
        return ordered

    def analyze_skills(
        self,
        student_profile: Dict[str, Any],
        skill_profile: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Generate a structured Skill Assessment Hub report for a student."""
        return self.skill_analysis_agent.analyze_skills(
            student_profile=student_profile,
            skill_profile=skill_profile,
        )

    def create_timeline(self, project: Dict[str, Any]) -> Dict[str, Any]:
        """Delegate timeline generation with all currently saved agent reports."""
        result = self.timeline_agent.generate_plan(
            project_title=project.get("title", "Academic Project"),
            idea_text=project.get("raw_description", ""),
            domain=project.get("domain", "General Computing"),
            feasibility_report=project.get("feasibility_report"),
            feasibility_score=project.get("feasibility_score"),
            student_skills=project.get("student_skills"),
            skill_report=project.get("skill_report"),
            scope_report=project.get("scope_report"),
            technology_stack_report=project.get("technology_stack_report"),
        )
        if isinstance(result, dict) and not result.get("token_usage"):
            model_used = self._candidate_models(os.getenv("GEMINI_MODEL"))[0]
            prompt_payload = json.dumps(
                {
                    "title": project.get("title", "Academic Project"),
                    "domain": project.get("domain", "General Computing"),
                    "raw_description": project.get("raw_description", ""),
                    "feasibility_report": project.get("feasibility_report"),
                    "scope_report": project.get("scope_report"),
                    "technology_stack_report": project.get("technology_stack_report"),
                    "skill_report": project.get("skill_report"),
                    "student_skills": project.get("student_skills"),
                },
                ensure_ascii=False,
                default=str,
            )
            result["token_usage"] = count_gemini_tokens(
                prompt_text=prompt_payload,
                response_text=json.dumps(result, ensure_ascii=False, default=str),
                model_name=model_used,
            )
        return result

    def create_risk_assessment(self, project):
        """
        Generate a project risk assessment report using a healthy Gemini model when available.
        """
        healthy_model = self._candidate_models(os.getenv("GEMINI_MODEL"))[0]
        if getattr(self.risk_assessment_agent, "gemini_model", None) in (
            None, "", "gemini-3.8-flash", "gemini-3.7-flash"
        ):
            self.risk_assessment_agent.gemini_model = healthy_model

        result = self.risk_assessment_agent.generate_risk_assessment(
            project_name=project.get("title", "Academic Project"),
            project_idea=project.get("raw_description", ""),
            domain=project.get("domain", "General Computing"),
            student_profile=project.get("student_profile", {}),
            feasibility_report=project.get("feasibility_report", {}),
            scope_report=project.get("scope_report", {}),
            technology_report=project.get("technology_stack_report", {}),
            timeline_report=project.get("timeline_report", {})
        )
        if isinstance(result, dict) and not result.get("token_usage"):
            model_used = result.get("model_used") or healthy_model
            prompt_payload = json.dumps(
                {
                    "title": project.get("title", "Academic Project"),
                    "raw_description": project.get("raw_description", ""),
                    "domain": project.get("domain", "General Computing"),
                    "student_profile": project.get("student_profile", {}),
                    "feasibility_report": project.get("feasibility_report", {}),
                    "scope_report": project.get("scope_report", {}),
                    "technology_stack_report": project.get("technology_stack_report", {}),
                    "timeline_report": project.get("timeline_report", {}),
                },
                ensure_ascii=False,
                default=str,
            )
            result["token_usage"] = count_gemini_tokens(
                prompt_text=prompt_payload,
                response_text=json.dumps(result, ensure_ascii=False, default=str),
                model_name=model_used if "gemini" in str(model_used) else healthy_model,
            )
        return result

    def create_scope(
        self,
        project: Dict[str, Any],
        student_skills: List[str] | None = None,
        revision_instruction: str | None = None,
    ) -> Dict[str, Any]:
        """Adapt project & feasibility data to scope_definition_agent without modifying it."""
        from . import scope_definition_agent as sda

        feasibility = project.get("feasibility_report") or {}
        if not isinstance(feasibility, dict):
            feasibility = {}

        skills_list = student_skills if isinstance(student_skills, list) else []
        skills_text = ", ".join(s.strip() for s in skills_list if isinstance(s, str) and s.strip())
        if not skills_text:
            skills_text = "General software engineering fundamentals"

        constraints = feasibility.get("key_assumptions_and_constraints", [])
        feasibility_summary = (
            f"Feasibility Score: {project.get('feasibility_score', 0)}% "
            f"({feasibility.get('feasibility_verdict', 'Reviewed')}). "
            f"Problem Formulation: {feasibility.get('problem_formulation', project.get('raw_description', ''))} "
            f"Constraints: {'; '.join(constraints) if isinstance(constraints, list) else ''}"
        ).strip()

        student_data = {
            "project_idea": project.get("title", "Academic Project"),
            "project_description": project.get("raw_description", ""),
            "technical_skills": skills_text,
            "project_duration": feasibility.get(
                "timeline_recommendation",
                "12 - 16 Weeks (Typical Capstone Semester)",
            ),
            "feasibility_analysis": feasibility_summary,
        }

        prompt = sda.create_scope_prompt(student_data)
        if revision_instruction:
            import json

            revision_context = {
                "existing_scope": project.get("scope_report") or {},
                "student_request": revision_instruction
            }

            prompt += """

SCOPE REVISION MODE:

Revise the existing project scope according to
the student's requested changes.

- Apply the requested modifications.
- Preserve unrelated project requirements.
- Update objectives and deliverables where necessary.
- Maintain consistency between in-scope and
  out-of-scope features.
- Keep the project realistic and achievable.
- Do not modify other agent reports.
- Return the complete revised ProjectScope.

Revision context:
""" + json.dumps(
                revision_context,
                ensure_ascii=False,
                default=str
            )
        api_key = getattr(sda, "api_key", None) or os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("Gemini API key is missing. Add GEMINI_API_KEY to your .env file.")

        client = self._build_fast_client(api_key)
        last_error = None
        for model_name in self._candidate_models(os.getenv("GEMINI_MODEL")):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=sda.ProjectScope,
                    ),
                )
                output_text = getattr(response, "text", None)
                if not output_text:
                    raise ValueError("Scope Definition Agent returned an empty response.")

                scope_data = sda.validate_scope(output_text)
                result = scope_data.model_dump()
                result["generated_by"] = f"Scope Definition Agent ({model_name})"
                result["token_usage"] = extract_usage_metadata(response, model_name=model_name)
                return result
            except Exception as err:
                last_error = err

        raise ValueError(f"Scope Definition Agent failed: {last_error}")

    def create_technology_stack(
        self,
        idea_text: str,
        domain: str,
        student_profile: Dict[str, Any],
        feasibility_report=None,
        scope_report=None
    ) -> Dict[str, Any]:
        candidate_models = self._candidate_models(os.getenv("GEMINI_MODEL"))
        primary_model = candidate_models[0]

        if (
            self.technology_stack_agent is None
            or getattr(self.technology_stack_agent, "model_name", None) != primary_model
        ):
            self.technology_stack_agent = TechnologyStackAgent(
                mode="gemini",
                model_name=primary_model,
            )

        last_error = None
        try:
            result = self.technology_stack_agent.recommend_stack(
                idea_text=idea_text,
                domain=domain,
                student_profile=student_profile,
                feasibility_report=feasibility_report or {},
                scope_report=scope_report or {}
            )
            if isinstance(result, dict):
                if not result.get("model"):
                    result["model"] = primary_model
                if not result.get("token_usage"):
                    prompt_payload = json.dumps(
                        {
                            "idea_text": idea_text,
                            "domain": domain,
                            "student_profile": student_profile,
                            "feasibility_report": feasibility_report or {},
                            "scope_report": scope_report or {},
                        },
                        ensure_ascii=False,
                        default=str,
                    )
                    result["token_usage"] = count_gemini_tokens(
                        prompt_text=prompt_payload,
                        response_text=json.dumps(result, ensure_ascii=False, default=str),
                        model_name=primary_model,
                    )
            return result
        except Exception as err:
            last_error = err

        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError(f"Technology Stack Agent failed: {last_error}")

        client = self._build_fast_client(api_key)
        prompt = (
            "You are the Technology Stack Agent for an academic project mentor.\n"
            "Analyze the project context and student skills to recommend a practical, cohesive tech stack.\n\n"
            f"Domain: {domain}\n"
            f"Project Idea: {idea_text}\n"
            f"Student Profile (JSON): {json.dumps(student_profile or {}, ensure_ascii=False, default=str)}\n"
            f"Feasibility Report (JSON): {json.dumps(feasibility_report or {}, ensure_ascii=False, default=str)}\n"
            f"Scope Report (JSON): {json.dumps(scope_report or {}, ensure_ascii=False, default=str)}\n"
        )

        for model_name in candidate_models:
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=TechnologyStackReport,
                    ),
                )
                output_text = getattr(response, "text", None)
                if not output_text:
                    raise ValueError("Technology Stack Agent fallback returned an empty response.")
                report = TechnologyStackReport.model_validate_json(output_text).model_dump()
                report["model"] = model_name
                report["generated_by"] = f"Technology Stack Agent ({model_name})"
                report["token_usage"] = extract_usage_metadata(response, model_name=model_name)
                return report
            except Exception as err:
                last_error = err

        raise ValueError(f"Technology Stack Agent failed: {last_error}")

    def adjust_project_plan(
        self,
        project: Dict[str, Any],
        tasks: List[Dict[str, Any]],
        progress_updates: List[Dict[str, Any]] | None = None,
        latest_update: Dict[str, Any] | None = None,
        student_skills: List[str] | None = None,
        risk_report: Dict[str, Any] | None = None,
        force_adjust: bool = False,
    ) -> Dict[str, Any]:
        """Evaluate progress updates/blockers and adjust timeline via AdaptivePlannerAgent."""
        return self.adaptive_planner_agent.adjust_plan(
            project=project,
            tasks=tasks,
            progress_updates=progress_updates,
            latest_update=latest_update,
            student_skills=student_skills,
            risk_report=risk_report,
            force_adjust=force_adjust,
        )

    def process_new_project_idea(
        self,
        idea_text: str,
        domain: str,
        student_profile: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Processes a newly submitted student project idea.
        Runs feasibility assessment and returns the encouraging kickoff package.
        """
        feasibility_result = self.feasibility_agent.evaluate_idea(
            idea_text=idea_text,
            domain=domain,
            student_profile=student_profile
        )

        prompt_model = self._candidate_models(os.getenv("GEMINI_MODEL"))[0]
        try:
            prompt_text = self.feasibility_agent.prompt_template.format(
                idea_text=idea_text,
                domain=domain,
                student_name=student_profile.get("name", "Student"),
                degree=student_profile.get("degree", "B.Tech / B.E."),
                skills=", ".join(student_profile.get("skills", []) or []) or "None listed",
                interests=", ".join(student_profile.get("interests", []) or []) or "Not specified",
            )
        except Exception:
            prompt_text = f"Domain: {domain}\nIdea: {idea_text}\nProfile: {json.dumps(student_profile, default=str)}"

        token_usage = count_gemini_tokens(
            prompt_text=prompt_text,
            response_text=json.dumps(feasibility_result, ensure_ascii=False, default=str),
            model_name=prompt_model,
        )
        if isinstance(feasibility_result, dict):
            feasibility_result["token_usage"] = token_usage

        return {
            "status": "evaluated",
            "welcome_banner": feasibility_result.get("welcome_banner", "Let's start working on it!"),
            "feasibility_score": feasibility_result.get("feasibility_score", 0),
            "feasibility_verdict": feasibility_result.get("feasibility_verdict", ""),
            "feasibility_report": feasibility_result,
            "token_usage": token_usage,
        }
