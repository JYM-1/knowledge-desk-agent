from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path

TEMP_DATA_DIR = Path(tempfile.mkdtemp(prefix="kb_agent_test_"))
SOURCE_DOCS = Path(__file__).resolve().parents[1] / "data" / "docs"
shutil.copytree(SOURCE_DOCS, TEMP_DATA_DIR / "docs")

os.environ["KB_DATA_DIR"] = str(TEMP_DATA_DIR)
os.environ["KB_VECTOR_STORE"] = "local"
os.environ["KB_LLM_PROVIDER"] = "mock"
os.environ["KB_AUTO_INGEST"] = "true"
os.environ["KB_SEED_DEMO"] = "true"
os.environ["KB_DEMO_OPEN_APPROVAL"] = "true"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


class AgentSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.client.__exit__(None, None, None)
        shutil.rmtree(TEMP_DATA_DIR, ignore_errors=True)

    def test_health_and_knowledge_index(self) -> None:
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "ok")
        self.assertGreaterEqual(data["knowledge"]["documents"], 10)
        self.assertGreater(data["knowledge"]["chunks"], 20)
        self.assertIn("create_ticket", data["tools"])

    def test_knowledge_answer_has_citations_and_trace(self) -> None:
        response = self.client.post(
            "/api/chat",
            json={"message": "年假有多少天？怎么计算？", "user_id": "demo-user"},
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["intent"], "knowledge_query")
        self.assertGreaterEqual(len(data["citations"]), 1)
        self.assertIn("[1]", data["reply"])
        self.assertIn("5 天", data["reply"])
        nodes = [step["node"] for step in data["trace"]]
        self.assertIn("retrieve", nodes)
        self.assertIn("validate", nodes)
        self.assertGreaterEqual(data["confidence"], 0.2)

    def test_low_confidence_answer_is_refused(self) -> None:
        response = self.client.post(
            "/api/chat",
            json={"message": "公司年会有抽奖奖品吗？", "user_id": "demo-user"},
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["citations"], [])
        self.assertIn("没有检索到足够可靠的依据", data["reply"])

    def test_create_confirm_and_approve_ticket(self) -> None:
        response = self.client.post(
            "/api/chat",
            json={"message": "财务部三楼打印机坏了，帮我报修，影响报销打印", "user_id": "demo-user"},
        )
        data = response.json()
        self.assertEqual(data["intent"], "create_ticket")
        pending = data["pending_action"]
        self.assertIsNotNone(pending)
        self.assertEqual(pending["type"], "create_ticket")

        confirmed = self.client.post(
            "/api/chat/confirm",
            json={
                "session_id": data["session_id"],
                "action_id": pending["id"],
                "decision": "confirm",
                "actor": "demo-user",
            },
        ).json()
        ticket = confirmed.get("ticket") or {}
        self.assertTrue(ticket.get("code", "").startswith("T"))
        self.assertEqual(ticket.get("status"), "pending_approval")

        approved = self.client.post(
            f"/api/tickets/{ticket['code']}/approve",
            json={"decision": "approve", "comment": "同意", "approver": "demo-approver"},
            headers={"X-User-Role": "approver"},
        )
        self.assertEqual(approved.status_code, 200)
        self.assertEqual(approved.json()["status"], "approved")

        detail = self.client.get(f"/api/tickets/{ticket['code']}").json()
        self.assertEqual(detail["status"], "approved")
        self.assertGreaterEqual(len(detail["events"]), 2)

    def test_query_my_tickets(self) -> None:
        response = self.client.post(
            "/api/chat",
            json={"message": "查询我的工单", "user_id": "demo-user"},
        )
        data = response.json()
        self.assertEqual(data["intent"], "query_ticket")
        self.assertIn("工单", data["reply"])

    def test_text_ingest_and_search(self) -> None:
        ingest = self.client.post(
            "/api/knowledge/text",
            json={
                "title": "测试用值班制度",
                "category": "信息技术",
                "content": "## 值班安排\n\n研发中心实行每周轮值制度，值班人员需在 18:30 前完成交接，并记录当天的系统告警与处理结果。",
            },
        )
        self.assertEqual(ingest.status_code, 200)
        search = self.client.get("/api/knowledge/search", params={"q": "研发值班交接时间"})
        self.assertEqual(search.status_code, 200)
        citations = search.json()["citations"]
        self.assertTrue(any("值班" in item["doc_title"] for item in citations))

    def test_feedback_and_dashboard(self) -> None:
        chat = self.client.post(
            "/api/chat",
            json={"message": "密码多久换一次？", "user_id": "demo-user"},
        ).json()
        feedback = self.client.post(
            "/api/feedback",
            json={"message_id": chat["message_id"], "rating": 1, "comment": "答案准确"},
        )
        self.assertEqual(feedback.status_code, 200)
        dashboard = self.client.get("/api/dashboard").json()
        self.assertGreater(dashboard["queries"]["feedback_total"], 0)
        self.assertGreater(dashboard["queries"]["positive_rate"], 0)
        self.assertIn("intents", dashboard)
        self.assertIn("tickets", dashboard)


if __name__ == "__main__":
    unittest.main()
