# MCP Integration with Claude Agent SDK

The project demonstrating the **Model Context Protocol (MCP)** with a FastMCP HTTP server and a Claude Agent SDK chatbot that uses MCP tools and resources.

## Overview

- **`mcpserver.py`** – MCP server built with FastMCP, exposing tools, resources, and prompts over HTTP (streamable).
- **`chatbot_agent_sdk.py`** – Chatbot that connects to this MCP server and lets Claude use its tools (e.g. `add_numbers`, `read_mcp_resource`) via the Claude Agent SDK.

## Project Structure

```
mcp-tutorial/
├── mcpserver.py          # MCP server (tools, resources, prompts)
├── chatbot_agent_sdk.py  # Claude Agent SDK chatbot using MCP
├── requirements.txt      # Python dependencies
├── project_notes.txt     # Optional; read via config://project-info
└── docs/                 # Optional; .txt files exposed as file:// resources
```

## Requirements

- Python 3.9+
- Dependencies in `requirements.txt` (including `mcp` for the server and `claude-agent-sdk`, `langchain-mcp-adapters` for the chatbot)

## Setup

```bash
python -m venv venv
source venv/bin/activate   
pip install -r requirements.txt
```

If the MCP server fails to run, install the MCP SDK:

```bash
pip install mcp
```

## Running the MCP Server

Start the server (streamable HTTP on port 8000 by default):

```bash
python mcpserver.py
```

The server exposes:

| Type     | Name / URI              | Description |
|----------|-------------------------|-------------|
| **Tool** | `add_numbers`           | Adds two integers. |
| **Resource** | `system://status`   | System status text. |
| **Resource** | `system://health`   | System health text. |
| **Resource** | `config://project-info` | Contents of `project_notes.txt`. |
| **Resource** | `file://{filename}` | Reads `.txt` files from the `docs/` directory (e.g. `file://pricing.txt`). |
| **Prompt** | `review_code`        | Structured code review prompt (language + code). |

Create a `docs/` folder and add `.txt` files to expose them as `file://` resources. Create `project_notes.txt` in the project root for `config://project-info`.

## Running the Chatbot

1. Start the MCP server in one terminal: `python mcpserver.py`
2. In another terminal, run the chatbot:

```bash
python chatbot_agent_sdk.py
# Or with a custom MCP URL:
python chatbot_agent_sdk.py http://127.0.0.1:8000/
```

The chatbot connects to the MCP server, discovers tools (including `read_mcp_resource` for resources), and runs a REPL. Type a message and press Enter; use `quit` or `exit` to stop.


Debug logging:

```bash
export ANTHROPIC_API_KEY=*******************
CHATBOT_DEBUG=1 python chatbot_agent_sdk.py
```

## Configuration

- **MCP server URL** – Default: `http://127.0.0.1:8000/`. Override by passing the URL as the first argument to `chatbot_agent_sdk.py`.
- **`project_notes.txt`** – Optional file in the project root; served as the `config://project-info` resource.
- **`docs/`** – Optional directory; only `.txt` files are exposed as `file://` resources (paths are restricted to prevent directory traversal).
