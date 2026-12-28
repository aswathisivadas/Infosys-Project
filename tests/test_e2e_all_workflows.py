import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app import app, orchestrator
from database import SessionLocal, init_db
from models import TokenUsageLog


class TestE2EAllWorkflows(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()
        with app.app_context():
            init_db()

    def test_end_to_end_student_and_faculty_workflows(self):
        # 1. Register & onboard student
        res = self.client.post(
            "/api/auth/register",
            json={
                "name": "Priya Nair",
                "email": "priya.e2e@university.edu",
                "password": "Password123!",
                "role": "student",
            },
        )
        self.assertEqual(res.status_code, 200)
        student_id = res.get_json()["user"]["id"]

        self.client.post(
            "/api/user/profile",
            json={
                "name": "Priya Nair",
                "degree": "B.Tech CSE",
                "department": "Computer Science",
                "semester": "7th",
                "institution": "NIT",
                "roll_number": "CS701",
                "skills": ["Python", "Flask", "SQLite"],
                "interests": ["AI Engineering"],
            },
        )

        # 2. Skill Assessment Report -> verifies token_usage + TokenUsageLog
        fake_skill_report = {
            "readiness_score": 82,
            "readiness_level": "Project Ready",
            "executive_summary": "Solid Python and Flask fundamentals.",
            "category_breakdown": [],
            "core_strengths": ["Python backend"],
            "skill_gaps": ["Automated E2E testing"],
            "recommended_next_skills": ["Pytest"],
            "suitable_project_domains": ["AI Systems"],
            "action_plan": ["Add unit tests early"],
            "generated_by": "Gemini",
            "model": "gemini-3.5-flash-lite",
            "token_usage": {
                "model": "gemini-3.5-flash-lite",
                "prompt_tokens": 180,
                "response_tokens": 210,
                "thoughts_tokens": 0,
                "total_tokens": 390,
                "source": "gemini_usage_metadata",
            },
        }
        with patch.object(orchestrator, "analyze_skills", return_value=fake_skill_report):
            sk_res = self.client.post(
                "/api/skills/report",
                json={"languages": ["Python"], "frameworks": ["Flask"], "tools": ["Git"], "technologies": ["SQLite"]},
            )
        self.assertEqual(sk_res.status_code, 200)
        self.assertEqual(sk_res.get_json()["token_usage"]["total_tokens"], 390)

        # 3. Idea Submission
        with patch(
            "agents.orchestrator.count_gemini_tokens",
            return_value={
                "model": "gemini-3.5-flash-lite",
                "prompt_tokens": 120,
                "response_tokens": 380,
                "thoughts_tokens": 0,
                "total_tokens": 500,
                "source": "gemini_count_tokens",
            },
        ):
            sub_res = self.client.post(
                "/api/project/submit",
                json={
                    "title": "Mentora E2E Capstone",
                    "domain": "Natural Language Processing & LLMs",
                    "idea_text": "Build an academic project mentorship platform with adaptive timelines and token tracking.",
                },
            )
        self.assertEqual(sub_res.status_code, 200)
        pid = sub_res.get_json()["project"]["id"]

        # 4. Scope, Tech Stack, Timeline, Risk, Documentation
        fake_scope = {
            "project_title": "Mentora E2E Capstone",
            "problem_statement": "Guide capstone projects.",
            "objectives": ["Automate milestones"],
            "project_scope": "Full web platform",
            "in_scope": ["Adaptive tracking"],
            "out_of_scope": ["Hardware robotics"],
            "functional_requirements": ["Progress tracker"],
            "non_functional_requirements": ["Fast responses"],
            "assumptions": ["Weekly updates"],
            "limitations": ["SQLite single node"],
            "expected_outcomes": ["Deployable portal"],
            "token_usage": {"model": "gemini-3.5-flash-lite", "prompt_tokens": 200, "response_tokens": 300, "total_tokens": 500},
        }
        fake_stack = {
            "project_summary": "Flask + SQLite + Gemini.",
            "recommended_stack": [{"component": "Backend", "technology": "Flask", "reason": "Fast", "difficulty": "Easy", "alternatives": ["FastAPI"]}],
            "matched_skills": ["Python", "Flask"],
            "skill_gaps": ["Docker"],
            "learning_resources": ["Flask docs"],
            "compatibility_notes": ["Lightweight"],
            "estimated_complexity": "Moderate",
            "overall_reasoning": "Matches student strengths.",
            "token_usage": {"model": "gemini-3.5-flash-lite", "prompt_tokens": 220, "response_tokens": 280, "total_tokens": 500},
        }
        fake_timeline = {
            "duration_weeks": 4,
            "summary": "4-week capstone sprint.",
            "assumptions": ["Academic calendar alignment"],
            "generated_by": "Gemini",
            "weeks": [
                {"week_number": 1, "title": "Setup", "duration_days": 5, "tasks": ["Init repo", "Configure DB"], "deliverables": ["Schema"], "dependencies": []},
                {"week_number": 2, "title": "Core APIs", "duration_days": 6, "tasks": ["Build routes"], "deliverables": ["API"], "dependencies": [1]},
            ],
            "token_usage": {"model": "gemini-3.5-flash-lite", "prompt_tokens": 300, "response_tokens": 400, "total_tokens": 700},
        }
        fake_risk = {
            "status": "success",
            "project_name": "Mentora E2E Capstone",
            "overall_risk_level": "Medium",
            "total_risks": 1,
            "risk_summary": "Manageable timeline risk.",
            "identified_risks": [
                {
                    "risk_id": "RISK-001",
                    "risk_category": "Schedule Risk",
                    "risk_description": "API delays",
                    "likelihood": "Medium",
                    "impact": "Medium",
                    "risk_score": 4,
                    "priority": "Medium",
                    "mitigation_strategy": "Weekly milestone review",
                    "contingency_plan": "Trim optional charts",
                    "status": "Open",
                }
            ],
            "recommendations": ["Review weekly"],
            "token_usage": {"model": "gemini-3.5-flash-lite", "prompt_tokens": 250, "response_tokens": 250, "total_tokens": 500},
        }

        with patch.object(orchestrator, "create_scope", return_value=fake_scope):
            self.assertEqual(self.client.post(f"/api/project/{pid}/scope").status_code, 200)
        with patch.object(orchestrator, "create_technology_stack", return_value=fake_stack):
            self.assertEqual(self.client.post(f"/api/project/{pid}/technology-stack").status_code, 200)
        with patch.object(orchestrator, "create_timeline", return_value=fake_timeline):
            self.assertEqual(self.client.post(f"/api/project/{pid}/timeline").status_code, 200)
        with patch.object(orchestrator, "create_risk_assessment", return_value=fake_risk):
            self.assertEqual(self.client.post(f"/api/project/{pid}/risk-assessment").status_code, 200)

        # 5. Student Universal Token Summary checks all recorded features
        tok_res = self.client.get("/api/tokens/summary")
        self.assertEqual(tok_res.status_code, 200)
        tok_data = tok_res.get_json()
        features = {f["feature"] for f in tok_data["by_feature"]}
        self.assertIn("Skill Assessment", features)
        self.assertIn("Idea Submission (Feasibility)", features)
        self.assertIn("Scope Definition", features)
        self.assertIn("Technology Stack", features)
        self.assertIn("Timeline Planning", features)
        self.assertIn("Risk Assessment", features)
        self.assertEqual(tok_data["totals"]["total_tokens"], 3090)

        # 6. Register Faculty Advisor + Establish Supervision
        self.client.post("/api/auth/logout")
        fac_res = self.client.post(
            "/api/auth/register",
            json={
                "name": "Dr. Kavita Rao",
                "email": "kavita.e2e@university.edu",
                "password": "FacultyPass123!",
                "role": "faculty",
            },
        )
        self.assertEqual(fac_res.status_code, 200)
        faculty_id = fac_res.get_json()["user"]["id"]

        # Student submits supervision request & faculty accepts
        self.client.post("/api/auth/login", json={"email": "priya.e2e@university.edu", "password": "Password123!"})
        req_res = self.client.post("/api/supervision/requests", json={"other_id": faculty_id})
        self.assertEqual(req_res.status_code, 200)

        self.client.post("/api/auth/login", json={"email": "kavita.e2e@university.edu", "password": "FacultyPass123!"})
        sup_list = self.client.get("/api/supervision").get_json()["requests"]
        self.assertTrue(sup_list)
        acc_res = self.client.post(f"/api/supervision/requests/{sup_list[0]['id']}", json={"action": "accepted"})
        self.assertEqual(acc_res.status_code, 200)

        # 7. Faculty Overview Analytics + Charts Telemetry
        ov_res = self.client.get("/api/faculty/overview")
        self.assertEqual(ov_res.status_code, 200)
        ov_data = ov_res.get_json()
        self.assertIn("metrics", ov_data)
        self.assertIn("analytics", ov_data)
        self.assertEqual(ov_data["analytics"]["stage_counts"]["Timeline"], 1)

        # 8. Faculty can open student project chatbot & chat
        page_res = self.client.get(f"/project/{pid}/chatbot")
        self.assertEqual(page_res.status_code, 200)
        with patch(
            "app.ChatbotIntentRouter.identify_intent",
            return_value={"action": "general_chat", "instruction": "Review Week 1"},
        ), patch(
            "app.MentorChatbotAgent.chat",
            return_value="Priya has completed Week 1 setup with Medium risk.",
        ):
            pchat_res = self.client.post(f"/api/project/{pid}/chat", json={"message": "Review Week 1"})
        self.assertEqual(pchat_res.status_code, 200)

        # 9. Faculty Built-in Co-Mentor Chat + Suggestions + Token Telemetry
        with patch(
            "agents.faculty_mentor_agent.FacultyMentorAgent.chat",
            return_value=(
                "Priya's project has Medium risk and is on Week 1 setup.",
                {"model": "gemini-3.5-flash-lite", "prompt_tokens": 140, "response_tokens": 60, "thoughts_tokens": 0, "total_tokens": 200, "source": "gemini_usage_metadata"},
            ),
        ):
            fchat_res = self.client.post("/api/faculty/chat", json={"message": "Who has risks?", "student_id": student_id, "project_id": pid})
        self.assertEqual(fchat_res.status_code, 200)
        self.assertEqual(fchat_res.get_json()["token_usage"]["total_tokens"], 200)

        fhist_res = self.client.get("/api/faculty/chat/history")
        self.assertEqual(fhist_res.status_code, 200)
        self.assertEqual(fhist_res.get_json()["token_totals"]["total_tokens"], 200)

        fac_tok = self.client.get("/api/tokens/summary").get_json()
        self.assertEqual(fac_tok["totals"]["total_tokens"], 200)
        self.assertEqual(fac_tok["roster_totals"]["total_tokens"], 3090)

        # 10. Faculty QA Diagnostics & Deliverables
        diag = self.client.get("/api/faculty/diagnostics").get_json()
        self.assertTrue(diag["success"])
        self.assertTrue(diag["summary"]["healthy"], diag)

        deliv = self.client.get("/api/faculty/deliverables").get_json()
        self.assertEqual(len(deliv["deliverables"]), 3)
        self.assertTrue(all(d["available"] for d in deliv["deliverables"]))


if __name__ == "__main__":
    unittest.main()
