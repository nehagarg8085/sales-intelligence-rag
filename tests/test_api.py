import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from sales_forecasting.main import app


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()

    @patch("sales_forecasting.main.answer_question")
    def test_valid_question(self, mock_answer):
        question = "What feature did participants request?"

        result = {
            "question": question,
            "answer": "Participants requested saved filters. [S1]",
            "status": "answered",
            "sources": [
                {
                    "source_id": "S1",
                    "chunk_id": "demo::chunk-0000",
                    "filename": "demo.txt",
                    "excerpt": "Participants requested saved filters.",
                }
            ],
            "retrieved_sources": [
                {
                    "chunk_id": "demo::chunk-0000",
                    "filename": "demo.txt",
                }
            ],
            "usage": None,
            "latency_ms": 1,
        }

        mock_answer.return_value = result

        response = self.client.post(
            "/ask",
            json={"question": question, "top_k": 2},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), result)
        mock_answer.assert_called_once_with(question=question, top_k=2)

    @patch("sales_forecasting.main.answer_question")
    def test_invalid_inputs_do_not_call_rag(self, mock_answer):
        invalid_requests = [
            {"question": "x", "top_k": 3},
            {"question": "What do users need?", "top_k": 0},
            {"question": "What do users need?", "top_k": 6},
        ]

        for request in invalid_requests:
            with self.subTest(request=request):
                response = self.client.post("/ask", json=request)
                self.assertEqual(response.status_code, 422)

        mock_answer.assert_not_called()

    @patch(
        "sales_forecasting.main.answer_question",
        side_effect=RuntimeError("Index not ready"),
    )
    def test_unavailable_rag_returns_503(self, mock_answer):
        response = self.client.post(
            "/ask",
            json={"question": "What do users need?", "top_k": 3},
        )

        self.assertEqual(response.status_code, 503)
        mock_answer.assert_called_once()


if __name__ == "__main__":
    unittest.main()
