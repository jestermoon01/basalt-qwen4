# basalt-qwen4

Deployment of the uncensored Qwen4-35B-A3B model on Basalt, for one Windows
laptop with an RTX 5070 (12 GB), i7-14700K, 64 GB RAM - served in Docker with a
128K context window.

- **Agent reproduction guide:** [AGENTS.md](AGENTS.md) - exact steps, hashes,
  commands, pitfalls.
- **Optimization details and measurements:** [OPTIMIZATION.md](OPTIMIZATION.md).
- **Docker:** [docker-compose.yml](docker-compose.yml), engine config in
  [docker/data/basalt_config.json](docker/data/basalt_config.json).
- **Chat web UI:** [webui/](webui/) (static page, served on port 8081).
- **Tools:** [tools/longctx_test.py](tools/longctx_test.py) - long-context
  speed check.

Quick start, from this folder:

```powershell
git clone https://github.com/jesdga95/basalt.git basalt
docker compose build
docker compose up -d
```

The model pack (`Qwen4-35B-A3B-Uncensored.basalt`, 34.4 GB) is downloaded from
Hugging Face - see AGENTS.md step 2. Weights are never stored in this repo.
