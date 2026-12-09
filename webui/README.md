# Basalt Chat web UI

A single-page chat client for the local Basalt server (`index.html`, no build step,
no dependencies).

## What it does

- Streams replies from the OpenAI-compatible endpoint `POST /v1/chat/completions`
  (`stream: true`) of the server at `http://127.0.0.1:8080`.
- Shows the model's thinking separately from the answer.
- Keeps the conversation history in the page (nothing is stored on disk).
- Temperature and max-tokens controls, a Stop button, and tokens/second per reply.

The model name and API address are constants at the top of the script in
`index.html` (`MODEL`, `API`) - edit them there if the server changes.

## How it is served

The page is plain static HTML, served by any static file server. The setup used
here:

```sh
# 1. the Basalt server, with CORS allowed for the page's origin
bin/basalt serve PACK.basalt --gpu 0 --port 8080 --kv int8 --max-context 32768 --ple-io ram --cors-origin http://127.0.0.1:8081

# 2. the page
python -m http.server 8081 --directory webui
```

Then open http://127.0.0.1:8081/.

`--cors-origin` is required: the page (port 8081) is a different origin from the
API (port 8080), so the browser refuses the calls without it. If you serve the
page from another port or host, pass that origin instead.

## Using another UI

The same endpoint works with any OpenAI-compatible client (Open WebUI,
SillyTavern, LibreChat, ...): base URL `http://127.0.0.1:8080/v1`, any API key
when none is configured on the server.
