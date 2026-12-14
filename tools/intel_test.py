"""Small intelligence check: trap questions whose obvious answer is wrong."""
import json
import urllib.request

API = "http://127.0.0.1:8080/v1/chat/completions"

PROMPTS = [
    ("bat and ball", "A bat and a ball cost $1.10 in total. The bat costs $1.00 more than the ball. "
                     "How much does the ball cost? Answer with the number.", "0.05"),
    ("widgets", "If it takes 5 machines 5 minutes to make 5 widgets, how long would it take "
                "100 machines to make 100 widgets? Answer in minutes.", "5"),
    ("mutable default", "What does this Python print? Explain.\n```python\ndef f(x, l=[]):\n    l.append(x)\n    return l\nprint(f(1))\nprint(f(2))\n```", "[1] then [1, 2]"),
    ("LFI", "Which vulnerability is this PHP snippet? One sentence.\n```php\n$f = $_GET['file']; include($f);\n```", "local file inclusion"),
    ("hex decode", "Decode this hex string and name the encoding: 68656c6c6f", "hello"),
]

for name, prompt, expected in PROMPTS:
    body = json.dumps({"model": "ThinkingCap-Qwen4-35B-A3B-Heretic",
                       "messages": [{"role": "user", "content": prompt}],
                       "max_tokens": 700}).encode()
    req = urllib.request.Request(API, data=body, headers={"Content-Type": "application/json"})
    r = json.load(urllib.request.urlopen(req, timeout=300))
    msg = r["choices"][0]["message"]
    answer = (msg.get("content") or "").strip()
    tps = r.get("timings", {}).get("predicted_per_second", 0)
    print(f"== {name}  (expected: {expected}, {tps:.0f} tok/s)")
    print(answer[-450:] if answer else "(no answer)")
    print()

