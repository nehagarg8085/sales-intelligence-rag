import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from openai import AzureOpenAI
load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@lru_cache(maxsize=1)
def get_llm():
    load_dotenv(PROJECT_ROOT / ".env", override=False)

    required_names = [
        "AZURE_OPENAI_ENDPOINT",
        "AZURE_OPENAI_API_KEY",
        "AZURE_OPENAI_DEPLOYMENT",
        "AZURE_OPENAI_API_VERSION",
    ]

    settings = {}

    for name in required_names:
        value = os.getenv(name, "").strip()

        if not value or "replace-with" in value:
            raise RuntimeError(
                f"Configure {name} in your project's .env file."
            )

        settings[name] = value

    client = AzureOpenAI(
        azure_endpoint=settings["AZURE_OPENAI_ENDPOINT"],
        api_key=settings["AZURE_OPENAI_API_KEY"],
        api_version=settings["AZURE_OPENAI_API_VERSION"],
        timeout=30.0,
        max_retries=1,
    )

    return client, settings["AZURE_OPENAI_DEPLOYMENT"]


if __name__ == "__main__":
    client, deployment = get_llm()

    response = client.chat.completions.create(
        model=deployment,
        messages=[
            {
                "role": "user",
                "content": "Reply with the single word OK.",
            }
        ],
    )

    message = response.choices[0].message

    if message.refusal or not message.content:
        raise RuntimeError("The deployment did not return a text response.")

    print(message.content)