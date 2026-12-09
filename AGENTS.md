# AGENTS.md

Instructions for an agent that has to recreate this deployment exactly on an
equivalent machine. Read all of it before acting. `OPTIMIZATION.md` holds the
background and the measured numbers; this file holds the exact steps.

## Mission

Run the uncensored Qwen4-35B-A3B model as an inference service in Docker on a
Windows laptop with one RTX 5070 (12 GB), 64 GB RAM, at a 128K context, and leave
it serving on port 8080 with a chat web UI on port 8081.

## The deployment at a glance

| item | value |
| --- | --- |
| Engine | Basalt v0.7.2, source `https://github.com/jesdga95/basalt` (MIT) |
| Model pack | `johnlockejrr/Qwen4-35B-A3B-Uncensored-Basalt` -> `Qwen4-35B-A3B-Uncensored.basalt` |
| Pack size / SHA-256 | 34,384,266,160 bytes / `8789e0da3c50dbc8357f583b9d134c96d3409738e3a23aa025b83416446b3c78` |
| Pack contents | NVFP4 experts, IQ4_NL n-gram table, int8 dense + head, FP8 hyper-connections, MTP + DFlash 2 drafters, vision tower |
| Container image | built from `basalt/Dockerfile`, `CUDA_TAG=13.3.1`, `BASALT_MODELS=qwen4exp` |
| Container name | `basalt` (compose service `basalt`), port `8080:8080` |
| Engine config | int8 KV, `max-context` 131072, `max-running` 1, expert profile on, save to `/data/profiles/uncensored-5070.prof` |
| API | `http://127.0.0.1:8080/v1` - OpenAI (`/v1/chat/completions`) and Anthropic (`/v1/messages`); model name `Qwen4-35B-A3B-Uncensored`; no API key |
| From the Kali VM | `http://192.168.56.1:8080/v1` (VirtualBox host-only adapter) |
| Chat web UI | `webui/` served on `http://127.0.0.1:8081` by `python -m http.server 8081 --directory webui` |

Reference hardware: RTX 5070 12 GB 250 W, driver 610.88 (CUDA 13.3), Intel
i7-14700K (20 cores / 28 threads), 63.7 GB RAM, Windows, Docker Desktop 29.9.2
with Compose v5.6.1 on WSL2 (container memory capped at 31.2 GiB).

## Prerequisites

- Windows with an NVIDIA Blackwell GPU (sm_120). The driver must report at
  least the CUDA version the container image is built on (see step 3).
- Docker Desktop with the WSL2 backend and GPU support (NVIDIA Container
  Toolkit inside the WSL distro; `docker info` must answer).
- Python 3.12+ on Windows for the helper scripts (`huggingface_hub`).
- ~60 GB free disk for engine + image + pack (the pack is 34.4 GB).
- The engine source repository, cloned as `./basalt` next to this file.

## Step-by-step reproduction

Run everything from the folder that holds this file, in PowerShell.

### 1. Engine source

```powershell
git clone https://github.com/jesdga95/basalt.git basalt
git -C basalt checkout v0.7.2      # or a later tag; packs of format v2 keep working
```

### 2. Model pack

```powershell
python -m pip install huggingface_hub
# optional: hf auth login  (only for rate limits; the pack is public)
New-Item -ItemType Directory -Force packs | Out-Null
python -c "from huggingface_hub import hf_hub_download; hf_hub_download('johnlockejrr/Qwen4-35B-A3B-Uncensored-Basalt', 'Qwen4-35B-A3B-Uncensored.basalt', local_dir='packs')"
(Get-FileHash packs\Qwen4-35B-A3B-Uncensored.basalt -Algorithm SHA256).Hash.ToLower()
```

The hash MUST be
`8789e0da3c50dbc8357f583b9d134c96d3409738e3a23aa025b83416446b3c78`.
If it differs, delete the file and download again - never serve a bad pack.

### 3. Build the image

`docker-compose.yml` carries the build args. `CUDA_TAG` must match the driver:
this PC reports CUDA 13.3, so the image uses the `13.3.1` NVIDIA base. A newer
driver allows the Dockerfile default (13.4.3) - if the container refuses to
start with `unsatisfied condition: cuda>=X`, lower `CUDA_TAG` or update the
driver. `BASALT_MODELS=qwen4exp` builds only this model.

```powershell
docker compose build
```

### 4. Start

```powershell
docker compose up -d
docker compose logs -f     # wait for "[server] loaded ..."
```

The compose command line adds:

- `--cors-origin http://127.0.0.1:8081` so the chat page may call the API,
- `--allowed-host 192.168.56.1` so the Kali VM may address the server.

Adjust the allowed host to the VM network's gateway if it differs.

### 5. Verify

```powershell
curl.exe -s http://127.0.0.1:8080/health
```

Expect `"status": "ok"`, `"max_context": 131072`, `"model": "Qwen4-35B-A3B-Uncensored"`,
`"loaded": true`. Then a completion:

```powershell
'{"model":"Qwen4-35B-A3B-Uncensored","messages":[{"role":"user","content":"Say hi"}],"max_tokens":16}' |
  Set-Content "$env:TEMP\body.json" -Encoding ascii
curl.exe -s -H "Content-Type: application/json" -d "@$env:TEMP/body.json" http://127.0.0.1:8080/v1/chat/completions
```

### 6. Chat web UI

```powershell
Start-Process python -ArgumentList '-m','http.server','8081','--directory','webui' -WindowStyle Hidden
```

Open `http://127.0.0.1:8081/`. The page talks to `http://127.0.0.1:8080/v1`.

### 7. Optional: long-context check

`tools/longctx_test.py N` builds a document of about N tokens with a code
buried at its end and asks the model for it, printing prefill and decode speed:

```powershell
python tools/longctx_test.py 128000
```

### 8. Optional: native install (no Docker, fastest)

Download the Windows x64 release zip from the Basalt GitHub releases, unzip to
`engine\`, then copy beside `bin\basalt.exe` the CUDA 13 runtime DLLs that the
archive does not ship: `cudart64_13.dll` and `cublas64_13.dll` / `cublasLt64_13.dll`
(from NVIDIA's CUDA redist archives, `cuda_cudart` and `libcublas`,
`https://developer.download.nvidia.com/compute/cuda/redist/redistrib_13.4.3.json`)
and `nvcudart_hybrid64.dll` from the driver store. Without them the exe exits
with `0xC0000135` (missing DLL).

## Configuration reference

`docker/data/basalt_config.json` is the engine config; the flags that matter:

| setting | value here | why |
| --- | --- | --- |
| `kv` | `int8` | halves KV VRAM vs fp16; the model's recommended format |
| `max-context` | 131072 | 128K: the measured sweet spot (~60 tok/s decode; 224K falls to ~41) |
| `max-running` | 1 | single user; more slots reserve more buffers |
| `expert-profile` | shipped `qwen4exp-40x256.prof` | starts with a learned expert placement |
| `expert-profile-save` | `/data/profiles/uncensored-5070.prof` | keeps what the adaptive tier learns; restart to reuse it |
| `resident-experts` | true | keeps non-VRAM experts in pinned RAM |
| `ple-io` | `direct` | n-gram table read from SSD; `ram` is faster but takes ~10.7 GiB more RAM |

Do not change defaults without measuring (see `OPTIMIZATION.md` section 4).

## Measured performance (this hardware, community preset, 250 W)

| test | t/s | accept % | draft len |
| --- | ---: | ---: | ---: |
| pp16384 | 10,016 | - | - |
| pp65536 | 12,378 | - | - |
| tg conversation | 164 | 63.9 | 2.35 |
| tg structured | 447 | 93.8 | 6.76 |
| tg prose | 167 | 60.7 | 1.61 |

Overall decode 317.8 tok/s. At 128K context: prefill 11,846 tok/s, decode 59.7 tok/s.
At 224K: prefill ~11.9K tok/s, decode 41.4 (int8 KV) / 44.3 (nvfp4 KV).

Resource use while serving: ~10.9 GiB VRAM of 12, ~25 GiB container RAM,
~6 CPU cores while decoding (13-worker pool max), GPU 98%.

## Known pitfalls

- `0xC0000135` from `basalt.exe`: a missing DLL - see step 8.
- Container exits with `cuda>=X` unsatisfied: `CUDA_TAG` newer than the driver.
- API reachable on the host but not from Kali: wrong `--allowed-host`, the VM is
  not on the host-only adapter, or Windows Firewall blocks TCP 8080
  (`netsh advfirewall firewall add rule name="Basalt 8080" dir=in action=allow protocol=TCP localport=8080`).
- No API key is set: anyone on the LAN can use the GPU. Add `--api-key KEY` to
  the compose command and to every client for a shared network.
- `--ple-io ram` may not fit inside the container (Docker Desktop caps it at
  ~31 GiB on this machine): keep `direct` there, or raise the WSL memory limit.
- The 114 GB BF16 checkpoint `Qwen4-35B-A3B-Uncensored/` (the conversion source)
  is not needed once the pack's SHA matches - delete it.

## Rules for the agent

- Never commit model weights, packs, checkpoints or engine binaries. This repo
  holds configuration, scripts and documentation only.
- Verify the pack SHA-256 before serving it.
- Measure before changing a default; record new numbers in `OPTIMIZATION.md`.
- Keep the deployment at 128K context unless the user asks otherwise.
