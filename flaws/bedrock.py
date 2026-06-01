import os
import json
import base64
import boto3
from dotenv import load_dotenv

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"))

TEXT_MODEL    = os.getenv("TEXT_MODEL")
VISION_MODEL  = os.getenv("VISION_MODEL")
CODING_MODEL  = os.getenv("CODING_MODEL")
VOICE_MODEL   = os.getenv("VOICE_MODEL", "amazon.nova-sonic-v1:0")
REGION        = os.getenv("BEDROCK_REGION")
BEARER_TOKEN  = os.getenv("AWS_BEARER_TOKEN_BEDROCK")

def _client():
    return boto3.client(
        "bedrock-runtime",
        region_name=REGION,
        aws_access_key_id="bearer",
        aws_secret_access_key=BEARER_TOKEN,
    )

def _invoke(model_id: str, messages: list, max_tokens: int = 8192, temperature: float = 0.7) -> str:
    client = _client()
    body = {"messages": messages, "max_tokens": max_tokens, "temperature": temperature}
    resp = client.invoke_model(
        modelId=model_id,
        body=json.dumps(body),
        contentType="application/json",
        accept="application/json",
    )
    result = json.loads(resp["body"].read())
    if "choices" in result:
        return result["choices"][0]["message"]["content"]
    if "content" in result:
        return result["content"][0]["text"]
    return str(result)

def _strip_reasoning(raw: str) -> str:
    if "</reasoning>" in raw:
        raw = raw[raw.index("</reasoning>") + len("</reasoning>"):].strip()
    return raw

def invoke_text(prompt: str, max_tokens: int = 8192) -> str:
    raw = _invoke(TEXT_MODEL, [{"role": "user", "content": prompt}], max_tokens)
    return _strip_reasoning(raw)

def invoke_coding(prompt: str, max_tokens: int = 12000) -> str:
    for attempt in range(2):
        try:
            raw = _invoke(CODING_MODEL, [{"role": "user", "content": prompt}], max_tokens, temperature=0.3)
            return _strip_reasoning(raw)
        except Exception as e:
            if attempt == 0 and "timeout" in str(e).lower():
                print("   ⚠️  Coding model timeout, retrying...")
                continue
            raise
    raise RuntimeError("Coding model failed after retries")

def invoke_vision(prompt: str, image_path: str) -> str:
    with open(image_path, "rb") as f:
        img_b64 = base64.b64encode(f.read()).decode()
    ext = os.path.splitext(image_path)[-1].lstrip(".").lower()
    media_type = "image/jpeg" if ext in ("jpg", "jpeg") else f"image/{ext}"
    messages = [{
        "role": "user",
        "content": [
            {"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{img_b64}"}},
            {"type": "text", "text": prompt},
        ],
    }]
    raw = _invoke(VISION_MODEL, messages, max_tokens=4096)
    return _strip_reasoning(raw)

def invoke_voice(text: str, output_path: str) -> str:
    """Generate voiceover using Amazon Nova Sonic (streaming TTS)."""
    import struct, wave
    client = _client()
    try:
        resp = client.invoke_model(
            modelId=VOICE_MODEL,
            body=json.dumps({
                "text": text,
                "voiceId": "matthew",
                "outputFormat": "pcm",
                "sampleRate": "24000",
            }),
            contentType="application/json",
            accept="audio/pcm",
        )
        pcm_data = resp["body"].read()
        # Convert PCM to WAV
        wav_path = output_path.replace(".mp3", ".wav")
        with wave.open(wav_path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(24000)
            wf.writeframes(pcm_data)
        return wav_path
    except Exception as e:
        print(f"   ⚠️  Voice model unavailable ({e}), skipping voiceover")
        return None
