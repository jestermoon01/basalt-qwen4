import json
import sys
import time
import urllib.request

API = "http://127.0.0.1:8080"
para = ("The Basalt engine streams mixture-of-experts weights from system RAM into the GPU cache. "
        "Each decode window routes eight experts per layer, and the expert cache keeps the hottest "
        "ones resident in VRAM. ")
secret = "The secret code is BANANA-5070.\n"
target_tokens = int(sys.argv[1]) if len(sys.argv) > 1 else 224000
need = int(target_tokens * 5.05)  # chars per token measured on the first run

text = ""
while len(text) < need * 0.9:
    text += para
text += "\n" + secret + "\n"
while len(text) < need:
    text += para
prompt = text + "\n\nQuestion: What is the secret code mentioned in the document above? Answer with the code only."

body = json.dumps({"model": "ThinkingCap-Qwen4-35B-A3B-Heretic",
                   "messages": [{"role": "user", "content": prompt}],
                   "max_tokens": 32, "temperature": 0}).encode()
req = urllib.request.Request(API + "/v1/chat/completions", data=body,
                             headers={"Content-Type": "application/json"})
t0 = time.time()
r = json.load(urllib.request.urlopen(req, timeout=900))
dt = time.time() - t0
u = r.get("usage", {})
print("prompt_tokens:", u.get("prompt_tokens"), " completion_tokens:", u.get("completion_tokens"))
print("wall_s:", round(dt, 1))
print("reply:", r["choices"][0]["message"]["content"][:200])
tm = r.get("timings") or {}
print("timings:", json.dumps(tm)[:400])
pt, ct = u.get("prompt_tokens", 0), u.get("completion_tokens", 0)
if tm.get("prompt_ms"):
    print("prefill tok/s:", round(pt / (tm["prompt_ms"] / 1000)))
if tm.get("decode_ms"):
    print("decode tok/s:", round(ct / (tm["decode_ms"] / 1000), 1))
