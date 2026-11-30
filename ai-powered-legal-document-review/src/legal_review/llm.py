import json
import os


class AzureChat:
    def __init__(self, endpoint: str, key: str, deployment: str):
        from openai import OpenAI

        self.client = OpenAI(
            base_url=endpoint.rstrip("/") + "/openai/v1/",
            api_key=key,
            max_retries=2,
        )
        self.deployment = deployment

    @classmethod
    def from_env(cls):
        endpoint = os.getenv("AZURE_OPENAI_ENDPOINT") or os.getenv("AZURE_AI_ENDPOINT", "")
        key = os.getenv("AZURE_OPENAI_API_KEY") or os.getenv("AZURE_AI_KEY", "")
        deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4.1-mini")
        if not endpoint or not key or key.startswith("<"):
            return None
        return cls(endpoint, key, deployment)

    def ask_json(self, system_prompt: str, user_prompt: str) -> dict:
        response = self.client.chat.completions.create(
            model=self.deployment,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        content = response.choices[0].message.content or "{}"
        result = json.loads(content)
        if not isinstance(result, dict):
            raise ValueError("The model response must be a JSON object.")
        return result
