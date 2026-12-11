# Future enhancements

Ideas to improve quality and speed of this deployment, roughly by impact.
None of these are applied; the current setup is documented in AGENTS.md.

## Quality ("making the model smarter")

### Cheap, no retraining

1. Keep thinking on with a generous `max_tokens` (2000-8000+): a low cap lets the
   thinking consume the whole budget and the answer never starts.
2. Task sampling: `temperature 0.6`, `top_p 0.95`, `top_k 20` for reasoning,
   code and math; 0.2-0.4 for extraction; 0.9-1.0 only for creative writing.
3. Never enable the lossy flags for quality work: `--route-prior`,
   `--route-tail-skip`, `--relaxed-drafting`.
4. Use the engine's grammar support (JSON schema, tool-call grammar) so outputs
   are structurally valid, and pass tool definitions so the model can act.
5. Feed knowledge through the context window (RAG, documents, long code context)
   instead of relying on memory.
6. A proper system prompt plus one or two few-shot examples.
7. Keep KV at `int8` (or `fp16`): `nvfp4` KV is slightly lossy.

### Bigger levers (cost speed or money)

- A calibrated or higher-bit pack: this pack's NVFP4 experts are rounded
  without calibration statistics; an MXFP8 pack of the uncensored model would be
  closer to BF16 (bigger, slower). The official pack is calibrated but is the
  censored base model.
- LoRA fine-tuning for a specific domain or style - needs rented GPU compute
  (12 GB VRAM is not enough to train 35B), then a conversion.
- Expert statistics (vLLM calibration) to rebuild the pack with calibrated
  NVFP4 rounding.

## Speed

- Check RAM: the machine measured only 20.7 GB/s; enabling XMP / dual channel in
  BIOS could raise expert streaming speed toward the 37-57 GB/s other RTX 5070
  runs report.
- `--ple-io ram` when enough RAM is free (faster n-gram lookups; does not fit
  inside the current 31 GiB Docker memory cap).
- `--kv nvfp4` at very long contexts (about +3 tok/s at 224K, slightly lossy).
- Raise the Docker Desktop WSL memory limit to give the container more RAM.

## Operations

- Set an API key (`--api-key KEY`) before letting other devices on the LAN use
  the server.
- Reuse the saved expert profile across restarts (it is written to
  `/data/profiles/uncensored-5070.prof`).
- Delete the 114 GB BF16 checkpoint once the pack hash is verified.
- Optional: a full-featured UI (Open WebUI, SillyTavern) against the same
  `http://127.0.0.1:8080/v1` endpoint.
