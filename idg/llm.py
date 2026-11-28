"""Optional LLM access. Nothing here is called unless IDG_LLM_BASE_URL is set.

Point it at any OpenAI-compatible /chat/completions endpoint (Ollama, llama.cpp server, vLLM, or a hosted API
you choose to pay for yourself). Default configuration: no LLM, deterministic offline agents (CI runs free).
"""
import json, os, urllib.request


def enabled():
    return bool(os.environ.get("IDG_LLM_BASE_URL"))


def chat(system, user, max_tokens=700, temperature=0.0):
    base = os.environ["IDG_LLM_BASE_URL"].rstrip("/")
    body = {"model": os.environ.get("IDG_LLM_MODEL", "local"), "temperature": temperature, "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    req = urllib.request.Request(base + "/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer " + os.environ.get("IDG_LLM_API_KEY", "none")})
    with urllib.request.urlopen(req, timeout=int(os.environ.get("IDG_LLM_TIMEOUT", "300"))) as r:
        return json.loads(r.read())["choices"][0]["message"]["content"]
