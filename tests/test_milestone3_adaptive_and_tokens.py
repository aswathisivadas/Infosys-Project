import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app import app, orchestrator
from database import SessionLocal, init_db
from models import AgentLog, ChatMessage, PlanAdjustment, ProjectIdea, ProjectTask
from agents.token_tracker import extract_usage_metadata, merge_token_usage


class TestMilestone3AndTokens(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()
        with app.app_context():
            init_db()

    def _register_and_login(self, email: str):
        res = self.client.post(
            "/api/auth/register",
            json={
                "name": "Aarav Verma",
                "email": email,
                "password": "StrongPassword123",
                "role": "student",
            },
        )
        self.assertEqual(res.status_code, 200)
        self.client.post(
            "/api/user/profile",
            json={
                "name": "Aarav Verma",
                "degree": "B.Tech CSE",
                "department": "Computer Science",
                "semester": "6th Semester",
                "institution": "ABC Institute",
                "roll_number": "CS2024-019",
                "skills": ["Python", "Flask", "SQLite"],
                "interests": ["AI Systems"],
            },
        )

    def test_token_tracker_helpers(self):
        fake_response = SimpleNamespace(
            usage_metadata=SimpleNamespace(
                prompt_token_count=120,
                candidates_token_count=85,
                thoughts_token_count=15,
                total_token_count=220,
            )
        )
        usage = extract_usage_metadata(fake_response, model_name="gemini-3.5-flash-lite")
        self.assertEqual(usage["model"], "gemini-3.5-flash-lite")
        self.assertEqual(usage["prompt_tokens"], 120)
        self.assertEqual(usage["response_tokens"], 85)
        self.assertEqual(usage["thoughts_tokens"], 15)
        self.assertEqual(usage["total_tokens"], 220)

        merged = merge_token_usage(
            usage,
            {"model": "gemini-3.5-flash-lite", "prompt_tokens": 30, "response_tokens": 20, "total_tokens": 50},
        )
        self.assertEqual(merged["prompt_tokens"], 150)
        self.assertEqual(merged["response_tokens"], 105)
        self.assertEqual(merged["total_tokens"], 270)

    def test_idea_submission_records_and_returns_token_usage(self):
        self._register_and_login("idea.tokens@university.edu")

        mocked_usage = {
            "model": "gemini-3.5-flash-lite",
            "prompt_tokens": 111,
            "response_tokens": 222,
            "thoughts_tokens": 0,
            "total_tokens": 333,
            "source": "gemini_count_tokens",
        }

        with patch("agents.orchestrator.count_gemini_tokens", return_value=mocked_usage):
            res = self.client.post(
                "/api/project/submit",
                json={
                    "title": "Adaptive Energy Grid Monitor",
                    "domain": "Internet of Things (IoT) & Embedded Systems",
                    "idea_text": "Build an IoT campus microgrid energy monitor using ESP32 telemetry and anomaly detection alerts in Python.",
                },
            )

        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["token_usage"]["total_tokens"], 333)
        self.assertEqual(data["project"]["feasibility_report"]["token_usage"]["prompt_tokens"], 111)
        self.assertEqual(data["project"]["token_summary"]["total_tokens"], 333)

        db = SessionLocal()
        try:
            log = db.query(AgentLog).filter_by(project_idea_id=data["project"]["id"]).first()
            self.assertIsNotNone(log)
            self.assertEqual(log.token_usage["response_tokens"], 222)
        finally:
            db.close()

    def test_progress_update_triggers_adaptive_plan_adjustment_preserving_completed_tasks(self):
        self._register_and_login("adaptive.plan@university.edu")

        with patch(
            "agents.orchestrator.count_gemini_tokens",
            return_value={
                "model": "gemini-3.5-flash-lite",
                "prompt_tokens": 50,
                "response_tokens": 50,
                "thoughts_tokens": 0,
                "total_tokens": 100,
                "source": "gemini_count_tokens",
            },
        ):
            submit_res = self.client.post(
                "/api/project/submit",
                json={
                    "title": "Smart Attendance Tracker",
                    "domain": "Computer Vision & Deep Learning",
                    "idea_text": "Build an automated classroom attendance tracker with YOLO face detection and Flask analytics.",
                },
            )
        project_id = submit_res.get_json()["project"]["id"]

        baseline_timeline = {
            "duration_weeks": 4,
            "summary": "Initial 4-week execution roadmap.",
            "assumptions": ["Student works 10 hours/week."],
            "generated_by": "Gemini",
            "weeks": [
                {
                    "week_number": 1,
                    "title": "Setup & Data Collection",
                    "duration_days": 5,
                    "tasks": ["Configure Python environment", "Collect sample dataset"],
                    "deliverables": ["Working repo and sample images"],
                    "dependencies": [],
                },
                {
                    "week_number": 2,
                    "title": "Detection Model Prototype",
                    "duration_days": 6,
                    "tasks": ["Train YOLO detector", "Benchmark frame latency"],
                    "deliverables": ["Prototype detector script"],
                    "dependencies": [1],
                },
            ],
        }

        db = SessionLocal()
        try:
            proj = db.query(ProjectIdea).filter_by(id=project_id).first()
            proj.timeline = baseline_timeline
            db.commit()
        finally:
            db.close()

        prog_res = self.client.get(f"/api/project/{project_id}/progress")
        self.assertEqual(prog_res.status_code, 200)
        tasks = prog_res.get_json()["tasks"]
        self.assertEqual(len(tasks), 4)

        # Complete Week 1 Task 0
        patch_res = self.client.patch(
            f"/api/project/{project_id}/tasks/{tasks[0]['id']}",
            json={"status": "completed"},
        )
        self.assertEqual(patch_res.status_code, 200)

        adjusted_timeline = {
            "duration_weeks": 3,
            "summary": "Rebalanced timeline shifting heavy training to Week 3 after GPU driver blocker.",
            "assumptions": ["Fallback CPU inference for Week 2 validation."],
            "generated_by": "Gemini",
            "weeks": [
                {
                    "week_number": 1,
                    "title": "Setup & Data Collection",
                    "duration_days": 5,
                    "tasks": ["Configure Python environment", "Collect sample dataset"],
                    "deliverables": ["Working repo and sample images"],
                    "dependencies": [],
                },
                {
                    "week_number": 2,
                    "title": "CPU Baseline & Driver Recovery",
                    "duration_days": 5,
                    "tasks": ["Run lightweight OpenCV Haar fallback", "Resolve CUDA driver mismatch"],
                    "deliverables": ["CPU baseline pipeline"],
                    "dependencies": [1],
                },
                {
                    "week_number": 3,
                    "title": "YOLO Optimization & Flask UI",
                    "duration_days": 6,
                    "tasks": ["Train quantized YOLO model", "Integrate attendance dashboard"],
                    "deliverables": ["Integrated end-to-end demo"],
                    "dependencies": [2],
                },
            ],
        }

        fake_adj_result = {
            "adjustment_applied": True,
            "schedule_health": "Behind Schedule",
            "trigger_reason": "Week 1 task overdue and CUDA driver blocker reported in Week 2.",
            "blockers_identified": ["CUDA driver mismatch blocking YOLO training"],
            "mitigation_actions": ["Use CPU Haar fallback first while fixing drivers"],
            "changes_made": ["Split Week 2 into recovery + baseline", "Added Week 3 integration buffer"],
            "adjusted_timeline": adjusted_timeline,
            "token_usage": {
                "model": "gemini-3.5-flash-lite",
                "prompt_tokens": 310,
                "response_tokens": 190,
                "thoughts_tokens": 0,
                "total_tokens": 500,
                "source": "gemini_usage_metadata",
            },
        }

        with patch.object(orchestrator.adaptive_planner_agent, "adjust_plan", return_value=fake_adj_result):
            # Wire Flask app orchestrator's adaptive agent through app config override
            app.config["ADAPTIVE_ORCHESTRATOR"] = orchestrator
            try:
                upd_res = self.client.post(
                    f"/api/project/{project_id}/progress-updates",
                    json={
                        "week_number": 2,
                        "completed_summary": "Finished environment setup.",
                        "pending_summary": "Dataset cleanup and YOLO training still pending.",
                        "challenges": "Blocked by CUDA driver mismatch on lab machine.",
                        "student_comments": "Need timeline rebalanced for next week.",
                    },
                )
            finally:
                app.config.pop("ADAPTIVE_ORCHESTRATOR", None)

        self.assertEqual(upd_res.status_code, 201)
        upd_data = upd_res.get_json()
        self.assertTrue(upd_data["plan_adjustment"]["adjustment_applied"])
        self.assertEqual(upd_data["plan_adjustment"]["schedule_health"], "Behind Schedule")
        self.assertEqual(len(upd_data["timeline"]["weeks"]), 3)
        self.assertEqual(upd_data["token_usage"]["total_tokens"], 500)

        # Verify completed task status remained preserved after timeline resync
        completed_titles = [t["task_title"] for t in upd_data["tasks"] if t["status"] == "completed"]
        self.assertIn("Configure Python environment", completed_titles)

        hist_res = self.client.get(f"/api/project/{project_id}/plan-adjustments")
        self.assertEqual(hist_res.status_code, 200)
        adjustments = hist_res.get_json()["adjustments"]
        self.assertEqual(len(adjustments), 1)
        self.assertEqual(adjustments[0]["schedule_health"], "Behind Schedule")

    def test_chatbot_persists_and_returns_token_usage(self):
        self._register_and_login("chat.tokens@university.edu")

        with patch(
            "agents.orchestrator.count_gemini_tokens",
            return_value={"model": "gemini-3.5-flash-lite", "prompt_tokens": 40, "response_tokens": 60, "total_tokens": 100},
        ):
            project_id = self.client.post(
                "/api/project/submit",
                json={
                    "title": "Campus Chatbot",
                    "domain": "Natural Language Processing & LLMs",
                    "idea_text": "Build an academic advising FAQ assistant over university PDF guidelines.",
                },
            ).get_json()["project"]["id"]

        def fake_intent(self_obj, message, project_context, history=None):
            self_obj.last_token_usage = {
                "model": "gemini-3.5-flash-lite",
                "prompt_tokens": 80,
                "response_tokens": 10,
                "thoughts_tokens": 0,
                "total_tokens": 90,
                "source": "gemini_usage_metadata",
            }
            return {"action": "general_chat", "instruction": message}

        def fake_chat(self_obj, question, project_context, history=None):
            self_obj.last_token_usage = {
                "model": "gemini-3.5-flash-lite",
                "prompt_tokens": 220,
                "response_tokens": 130,
                "thoughts_tokens": 0,
                "total_tokens": 350,
                "source": "gemini_usage_metadata",
            }
            return "Start by chunking your syllabus PDFs into 500-character segments with metadata."

        with patch("app.ChatbotIntentRouter.identify_intent", fake_intent), patch(
            "app.MentorChatbotAgent.chat", fake_chat
        ):
            chat_res = self.client.post(
                f"/api/project/{project_id}/chat",
                json={"message": "How should I chunk my PDF documents?"},
            )

        self.assertEqual(chat_res.status_code, 200)
        chat_data = chat_res.get_json()
        self.assertTrue(chat_data["success"])
        self.assertEqual(chat_data["token_usage"]["prompt_tokens"], 300)
        self.assertEqual(chat_data["token_usage"]["response_tokens"], 140)
        self.assertEqual(chat_data["token_usage"]["total_tokens"], 440)
        self.assertEqual(chat_data["token_usage"]["model"], "gemini-3.5-flash-lite")
        self.assertEqual(chat_data["token_totals"]["total_tokens"], 440)

        hist_res = self.client.get(f"/api/project/{project_id}/chat/history")
        self.assertEqual(hist_res.status_code, 200)
        hist_data = hist_res.get_json()
        assistant_msgs = [m for m in hist_data["history"] if m["role"] == "assistant"]
        self.assertEqual(len(assistant_msgs), 1)
        self.assertEqual(assistant_msgs[0]["token_usage"]["total_tokens"], 440)
        self.assertEqual(hist_data["token_totals"]["total_tokens"], 440)

    def test_risk_assessment_endpoints(self):
        self._register_and_login("risk.agent@university.edu")

        with patch(
            "agents.orchestrator.count_gemini_tokens",
            return_value={"model": "gemini-3.5-flash-lite", "prompt_tokens": 40, "response_tokens": 60, "total_tokens": 100},
        ):
            project_id = self.client.post(
                "/api/project/submit",
                json={
                    "title": "Autonomous Drone Path Planner",
                    "domain": "Robotics & Embedded Systems",
                    "idea_text": "Simulate quadcopter obstacle avoidance using ROS2 Gazebo and depth sensors.",
                },
            ).get_json()["project"]["id"]

        fake_risk_report = {
            "status": "success",
            "project_name": "Autonomous Drone Path Planner",
            "overall_risk_level": "High",
            "total_risks": 1,
            "risk_summary": "ROS2 Gazebo hardware simulation adds setup and latency risks.",
            "identified_risks": [
                {
                    "risk_id": "RISK-001",
                    "risk_category": "Technical Risk",
                    "risk_description": "Dependency conflicts on Windows/WSL can stall simulation.",
                    "likelihood": "High",
                    "impact": "High",
                    "risk_score": 9,
                    "priority": "Critical",
                    "mitigation_strategy": "Use pre-configured Docker image early in Week 1.",
                    "contingency_plan": "Run headless Ubuntu VM for simulation benchmarking.",
                    "status": "Open",
                }
            ],
            "recommendations": ["Containerize ROS2 + Gazebo before integrating sensors."],
            "token_usage": {
                "model": "gemini-3.5-flash-lite",
                "prompt_tokens": 200,
                "response_tokens": 150,
                "thoughts_tokens": 0,
                "total_tokens": 350,
            },
        }

        with patch.object(orchestrator, "create_risk_assessment", return_value=fake_risk_report):
            post_res = self.client.post(f"/api/project/{project_id}/risk-assessment")
        self.assertEqual(post_res.status_code, 200)
        data = post_res.get_json()
        self.assertEqual(data["risk_assessment"]["overall_risk_level"], "High")
        self.assertEqual(data["token_usage"]["total_tokens"], 350)


if __name__ == "__main__":
    unittest.main()
