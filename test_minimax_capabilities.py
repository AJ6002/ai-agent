import os
import sys
import time
import base64
import requests
import argparse
from typing import Optional, List, Dict, Any

def load_api_key() -> str:
    # 1. Try to read from environment variable
    api_key = os.environ.get("NVIDIA_API_KEY")
    if api_key:
        return api_key

    # 2. Try to read from .env file manually to avoid external dependency on python-dotenv
    if os.path.exists(".env"):
        try:
            with open(".env", "r") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("NVIDIA_API_KEY="):
                        return line.split("=", 1)[1].strip("'\" ")
        except Exception as e:
            print(f"[Warning] Failed to parse .env file: {e}")

    # 3. Fallback to hardcoded key from user prompt
    fallback_key = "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"
    print(f"[Info] Using fallback NVIDIA API Key.")
    return fallback_key

def call_nvidia_api(api_key: str, model: str, messages: List[Dict[str, Any]], stream: bool = False, max_tokens: int = 4096):
    invoke_url = "https://integrate.api.nvidia.com/v1/chat/completions"
    
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "text/event-stream" if stream else "application/json"
    }

    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": 1.00,
        "top_p": 0.95,
        "stream": stream,
    }

    print(f"\n--- Sending request to {model} (stream={stream}) ---")
    start_time = time.time()
    try:
        response = requests.post(invoke_url, headers=headers, json=payload, stream=stream)
        response.raise_for_status()
        
        if stream:
            print("Response stream:")
            first_chunk_received = False
            for line in response.iter_lines():
                if line:
                    if not first_chunk_received:
                        ttft = time.time() - start_time
                        print(f"\n[Time to first token (TTFT): {ttft:.3f} seconds]\n")
                        first_chunk_received = True
                    decoded = line.decode("utf-8")
                    if decoded.startswith("data: "):
                        data_content = decoded[6:]
                        if data_content.strip() == "[DONE]":
                            break
                        print(data_content)
                    else:
                        print(decoded)
            total_time = time.time() - start_time
            print(f"\n[Total streaming duration: {total_time:.3f} seconds]")
        else:
            res_json = response.json()
            total_time = time.time() - start_time
            print("Response JSON:")
            import json
            print(json.dumps(res_json, indent=2))
            
            # Print the actual text content for convenience
            if "choices" in res_json and len(res_json["choices"]) > 0:
                choice = res_json["choices"][0]
                if "message" in choice and "content" in choice["message"]:
                    print("\nGenerated Content:")
                    print(choice["message"]["content"])
            print(f"\n[Total request latency: {total_time:.3f} seconds]")
    except requests.exceptions.HTTPError as he:
        print(f"\n[Error] HTTP Error occurred: {he}")
        if response is not None:
            try:
                print(f"Details: {response.text}")
            except Exception:
                pass
    except Exception as e:
        print(f"\n[Error] Unexpected error: {e}")

def test_chat(api_key: str, model: str, prompt: str, stream: bool):
    messages = [{"role": "user", "content": prompt}]
    call_nvidia_api(api_key, model, messages, stream=stream)

def test_vision(api_key: str, model: str, prompt: str, image_path: str, stream: bool):
    if not os.path.exists(image_path):
        print(f"[Error] Image path not found: {image_path}")
        return

    print(f"Loading local image: {image_path}")
    try:
        # Determine image MIME type based on extension
        ext = os.path.splitext(image_path)[1].lower()
        mime_type = "image/png"
        if ext in [".jpg", ".jpeg"]:
            mime_type = "image/jpeg"
        elif ext == ".gif":
            mime_type = "image/gif"
        elif ext == ".webp":
            mime_type = "image/webp"

        with open(image_path, "rb") as image_file:
            encoded_string = base64.b64encode(image_file.read()).decode('utf-8')
        
        data_uri = f"data:{mime_type};base64,{encoded_string}"
        
        messages = [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": data_uri}}
            ]
        }]
        call_nvidia_api(api_key, model, messages, stream=stream)
    except Exception as e:
        print(f"[Error] Failed to process image: {e}")

def main():
    parser = argparse.ArgumentParser(description="Test NVIDIA MiniMax-M3 LLM capabilities.")
    parser.add_argument("--mode", choices=["chat", "vision", "all"], default="chat",
                        help="Testing mode: 'chat' or 'vision' or 'all'")
    parser.add_argument("--prompt", type=str, default="Explain the core difference between a compressor and a turbine in brief.",
                        help="Prompt to send to the LLM.")
    parser.add_argument("--image", type=str, default="playground_screenshot.png",
                        help="Path to an image file for vision testing.")
    parser.add_argument("--stream", action="store_true", help="Enable streaming response mode.")
    parser.add_argument("--model", type=str, default="minimaxai/minimax-m3", help="Model name.")
    
    args = parser.parse_args()
    
    api_key = load_api_key()
    if not api_key:
        print("[Error] NVIDIA API key not found.")
        sys.exit(1)
        
    if args.mode in ["chat", "all"]:
        print("\n=== RUNNING CHAT TEST ===")
        test_chat(api_key, args.model, args.prompt, args.stream)
        
    if args.mode in ["vision", "all"]:
        print("\n=== RUNNING VISION TEST ===")
        vision_prompt = args.prompt if args.prompt != "Explain the core difference between a compressor and a turbine in brief." else "Describe what you see in this screenshot."
        test_vision(api_key, args.model, vision_prompt, args.image, args.stream)

if __name__ == "__main__":
    main()
