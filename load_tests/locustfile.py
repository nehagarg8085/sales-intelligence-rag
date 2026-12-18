
import os

from locust import HttpUser, task, between


QUESTIONS = [
    "What fails when an Orion pilot customer exports a report using a custom date range?",
    "In the Orion usability study, how many participants could not locate the CSV export button?",
    "What feature did Orion participant P01 request, and why?",
    "What was the Orion pilot's exact sales revenue in July 2026?",
]


class RAGUser(HttpUser):
    wait_time = between(2, 5)

    @task
    def ask_question(self):
        import random

        question = random.choice(QUESTIONS)

        self.client.post(
            "/ask",
            json={
                "question": question,
                "top_k": 3,
            },
            name="/ask",
            timeout=45,
        )
