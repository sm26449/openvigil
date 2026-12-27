# An assistant on top of the system: the MCP server

An assistant (Claude Desktop, Claude Code, an agent in Node-RED, any MCP client) can ask the system
what happened, search the detection snapshots, request a camera's frame, see the recommendations and
switch the house mode. It does not trigger sirens and does not delete anything.

## What it offers

| Tool | What it does |
|---|---|
| `camere` | the list of cameras, with what each one can do |
| `stare` | what is recording, active detections, space, noise, mode, version |
| `evenimente` | the event log, filterable by `tip` (type), `camera`, `zi` (day), `text`, `severitate_minima` (minimum severity), `limita` (limit) |
| `episoade` | the presence episodes (who, how long, which way), with their description |
| `scena` | a camera's "something new" candidates, with the proposed label and the human verdict |
| `cauta` | visual search in the snapshots from a free description ("the garbage truck") |
| `intreaba` | a question in natural language ("when did the garbage truck come?"), with evidence |
| `poza` | a camera's current frame (JPEG) |
| `recomandari` | what would improve detection on a camera |
| `mod` | reads or switches the mode: `acasa` (home), `plecat` (away), `noapte` (night) |

Times are local. Responses are JSON in `content[0].text` (and `structuredContent`); pictures are
`image` content.

## How to connect

The entry point is `POST /mcp` (Streamable HTTP, the variant with a JSON response), with the token from
**Settings → Automations → Command token**, sent as an `X-Token` header or as
`Authorization: Bearer <token>`. The server → client SSE stream is not offered (`GET /mcp` returns
405); clients treat it as optional.

A call by hand:

```bash
curl -s https://nvr.example.com/mcp -H "X-Token: $JETON" -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"evenimente","arguments":{"tip":"episod","limita":5}}}'
```

### Claude Desktop (or another client that starts servers as processes)

The bridge `scripts/openvigil_mcp.py` translates stdio into HTTP calls. No dependencies, only Python 3.
In `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "openvigil": {
      "command": "python3",
      "args": ["/path/to/openvigil_mcp.py"],
      "env": {
        "OPENVIGIL_URL": "https://nvr.example.com",
        "OPENVIGIL_TOKEN": "the token from Settings → Automations"
      }
    }
  }
}
```

### Claude Code

```bash
claude mcp add openvigil -e OPENVIGIL_URL=https://nvr.example.com -e OPENVIGIL_TOKEN=... -- python3 /path/to/openvigil_mcp.py
```

### Node-RED

An `http request` node (POST, JSON) to `/mcp` with the `X-Token` header, the body being the JSON-RPC
message above. For an LLM agent in Node-RED, the tools from `tools/list` can be given to the model as
functions; each of its calls becomes a `tools/call`.

## The language model

The episode summaries (one sentence, from facts) and the vocabulary translations are written by the
local language model (Qwen2.5-VL, in nvr-ai), with no configuration. For a larger model or a more
powerful machine on the network, **Settings → Tools → Language model and assistant** takes an
OpenAI-compatible server (Ollama, LM Studio, vLLM): the address with `/v1` at the end, the model name,
the key if it asks for one; "Test the model" makes a short call. LLM episode summaries are turned on
separately (the checkbox in the same card); the template text stays in the event as `text_sablon`.

## Security

- The same token as the automation API: whoever has it sees the event log and the snapshots of all
  cameras and can switch the mode. Generate another one from Settings if it has leaked.
- The token is sent only in the header, never in the address.
- The tools are read-only, with a single exception (the mode). The siren, the relays and the
  announcements deliberately stay on the v1 API, outside the assistant.
