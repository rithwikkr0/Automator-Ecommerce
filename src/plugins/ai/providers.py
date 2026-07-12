import json
import logging
import requests
from openai import OpenAI
from src.plugins.base import BaseAIModelProvider

logger = logging.getLogger("AmazonPinterestBot")

class GeminiProvider(BaseAIModelProvider):
    def generate_content(self, prompt: str, api_key: str, model_name: str, api_base: str = None) -> dict:
        if not api_key:
            raise ValueError("Gemini API key is required.")

        # Use the new google-genai SDK (replaces deprecated google-generativeai)
        try:
            from google import genai as new_genai
            from google.genai import types as genai_types

            client = new_genai.Client(api_key=api_key)
            # Fallback model chain — current supported models only
            models_to_try = [
                model_name,
                "gemini-2.5-flash",
                "gemini-2.0-flash",
                "gemini-1.5-flash",
            ]
            # Deduplicate while preserving order
            seen = set()
            models_to_try = [m for m in models_to_try if m and not (m in seen or seen.add(m))]

            response_text = ""
            last_err = None
            for m in models_to_try:
                try:
                    response = client.models.generate_content(
                        model=m,
                        contents=prompt,
                        config=genai_types.GenerateContentConfig(temperature=0.7)
                    )
                    response_text = response.text
                    if response_text:
                        logger.info(f"Gemini response received using model: {m}")
                        break
                except Exception as e:
                    last_err = e
                    logger.warning(f"Gemini model {m} failed: {e}. Trying next...")

            if not response_text:
                raise last_err or ValueError("All Gemini models failed.")

            return self._parse_json(response_text)

        except ImportError:
            # Fallback: use old SDK if new one not installed
            import google.generativeai as old_genai
            old_genai.configure(api_key=api_key)
            models_to_try = [model_name, "gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"]
            seen = set()
            models_to_try = [m for m in models_to_try if m and not (m in seen or seen.add(m))]
            response_text = ""
            last_err = None
            for m in models_to_try:
                try:
                    model_obj = old_genai.GenerativeModel(m)
                    response = model_obj.generate_content(prompt)
                    response_text = response.text
                    if response_text:
                        break
                except Exception as e:
                    last_err = e
                    logger.warning(f"Gemini (old SDK) model {m} failed: {e}")
            if not response_text:
                raise last_err or ValueError("All Gemini models failed (old SDK).")
            return self._parse_json(response_text)

    def _parse_json(self, text: str) -> dict:
        clean_text = text.strip()
        if clean_text.startswith("```json"):
            clean_text = clean_text[7:]
        if clean_text.endswith("```"):
            clean_text = clean_text[:-3]
        clean_text = clean_text.strip()
        try:
            return json.loads(clean_text)
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse Gemini JSON output: {e}. Raw response: {text}")
            raise e


class OpenAIProvider(BaseAIModelProvider):
    def generate_content(self, prompt: str, api_key: str, model_name: str, api_base: str = None) -> dict:
        if not api_key:
            raise ValueError("OpenAI API key is required.")
        
        base_url = api_base or "https://api.openai.com/v1"
        client = OpenAI(api_key=api_key, base_url=base_url)
        
        response = client.chat.completions.create(
            model=model_name,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7
        )
        response_text = response.choices[0].message.content
        return self._parse_json(response_text)

    def _parse_json(self, text: str) -> dict:
        clean_text = text.strip()
        if clean_text.startswith("```json"):
            clean_text = clean_text[7:]
        if clean_text.endswith("```"):
            clean_text = clean_text[:-3]
        clean_text = clean_text.strip()
        try:
            return json.loads(clean_text)
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse OpenAI JSON output: {e}. Raw response: {text}")
            raise e


class OllamaProvider(BaseAIModelProvider):
    def generate_content(self, prompt: str, api_key: str, model_name: str, api_base: str = None) -> dict:
        base_url = api_base or "http://localhost:11434"
        payload = {
            "model": model_name,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": 0.7
            }
        }
        res = requests.post(f"{base_url.rstrip('/')}/api/generate", json=payload, timeout=60)
        res.raise_for_status()
        response_text = res.json().get("response", "")
        return self._parse_json(response_text)

    def _parse_json(self, text: str) -> dict:
        clean_text = text.strip()
        if clean_text.startswith("```json"):
            clean_text = clean_text[7:]
        if clean_text.endswith("```"):
            clean_text = clean_text[:-3]
        clean_text = clean_text.strip()
        try:
            return json.loads(clean_text)
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse Ollama JSON output: {e}. Raw response: {text}")
            raise e
