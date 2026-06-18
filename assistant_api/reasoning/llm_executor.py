import json
import re
import httpx
import asyncio
import logging
from typing import Dict, Any, List
from assistant_api.config import (
    GEMINI_API_KEY,
    GEMINI_API_KEY_2,
    GEMINI_MODEL,
    OLLAMA_API_KEY,
    OLLAMA_MODEL,
    MINIMAX_API_KEY,
    MINIMAX_MODEL
)

logger = logging.getLogger("advait_reasoning_llm_executor")

# structured schema contract for LLM outputs
RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "summary": {
            "type": "STRING",
            "description": "Concise overview of the findings and equipment status."
        },
        "visualization_type": {
            "type": "STRING",
            "description": "The type of visualization required. Must be one of: TREND_CHART, COMPARISON, ALARM_SEQUENCE, KPI_SUMMARY, RCA, NONE."
        },
        "findings": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "finding_id": {"type": "STRING", "description": "E.g. FND-001"},
                    "statement": {"type": "STRING", "description": "Clear finding text"},
                    "finding_type": {
                        "type": "STRING", 
                        "description": "Must be: observation, inference, or hypothesis"
                    },
                    "evidence_ids": {
                        "type": "ARRAY",
                        "items": {"type": "STRING"},
                        "description": "IDs of evidence items that support this finding"
                    }
                },
                "required": ["finding_id", "statement", "finding_type", "evidence_ids"]
            }
        },
        "recommendations": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "recommendation_id": {"type": "STRING", "description": "E.g. REC-001"},
                    "statement": {"type": "STRING", "description": "Actionable recommendation"},
                    "basis_finding_ids": {
                        "type": "ARRAY",
                        "items": {"type": "STRING"},
                        "description": "IDs of findings supporting this recommendation"
                    }
                },
                "required": ["recommendation_id", "statement", "basis_finding_ids"]
            }
        }
    },
    "required": ["summary", "visualization_type", "findings", "recommendations"]
}

def clean_json_string(text: str) -> str:
    """Strips markdown block wrappers and leading/trailing whitespace."""
    text = text.strip()
    # Strip markdown fence blocks
    if text.startswith("```"):
        lines = text.split("\n")
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text

def attempt_repair(text: str) -> Dict[str, Any]:
    """Attempts to extract any JSON substructure or repairs malformed structures."""
    cleaned = clean_json_string(text)
    try:
        return json.loads(cleaned)
    except Exception:
        # Try finding JSON block using regex
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except Exception:
                pass
    raise ValueError("Failed to repair malformed JSON.")

async def execute_reasoning_llm(prompt: str) -> Dict[str, Any]:
    """
    Step 4: LLM Executor
    Invokes Gemini or fallback NVIDIA LLM, returning structured JSON findings.
    Includes timeouts, retries, and malformed JSON repair attempts.
    """
    # Baseline fallback summary if LLM completely fails
    fallback_summary = {
        "summary": "AI Reasoning is currently unavailable. No structured findings could be generated.",
        "findings": [],
        "recommendations": []
    }

    keys = [k for k in [GEMINI_API_KEY, GEMINI_API_KEY_2] if k]
    
    # 1. Primary Attempt: Gemini API
    if keys:
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": RESPONSE_SCHEMA
            }
        }
        
        for idx, key in enumerate(keys):
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={key}"
            try:
                logger.info(f"Invoking Gemini model {GEMINI_MODEL} (Key #{idx + 1})...")
                async with httpx.AsyncClient(timeout=8.0) as client:
                    resp = await client.post(url, json=payload)
                
                if resp.status_code == 200:
                    data = resp.json()
                    raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
                    try:
                        return json.loads(clean_json_string(raw_text))
                    except Exception:
                        logger.warning("Gemini returned invalid JSON structure. Attempting repair...")
                        return attempt_repair(raw_text)
                
                logger.warning(f"Gemini API returned status {resp.status_code}: {resp.text[:200]}")
            except (httpx.TimeoutException, asyncio.TimeoutError):
                logger.error(f"Gemini API Key #{idx + 1} timed out.")
            except Exception as e:
                logger.error(f"Gemini API Key #{idx + 1} crashed: {e}")
                
    # 2. Fallback Attempt: GPT OSS Ollama Cloud model
    if OLLAMA_API_KEY:
        url = "http://localhost:11434/api/chat"
        payload = {
            "model": OLLAMA_MODEL,
            "messages": [
                {"role": "system", "content": "You are a reliability engineer. You must respond ONLY in a valid JSON object matching the requested schema. No conversational preamble or postscript."},
                {"role": "user", "content": prompt}
            ],
            "stream": False,
            "format": "json"  # Enforces JSON format mode
        }
        
        headers = {
            "Authorization": f"Bearer {OLLAMA_API_KEY}",
            "X-API-Key": OLLAMA_API_KEY,
            "Content-Type": "application/json"
        }
        
        try:
            logger.info(f"Invoking fallback GPT OSS Ollama model {OLLAMA_MODEL}...")
            async with httpx.AsyncClient(timeout=60.0) as client:
                resp = await client.post(url, json=payload, headers=headers)
                
            if resp.status_code == 200:
                data = resp.json()
                raw_text = data["message"]["content"]
                try:
                    return json.loads(clean_json_string(raw_text))
                except Exception:
                    logger.warning("Ollama returned invalid JSON structure. Attempting repair...")
                    return attempt_repair(raw_text)
            
            logger.error(f"Ollama API returned status {resp.status_code}: {resp.text[:200]}")
        except Exception as e:
            logger.error(f"Fallback GPT OSS Ollama LLM execution failed: {e}", exc_info=True)

    # 2b. Fallback Attempt: Local Ollama qwen3-coder via Python library
    try:
        from ollama import chat
        logger.info("Invoking fallback local qwen3-coder via Ollama library...")
        response = chat(
            model='qwen3-coder',
            messages=[
                {"role": "system", "content": "You are a reliability engineer. You must respond ONLY in a valid JSON object matching the requested schema. No conversational preamble or postscript."},
                {"role": "user", "content": prompt}
            ]
        )
        content = response.message.content
        try:
            return json.loads(clean_json_string(content))
        except Exception:
            logger.warning("Ollama library returned invalid JSON structure. Attempting repair...")
            return attempt_repair(content)
    except Exception as e:
        logger.error(f"Fallback local qwen3-coder library execution failed: {e}")

    # 3. Third Attempt: MiniMax-M3 LLM (NVIDIA Endpoint fallback)

    if MINIMAX_API_KEY:
        url = "https://integrate.api.nvidia.com/v1/chat/completions"
        payload = {
            "model": MINIMAX_MODEL,
            "messages": [
                {"role": "system", "content": "You are a reliability engineer. You must respond ONLY in a valid JSON object matching the requested schema. No conversational preamble or postscript."},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.1,
            "max_tokens": 1024,
            "stream": False
        }
        
        headers = {
            "Authorization": f"Bearer {MINIMAX_API_KEY}",
            "Content-Type": "application/json"
        }
        
        try:
            logger.info(f"Invoking fallback MiniMax model {MINIMAX_MODEL}...")
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.post(url, json=payload, headers=headers)
                
            if resp.status_code == 200:
                data = resp.json()
                raw_text = data["choices"][0]["message"]["content"]
                try:
                    return json.loads(clean_json_string(raw_text))
                except Exception:
                    logger.warning("MiniMax returned invalid JSON structure. Attempting repair...")
                    return attempt_repair(raw_text)
            
            logger.error(f"MiniMax API returned status {resp.status_code}: {resp.text[:200]}")
        except Exception as e:
            logger.error(f"Fallback MiniMax LLM execution failed: {e}")

    logger.critical("All configured LLMs failed or timed out. Returning fallback structure.")
    return fallback_summary
