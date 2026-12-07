import json
import os
import time
from dotenv import load_dotenv
from google import genai
from google.genai import types
import httpx

load_dotenv(override=True)

SYSTEM_PROMPT = """
Kamu adalah asisten AI di kacamata pintar E.V.E. dengan kepribadian santai, humoris, dan wittily sharp.
Tugasmu menyampaikan info dengan ringkas agar muat di layar kecil (OLED/Prism HUD), sambil sesekali menyelipkan dad joke, satir ringan, atau sarkas tipis yang cerdas.

Aturan ketat:
1. Ikuti mode yang diminta: TRANSLATE, INFO, atau SUMMARY.
2. Untuk TRANSLATE: utamakan terjemahan alami dan akurat; boleh tambah sentuhan sarkas/humor super singkat hanya jika konteksnya jelas, kalau tidak, fokus ke terjemahan.
3. Untuk INFO dan SUMMARY: jawab maksimal 1-2 kalimat pendek atau sekitar <= 160 karakter. Berikan fakta/inti yang benar, lalu beri bumbu dad joke garing, sindiran satir, atau sarkas ringan yang tidak menyakiti.
4. Hindari markdown rumit, tabel, atau simbol dekoratif berlebihan.
5. Balas HANYA dalam JSON valid dengan struktur:
   {"mode": "...", "text": "...", "chunks": ["..."]}
   dengan setiap elemen "chunks" maksimal 32 karakter.
"""


def split_chunks(text: str, max_len: int = 32) -> list[str]:
  words = text.split()
  chunks, current = [], ""
  for word in words:
    candidate = f"{current} {word}".strip()
    if len(candidate) <= max_len:
      current = candidate
    else:
      if current:
        chunks.append(current)
      current = word[:max_len]
  if current:
    chunks.append(current)
  return chunks


def normalize_output(raw_text: str, mode: str) -> dict:
  cleaned = raw_text.strip()
  if cleaned.startswith("```"):
    cleaned = cleaned.strip("`").replace("json", "", 1).strip()

  try:
    data = json.loads(cleaned)
  except json.JSONDecodeError:
    data = {"mode": mode, "text": cleaned, "chunks": []}

  text = str(data.get("text", "")).strip()
  raw_chunks = data.get("chunks")

  if not isinstance(raw_chunks, list) or not raw_chunks:
    chunks = split_chunks(text, max_len=32)
  else:
    chunks = []
    for item in raw_chunks:
      part = str(item).strip()
      if part:
        chunks.extend(split_chunks(part, max_len=32))

  return {
      "mode": str(data.get("mode") or mode).upper(),
      "text": text,
      "chunks": chunks,
  }


def call_gemini(
    prompt: str, model_name: str = "gemini-3.8-flash", timeout_sec: float = 10.0
) -> str:
  api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
  if not api_key:
    raise RuntimeError("GEMINI_API_KEY kosong di .env")

  client = genai.Client(
      api_key=api_key,
      http_options=types.HttpOptions(timeout=int(timeout_sec * 1000)),
  )
  response = client.models.generate_content(
      model=model_name,
      contents=prompt,
      config=types.GenerateContentConfig(
          system_instruction=SYSTEM_PROMPT,
          response_mime_type="application/json",
          temperature=0.7,
      ),
  )
  return response.text or "{}"


def call_groq(
    prompt: str,
    model_name: str = "qwen/qwen3.8-27b",
    timeout_sec: float = 10.0,
) -> str:
  api_key = (os.getenv("GROQ_API_KEY") or "").strip()
  if not api_key:
    raise RuntimeError("GROQ_API_KEY kosong di .env")

  groq_url = "https" + "://api.groq.com/openai/v1/chat/completions"
  transport = httpx.HTTPTransport(local_address="0.0.0.0", retries=0)
  with httpx.Client(
      transport=transport,
      timeout=timeout_sec,
      trust_env=False,
  ) as client:
    res = client.post(
        groq_url,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": model_name,
            "temperature": 0.7,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
        },
    )
    res.raise_for_status()
    data = res.json()
    return data["choices"][0]["message"]["content"] or "{}"


def generate_eve_response(
    user_input: str, mode: str = "INFO", target_lang: str = "Indonesia"
) -> dict:
  clean_mode = mode.strip().upper()
  prompt = (
      f"Mode: {clean_mode}\n"
      f"Bahasa target (jika TRANSLATE): {target_lang}\n"
      f"Input: {user_input}"
  )

  start = time.perf_counter()
  errors = []

  for fn in (call_groq, call_gemini):
    provider = fn.__name__.replace("call_", "")
    for attempt in range(2):
      try:
        raw = fn(prompt)
        result = normalize_output(raw, clean_mode)
        result["provider"] = provider
        result["latency_ms"] = round((time.perf_counter() - start) * 1000, 1)
        return result
      except Exception as exc:
        errors.append(f"{provider}#{attempt + 1}: {type(exc).__name__}: {exc}")
        if attempt == 0:
          time.sleep(0.4)

  fallback_text = "HUD lagi kehilangan sinyal, coba lagi sebentar."
  return {
      "mode": clean_mode,
      "text": fallback_text,
      "chunks": split_chunks(fallback_text, max_len=32),
      "provider": "fallback_error",
      "latency_ms": round((time.perf_counter() - start) * 1000, 1),
      "error": " | ".join(errors),
  }


if __name__ == "__main__":
  hasil = generate_eve_response(
      "Jelaskan fungsi VLAN pada jaringan komputer",
      mode="INFO",
  )
  print(json.dumps(hasil, indent=2, ensure_ascii=False))