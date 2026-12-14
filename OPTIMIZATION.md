# Running Qwen4-35B-A3B fast on this machine (target: 80+ tok/s)

This documents the optimization work for this PC: the hardware reading, what can
run here, the knobs that matter, and the recommended configuration.

## 1. This machine

| Part | Value | Why it matters |
| --- | --- | --- |
| GPU | NVIDIA RTX 5070, Blackwell (sm_120), **12 GB VRAM**, 250 W | KV cache, expert cache and graphs all compete for 12 GB |
| RAM | 64 GB | the model keeps ~25 GiB resident (expert tier + buffers); 32 GB is the floor, `--ple-io ram` adds ~10.7 GiB |
| OS | Windows (x64) | supported platform |
| Disk | 840 GB free on C: | enough for the 114 GB checkpoint and its converted pack |

The RTX 5070's GDDR7 bandwidth is ~672 GB/s. Dual-channel DDR5 is roughly 90-100 GB/s,
so every expert that must be read from RAM is ~7x cheaper to serve from VRAM. The
whole game on 12 GB VRAM is: **keep the hot experts in VRAM, make the rest cheap,
and draft more than one token per window.**

## 2. Reference numbers on the same GPU

From the repo's community runs (`docs/community/runs/qwen4-35b-a3b`, RTX 5070 12 GB,
64 GB RAM, NVFP4 pack, `--kv int8`, `--max-context 66661`, DFlash 2 drafting):

| Test | tok/s |
| --- | ---: |
| Decode, overall | ~352-355 |
| Conversation | ~191-195 |
| Prose | ~184 |
| Structured output | ~490-501 |

Draft acceptance was ~62% (conversation), ~94% (structure), ~59% (prose). So **80 tok/s
is comfortably inside what this GPU does with the right settings** - even prose runs
at ~184.

## 3. The model

The uncensored model is `OpenUncensored/Qwen4-35B-A3B-Uncensored` (BF16
checkpoint, 33 safetensors shards, ~114 GB), an abliterated edit of
Qwen/Qwen4-35B-A3B. Basalt reads `.basalt` packs, not safetensors.

A conversion from the checkpoint was started, then stopped: complete ready-made
`.basalt` packs of the same checkpoint already exist on Hugging Face, which
saves hours. The one downloaded here is
`johnlockejrr/Qwen4-35B-A3B-Uncensored-Basalt` (34.4 GB, SHA-256
`8789e0da3c50dbc8357f583b9d134c96d3409738e3a23aa025b83416446b3c78`):
NVFP4 experts, IQ4_NL n-gram table, int8 dense projections and head, FP8
hyper-connections, the MTP drafter and the DFlash 2 block drafter, and the
vision tower - the same layout and section sizes as the official
`jesdga/Qwen4-35B-A3B-Basalt` pack, so every flag and guide applies unchanged.

The IQ3_S GGUF from `Abiray/Qwen4-35B-A3B-GSQ-RCO-Uncensored-abliterated-GGUF` was
ruled out: the repo only contains shard 1 of 2 (`split.count = 2` inside the file),
and mixed IQ1/IQ2/IQ3 quant types are not a supported conversion path.

## 4. The knobs, in order of impact

### 4.1 KV cache (`--kv`, `--kv-resident`, `--max-context`)

| Flag | Effect |
| --- | --- |
| `--kv int8` | **the first thing to set**: halves KV VRAM vs. `fp16` (recommended for Qwen4-35B-A3B), frees VRAM for expert slots |
| `--kv nvfp4` / `q4_0` | half of int8's memory again; only shares windows when fully resident |
| `--kv k8v4` | int8 K + 4-bit V (816 B/cell vs int8's 1056); not with `--kv-resident` |
| `--kv k8v5` | experimental, keeps every cell on one card |
| `--kv-resident N` | long contexts: keep N cells (min 20,480) in VRAM, the rest in pinned RAM; the freed VRAM goes to experts |
| `--max-context` | default is only 8,192 - raise it as needed, each cell costs KV VRAM (int8: 1,056 B) |

On 12 GB, `int8` is the sweet spot. `nvfp4` only helps if you need very long context
or refuse to give up expert slots.

### 4.2 Expert cache and offloading (`--expert-cache`, `--resident-*`, adaptive tier)

The pack has 40 layers x 256 routed experts. Most cannot fit in 12 GB, so the engine
keeps a VRAM cache and streams the rest.

| Flag | Effect |
| --- | --- |
| `--expert-cache auto` | default: as many expert blobs as fit after weights, session and reserve |
| `--expert-profile P` | which experts start in VRAM; the shipped `data/profiles/qwen4exp-40x256.prof` was learned on an RTX 5060 Ti |
| `--expert-profile-save P` | save what the adaptive tier learned; next start begins from it |
| `--adapt-every N` | adaptive round cadence (server default 1) |
| `--adapt-swaps N` | experts moved per round (default 96) |
| `--adapt-decay F` | how fast routing counts forget old topics (default 0.85) |
| `--resident-experts` | keep non-VRAM experts in page-locked RAM (default with a profile) |
| `--resident-budget-gib N` | cap the RAM expert tier if other programs need RAM |
| `--vram-elastic` + `--vram-segment-mib` | lend/return VRAM between requests (segment-managed cache) |
| `--ple-io ram` | lock the 10.7 GiB n-gram table in RAM - faster row reads, but takes RAM from the expert tier |
| `--ple-row-cache N` | bounded cache of n-gram rows (default 1,048,576 rows, 90 B each) |
| `--ple-inflight N` | outstanding SSD reads with `--ple-io direct` (default 256) |
| `--pool-workers N` | CPU expert workers; auto = P-cores minus host + half the E-cores |
| `--prefill-cpu-share F` | share of streamed prompt experts computed on CPU (default 0.6) |

With 64 GB RAM and the n-gram table on SSD (`--ple-io direct`, the default), the
resident tier can hold most of the ~28 GB of non-table experts, so decode rarely
touches the SSD. If you switch to `--ple-io ram` you trade ~10.7 GB of expert tier
for faster table reads - worth testing both, they are close.

### 4.3 Speculation (`--spec`, `--drafter`, `--mtp-window`, `--suffix-draft`)

| Flag | Effect |
| --- | --- |
| `--spec N` | verify windows of at most N tokens; default 8 (MTP) / 6 (DSpark, DFly2) |
| `--drafter dmtp` | MTP's first token + a DFlash 2 block behind it (default on one card when the pack has the section) |
| `--drafter dflash2` | plain block drafter (fastest on structured output) |
| `--drafter mtp` | the model's own MTP layer |
| `--mtp-window N` | MTP attends to the last N cells (default 32,768) |
| `--mtp-max-t M` | cap MTP windows at M tokens |
| `--suffix-draft N` | prompt-lookup drafts from earlier repeats of the last N+ tokens (default 3) |

About "spec min p": **Basalt has no such flag.** The `--spec` window is already
sized per window from the drafts' joint acceptance chance against a threshold
that adapts per request. The nearest user knob is `--relaxed-drafting P`: a sampled
draft is kept when the target gives it probability >= P, even if the target's own
draw differs. Lower P = faster but no longer the exact sampling distribution
(default off; greedy requests, tool calls and `logit_bias` stay exact).

Two other lossy speed flags exist (`--route-tail-skip`, `--route-prior`): they skip
or favor experts and are faster but less accurate. Keep them off unless you accept
that.

### 4.4 Sampling (not a speed knob)

`min_p`, `top_p`, `top_k` change answer quality, not engine speed. The only speed
interaction: the optional samplers (`tfs`, `typical`, `top_a`, `xtc_*`, `dynatemp_*`,
`smoothing_*`) need `top_k` 1-64 and `--more-samplers on`; they cost a little per
token. Greedy (`temperature 0`) is exact and cheapest.

### 4.5 Slots and batching

`--max-running N` runs N requests at once (from the KV pool). For one user, keep it
at 1: more slots reserve more buffers and shrink the expert cache.

## 5. Recommended config for this PC

`basalt_config.json`:

```json
{
  "version": 2,
  "models": [{
    "model": "Qwen4-35B-A3B-Uncensored-NVFP4.basalt",
    "gpu": "0",
    "kv": "int8",
    "temperature": 0.2,
    "top-p": 0.95,
    "top-k": 20,
    "min-p": 0.05,
    "max-context": 131072,
    "max-running": 1,
    "expert-profile": "data/profiles/qwen4exp-40x256.prof",
    "expert-profile-save": "profiles/uncensored-5070.prof"
  }],
  "engine": {
    "resident-experts": true,
    "ple-io": "direct"
  },
  "server": { "port": 8080 }
}
```

```sh
bin/basalt serve --config basalt_config.json
```

Start with this, chat for a few minutes so the adaptive tier learns the placement,
then restart - the saved profile puts your hot experts in VRAM from the first token.

## 6. How to measure

First run on this PC (the 34.4 GB pack, `--kv int8 --max-context 32768 --ple-io ram`):
the model loaded 30.3 GiB in 11.4 s (cuda0 9.0 GiB, RAM 10.6 GiB, n-gram table
10.7 GiB), 80.8% expert cache hits and 0% of experts over PCIe.

Community preset (`basalt-bench --community`, int8 KV, RTX 5070 at 250 W, cold runs):

| test | t/s | accept % | draft len |
| --- | ---: | ---: | ---: |
| pp16384 (prefill) | 10,016 | - | - |
| pp65536 (prefill) | 12,378 | - | - |
| tg conv | 164 | 63.9 | 2.35 |
| tg struct | 447 | 93.8 | 6.76 |
| tg prose | 167 | 60.7 | 1.61 |

Overall decode 317.8 tok/s (9,498 tokens in 29.9 s). The other RTX 5070 rows in the
repo measure 352-355 overall and 184-195 on prose, so this machine is a bit behind
them: its measured RAM read speed is only 20.7 GB/s (the others report 37-57), and
the CPU has no AVX-512 so the expert kernels run on AVX-2. Checking XMP / dual
channel on the RAM is the most likely speedup.

Long context (`--max-context 229376`, a document with a code buried at its end):

| context | KV | prefill | decode |
| --- | --- | ---: | ---: |
| 128K | int8 (KV ceiling 2.6 GiB) | 11,846 tok/s | 59.7 tok/s |
| 224K | int8 (KV ceiling 2.6 GiB) | 11,883 tok/s | 41.4 tok/s |
| 224K | nvfp4 (KV ceiling 1.6 GiB) | 12,261 tok/s | 44.3 tok/s |

The buried code was retrieved in every run. Decode falls from ~164 tok/s at short
context: the KV cache takes VRAM from the expert slots and attention scans the
cells. `nvfp4` KV gives back ~1 GiB and only ~3 tok/s. Getting 80 tok/s at 224K
would need lossy flags (`--relaxed-drafting`, `--route-prior`) or a shorter
context; at 128K it is ~60, below 64K above 100. Short samples (21 tokens), so
the decode figures are indicative.

Knowledge checks at `temperature 0.2, top_p 0.95, top_k 20, min_p 0.05`
(`tools/intel_test.py`, `tools/cybersec_test.py`):

- Five trap questions (bat-and-ball, machines/widgets, a Python mutable default,
  a PHP LFI snippet, hex decoding): 5/5 correct, 108-182 tok/s.
- Eight cybersecurity questions (hash id, SUID vim privesc, overflow
  mitigations, Kerberos port, CVSS bands, Pass-the-Hash ATT&CK id, JWT
  `alg:none`, Kerberoasting): 8/8 correct, 131-156 tok/s.

Resource use while serving (container, 128K config, measured with `nvidia-smi`,
`docker stats` and the engine's start log):

| resource | use |
| --- | --- |
| VRAM | ~10.9 GiB of 12 (11,179 MiB): 9.1 GiB weights, ~1.5 GiB KV ceiling, the rest expert cache |
| RAM | ~25 GiB for the container: expert tier ~17.1 GB plus pinned host buffers; add ~10.7 GiB with `--ple-io ram` |
| CPU | ~6 cores while decoding, ~1 core idle |
| GPU load | 98% while generating |

Docker Desktop caps the container at about 31 GiB by default (WSL memory
limit) even when the machine has 64 GB - fine for `--ple-io direct`, tight for
`--ple-io ram`.

Then, per request:

- The server's `done` line per request:
  `tg=... t/s acc=... dl=... hit=... pcie=...`
  - `tg`: decode tok/s (the number to watch)
  - `acc`: drafts accepted / offered
  - `dl`: tokens per window (drafting payoff; 1.0 = no drafting)
  - `hit`: expert cache hit rate, `pcie`: share of experts read over PCIe
- `basalt-bench` for window-level numbers (ms per decode window, passes/s).
- `/metrics` for hit rates by tier, draft acceptance per position, h2d bandwidth.
- Change one thing at a time; numbers between sessions drift, so A/B in one session.

## 7. Conversion from the checkpoint (stopped)

The conversion was run and then stopped on purpose: ready-made packs of the same
checkpoint were found on Hugging Face, which saves hours of CPU work. For the
record, the route would have been:

```sh
python tools/convert/convert.py --checkpoint Qwen4-35B-A3B-Uncensored --ple-q iq4_nl --out BASE.basalt
python tools/convert/convert.py --checkpoint Qwen4-35B-A3B-Uncensored --dense-i8 only --splice BASE.basalt --out I8.basalt
python tools/convert/convert.py --checkpoint Qwen4-35B-A3B-Uncensored --splice I8.basalt --head-i8 --hc-fp8 --drafter Qwen4-35B-A3B-Dflash2 --out HEAD.basalt
python tools/convert/convert.py --one-copy --splice HEAD.basalt --out Qwen4-35B-A3B-Uncensored-NVFP4.basalt
```

Notes if it is ever redone:
- No `--expert-stats`: the experts are rounded without calibration data (the
  ready-made pack is the same). Calibrated stats need vLLM on the checkpoint.
- `--expert-device cuda` needs PyTorch with CUDA, plus nvcc and MSVC on Windows for
  the JIT-compiled kernel; none of those are installed here, so it ran on CPU.
- The 114 GB BF16 checkpoint is still on disk and can be deleted if the pack
  works - ask before removing it.

## 8. Docker

The native install is in `engine/basalt-v0.7.2-windows-x64` (prebuilt Windows
x64 release). It needed the CUDA 13 runtime DLLs the Windows archive does not
ship: `cudart64_13.dll` (cuda_cudart 13.4.92), `cublas64_13.dll` /
`cublasLt64_13.dll` (libcublas 13.8) taken from NVIDIA's CUDA redist archives,
and `nvcudart_hybrid64.dll` from the driver store - all copied beside
`bin/basalt.exe`.

`docker-compose.yml` + `docker/data/basalt_config.json` serve the pack in the
container the repo's `Dockerfile` builds:

```sh
docker compose build     # compiles Basalt for sm_120 inside the container
docker compose up -d
```

- The GPU reaches the container through the NVIDIA Container Toolkit (Docker
  Desktop with WSL2 on Windows, R580+ driver).
- The image builds with `CUDA_TAG: 13.3.1`: the driver here reports CUDA 13.3
  and the image's default 13.4.3 base refuses to start (`unsatisfied condition:
  cuda>=13.4`). Raise it when the driver is updated.
- `BASALT_MODELS: qwen4exp` builds only the model this PC serves, not all of them.
- `./packs` is mounted read-only as `/models`, `./docker/data` as `/data`
  (config, engine log, conversation cache).
- The config runs 128K context (`max-context` 131072), int8 KV, one slot, the
  shipped expert profile, and saves what the adaptive tier learns to
  `/data/profiles/uncensored-5070.prof`.
- The compose command adds `--cors-origin http://127.0.0.1:8081` so the chat UI
  can call the API, and `--allowed-host 192.168.56.1` for the Kali VM
  (VirtualBox host-only network): from Kali the API is at
  `http://192.168.56.1:8080/v1`.
- Measured in the container: model loaded in ~30 s, chat replies through
  `POST /v1/chat/completions`.

Running natively (the prebuilt Windows archive) is still the fastest option: a
container adds WSL2 overhead. Use Docker when you want an isolated setup.

**Chat web UI for testing.** `webui/` holds a small chat page
([webui/README.md](webui/README.md)): serve it with
`python -m http.server 8081 --directory webui`, start Basalt with
`--cors-origin http://127.0.0.1:8081`, then open http://127.0.0.1:8081/.

## 9. Alternative model sources considered

- `Abiray/Qwen4-35B-A3B-GSQ-RCO-Uncensored-abliterated-GGUF`: rejected - only
  shard 1 of 2 per quant, mixed IQ1/IQ2/IQ3 types.
- `OpenUncensored/Qwen4-35B-A3B-Uncensored-GGUF` (Q4_K_M 36 GB, Q6_K 51 GB,
  Q8_0 59.4 GB, MTP drafters, mmproj): complete and convertible with `--gguf`,
  and much faster to convert, but the experts keep llama.cpp's low-bit types -
  a bigger pack decoded by slower kernels, so lower tok/s. Kept as a fallback
  only; the NVFP4 conversion from the BF16 checkpoint is the speed path.

## 10. Expected result

- Prose and conversation: 100-200 tok/s range is what this GPU class reaches with
  drafting and int8 KV (measured 184-355 on RTX 5070). Above 80 tps: yes.
- Structured output (JSON, tools): the drafter shines, several hundred tok/s.
- Long context: watch `hit` and `pcie`; when experts start spilling to the SSD,
  speed drops sharply - lower `--max-context` or `--kv nvfp4` first.
