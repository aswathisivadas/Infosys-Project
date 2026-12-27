import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from agents.chatbot_memory import ChatbotMemory
from models import Base, User, ProjectIdea, ChatThread


class TestChatThreadHistory(unittest.TestCase):
    def test_history_preserves_thread_and_timestamps(self):
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        try:
            with Session(engine) as db:
                user = User(name="Test Student", email="test@example.com", password_hash="test")
                db.add(user)
                db.flush()
                project = ProjectIdea(user_id=user.id, title="Test", raw_description="Test", domain="General")
                db.add(project)
                db.flush()
                first = ChatThread(project_id=project.id, user_id=user.id, title="First")
                second = ChatThread(project_id=project.id, user_id=user.id, title="Second")
                db.add_all([first, second])
                db.commit()
                memory = ChatbotMemory()
                memory.save_conversation(db, project.id, user.id, "First question", "First reply", thread_id=first.id)
                memory.save_conversation(db, project.id, user.id, "Second question", "Second reply", thread_id=second.id)
                history = memory.load_history(db, project.id, user.id, limit=None, thread_id=first.id)
                self.assertEqual([row["content"] for row in history], ["First question", "First reply"])
                self.assertTrue(all(row["created_at"] for row in history))
                self.assertEqual(len(memory.load_history(db, project.id, user.id, limit=1, thread_id=second.id)), 1)
        finally:
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
