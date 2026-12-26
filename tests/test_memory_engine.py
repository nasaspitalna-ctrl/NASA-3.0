import tempfile
import unittest
from pathlib import Path

from memory.memory_engine import MemoryEngine


class MemoryEngineTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / "test_memory.db"
        self.memory = MemoryEngine(self.db_path)

    def tearDown(self):
        self.temp.cleanup()

    def test_create_session_and_messages(self):
        session = self.memory.create_session("Test session")
        self.memory.add_message(session, "user", "Build a Python app")
        self.memory.add_message(session, "assistant", "I will plan it")

        messages = self.memory.get_messages(session)

        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[0]["role"], "user")

    def test_search_messages(self):
        session = self.memory.create_session()
        self.memory.add_message(session, "user", "Python project")

        results = self.memory.search_messages("Python")
        self.assertEqual(len(results), 1)

    def test_task_lifecycle(self):
        task_id = self.memory.create_task("Create API")
        self.assertTrue(
            self.memory.update_task(task_id, "in_progress")
        )
        self.assertEqual(
            self.memory.list_tasks()[0]["status"],
            "in_progress"
        )

    def test_invalid_task_status(self):
        task_id = self.memory.create_task("Test")
        with self.assertRaises(ValueError):
            self.memory.update_task(task_id, "unknown")

    def test_knowledge_verification(self):
        self.memory.add_knowledge(
            "Python",
            "Python supports classes",
            source="Test",
            verified=True
        )
        results = self.memory.search_knowledge(
            "Python",
            verified_only=True
        )
        self.assertEqual(len(results), 1)

    def test_project_storage(self):
        self.memory.create_project(
            "Demo",
            "workspace/Demo",
            "Test project"
        )
        self.assertEqual(len(self.memory.list_projects()), 1)

    def test_invalid_message_role(self):
        session = self.memory.create_session()
        with self.assertRaises(ValueError):
            self.memory.add_message(session, "admin", "Test")


    def test_get_messages_returns_latest_messages_in_order(self):
        session = self.memory.create_session("Long history")

        for index in range(1005):
            self.memory.add_message(
                session,
                "user",
                f"message-{index:04d}"
            )

        messages = self.memory.get_messages(session, limit=20)

        self.assertEqual(len(messages), 20)
        self.assertEqual(messages[0]["content"], "message-0985")
        self.assertEqual(messages[-1]["content"], "message-1004")

        contents = [item["content"] for item in messages]
        self.assertEqual(contents, sorted(contents))


if __name__ == "__main__":
    unittest.main(verbosity=2)