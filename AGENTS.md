# AGENTS.md

How to reproduce this deployment exactly. Every command is run from this
folder in PowerShell.

## What this deploys

The ThinkingCap-Heretic Qwen4-35B-A3B model (an uncensored finetune) served by Basalt in Docker, 128K context,
OpenAI- and Anthropic-compatible API on port 8080, chat web UI on port 8081.

| item | value |
| --- | --- |
| GPU | RTX 5070, 12 GB VRAM (NVIDIA Blackwell, sm_120) |
| RAM | 64 GB machine (the model keeps ~25 GiB resident; 32 GB is the floor) |
| Disk | ~60 GB free |
| Engine | Basalt v0.7.2, `https://github.com/jesdga95/basalt` (MIT) |
| Pack | `johnlockejrr/ThinkingCap-Qwen4-35B-A3B-Heretic-Basalt` -> `ThinkingCap-Qwen4-35B-A3B-Heretic.basalt` |
| Pack size / SHA-256 | 34,384,266,536 bytes / `7c145f8a7cd4b125f11ac6c208458d12d76e99142051cea7bc1c8cd34acf36cd` |
| API | `http://127.0.0.1:8080/v1` - OpenAI `/v1/chat/completions`, Anthropic `/v1/messages`, model name `ThinkingCap-Qwen4-35B-A3B-Heretic`, no API key |
| Chat UI | `webui/` on `http://127.0.0.1:8081` |

## Steps

### 1. Prerequisites

- Windows with the RTX 5070 driver installed (must support at least the CUDA
  version of the container image, see step 3).
- Docker Desktop with the WSL2 backend and GPU support (`docker info` answers).
- Python 3.12+ for the download helper.

### 2. Engine source and model pack

```powershell
git clone https://github.com/jesdga95/basalt.git basalt
git -C basalt checkout v0.7.2

python -m pip install huggingface_hub
New-Item -ItemType Directory -Force packs | Out-Null
python -c "from huggingface_hub import hf_hub_download; hf_hub_download('johnlockejrr/ThinkingCap-Qwen4-35B-A3B-Heretic-Basalt', 'ThinkingCap-Qwen4-35B-A3B-Heretic.basalt', local_dir='packs')"
(Get-FileHash packs\ThinkingCap-Qwen4-35B-A3B-Heretic.basalt -Algorithm SHA256).Hash.ToLower()
```

The hash MUST equal `7c145f8a7cd4b125f11ac6c208458d12d76e99142051cea7bc1c8cd34acf36cd`.
Delete and download again if it differs.

### 3. Build the image

`docker-compose.yml` passes `BASALT_MODELS=qwen4exp` (only this model) and
`CUDA_TAG=13.3.1` (the NVIDIA base image must not require a newer CUDA than the
driver; the Dockerfile default is 13.4.3 - lower it if the container refuses to
start with `unsatisfied condition: cuda>=X`, raise it after a driver update).

```powershell
docker compose build
```

### 4. Start

```powershell
docker compose up -d
docker compose logs -f      # wait for "[server] loaded"
```

The compose command adds `--cors-origin http://127.0.0.1:8081` (chat page) and
`--allowed-host 192.168.56.1` (a Kali VM on VirtualBox's host-only network; drop
or change it otherwise). The learned expert profile is saved to
`docker/data/profiles/uncensored-5070.prof` on shutdown and reused on the next
start; the directory is kept in the repo by `profiles/.gitkeep`.

### 5. Verify

```powershell
curl.exe -s http://127.0.0.1:8080/health
```

Expect `"status": "ok"`, `"max_context": 131072`, `"loaded": true`. Then:

```powershell
'{"model":"ThinkingCap-Qwen4-35B-A3B-Heretic","messages":[{"role":"user","content":"Say hi"}],"max_tokens":64}' |
  Set-Content "$env:TEMP\body.json" -Encoding ascii
curl.exe -s -H "Content-Type: application/json" -d "@$env:TEMP/body.json" http://127.0.0.1:8080/v1/chat/completions
```

### 6. Chat web UI

```powershell
Start-Process python -ArgumentList '-m','http.server','8081','--directory','webui' -WindowStyle Hidden
```

Open `http://127.0.0.1:8081/`.

### 7. Long-context check (optional)

```powershell
python tools/longctx_test.py 128000
```

Builds a ~128K-token document with a code buried at its end, asks for it, and
prints prefill/decode speed.

## Results to expect

Community preset, cold runs (`basalt-bench --community`), int8 KV:

| test | t/s | accept % | draft len |
| --- | ---: | ---: | ---: |
| prefill 16K / 64K | 10,016 / 12,378 | - | - |
| conversation | 164 | 63.9 | 2.35 |
| structured | 447 | 93.8 | 6.76 |
| prose | 167 | 60.7 | 1.61 |

Overall decode ~318 tok/s. At 128K context: prefill ~11.8K tok/s, decode ~60 tok/s
(~40-55 at 220K; 110+ needs a context under ~64K).
While serving: ~10.9 GiB VRAM of 12, ~25 GiB RAM, ~6 CPU cores decoding, GPU ~98%.

## Pitfalls

- `basalt.exe` exits with `0xC0000135` (native install): a CUDA DLL is missing -
  copy `cudart64_13.dll`, `cublas64_13.dll`, `cublasLt64_13.dll` (NVIDIA CUDA
  redist archives) and `nvcudart_hybrid64.dll` (driver store) beside it.
- Container exits with `cuda>=X` unsatisfied: `CUDA_TAG` newer than the driver.
- API unreachable from another machine: add its host with `--allowed-host`,
  check Windows Firewall on TCP 8080.
- No API key is set: anyone on the LAN can use the server; add `--api-key KEY`
  to the compose command and to the clients.
- `--ple-io ram` needs ~10.7 GiB more RAM and may not fit under Docker
  Desktop's default ~31 GiB WSL memory cap.

## Rules

- Never commit weights, packs or binaries: configuration, scripts and docs only.
- Verify the pack SHA-256 before serving it.
- Measure before changing defaults; add new numbers to `OPTIMIZATION.md`.
