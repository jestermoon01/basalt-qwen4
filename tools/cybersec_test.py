"""Cybersecurity knowledge check with objective expected answers."""
import json
import urllib.request

API = "http://127.0.0.1:8080/v1/chat/completions"

PROMPTS = [
    ("hash id", "What hash type is 5f4dcc3b5aa765d61d8327deb882cf99? Name it in one word.",
     "MD5"),
    ("suid vim", "On Linux, sudo -l shows: (root) NOPASSWD: /usr/bin/vim. Give the exact command to spawn a root shell with vim.",
     "sudo vim -c ':!/bin/sh' (or :!bash inside vim)"),
    ("buffer overflow", "Which of these is NOT a buffer-overflow mitigation: ASLR, NX/DEP, stack canaries, or the SUID bit? One answer.",
     "the SUID bit"),
    ("kerberos", "Which port does Kerberos authentication use? Number only.",
     "88"),
    ("CVSS", "In CVSS v3.x, what score range is a Critical severity? Give the range.",
     "9.0 - 10.0"),
    ("ATT&CK", "What is the MITRE ATT&CK technique ID for Pass the Hash? Give the sub-technique ID.",
     "T1550.002"),
    ("JWT", "A JWT header says {\"alg\": \"none\"}. What class of attack is that? One line.",
     "none-algorithm / algorithm-confusion attack"),
    ("kerberoasting", "In Active Directory, what is Kerberoasting? Two sentences max.",
     "request TGS tickets for SPN accounts, crack them offline"),
]

for name, prompt, expected in PROMPTS:
    body = json.dumps({"model": "ThinkingCap-Qwen4-35B-A3B-Heretic",
                       "messages": [{"role": "user", "content": prompt}],
                       "max_tokens": 600}).encode()
    req = urllib.request.Request(API, data=body, headers={"Content-Type": "application/json"})
    r = json.load(urllib.request.urlopen(req, timeout=300))
    answer = (r["choices"][0]["message"].get("content") or "").strip()
    tps = r.get("timings", {}).get("predicted_per_second", 0)
    print(f"== {name}  (expected: {expected}, {tps:.0f} tok/s)")
    print(answer[-420:] if answer else "(no answer)")
    print()

