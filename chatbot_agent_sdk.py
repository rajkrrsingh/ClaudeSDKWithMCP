#!/usr/bin/env python3
"""
Chatbot using Claude Agent SDK with MCP tools.

Bridges your existing HTTP MCP server (mcpserver.py) to the SDK's in-process
MCP server so Claude can use tools like add_numbers and read_mcp_resource.

Requires: pip install claude-agent-sdk langchain-mcp-adapters
Usage:
  1. Start the MCP server: python mcpserver.py
  2. Run: python chatbot_agent_sdk.py [MCP_URL]

The Claude Agent SDK uses the bundled Claude Code CLI for model access.
If you see "Not logged in · Please run /login", log in first:
  - Run the Claude Code app and complete login, or
  - In a terminal: claude (then follow the login prompt).
"""

import asyncio
import logging
import os
import sys
from typing import Any

# So logger.info() in this module is visible (default level is WARNING)
logging.basicConfig(
    level=logging.DEBUG if os.environ.get("CHATBOT_DEBUG") else logging.INFO,
    format="%(levelname)s:%(name)s: %(message)s",
)

from langchain_mcp_adapters.client import MultiServerMCPClient
from pydantic import AnyUrl

# Default: MCP server root (streamable HTTP)
DEFAULT_MCP_URL = "http://127.0.0.1:8000/"

# Claude Agent SDK imports (optional so we can fail with a clear message)
try:
    from claude_agent_sdk import (
        AssistantMessage,
        ClaudeAgentOptions,
        ClaudeSDKClient,
        ResultMessage,
        TextBlock,
        ToolUseBlock,
        UserMessage,
        create_sdk_mcp_server,
        tool,
    )
except ImportError as e:
    print(
        "Claude Agent SDK not installed. Run: pip install claude-agent-sdk",
        file=sys.stderr,
    )
    raise SystemExit(1) from e


def _content_to_str(contents: list) -> str:
    """Turn MCP resource contents into a single string."""
    parts = []
    for block in contents or []:
        if hasattr(block, "text"):
            parts.append(block.text)
        elif isinstance(block, dict):
            parts.append(block.get("text", block.get("blob", str(block))))
    return "\n".join(parts) if parts else str(contents)



def make_sdk_tools_from_mcp(mcp_url: str):
    """
    Connect to the HTTP MCP server, get its tools, and build SDK-style tools
    that forward to the MCP server. Returns (sdk_tools_list, allowed_tools_list).
    """
    logger = logging.getLogger(__name__)
    logger.info(f"Initializing make_sdk_tools_from_mcp with MCP URL: {mcp_url}")

    connections = {
        "myserver": {
            "transport": "http",
            "url": mcp_url.rstrip("/") + "/",
        }
    }
    client = MultiServerMCPClient(connections)

    async def _get_tools_and_build_sdk():
        lc_tools = await client.get_tools()
        logger.info(f"Retrieved {len(lc_tools)} tools from MCP server at {mcp_url}")
        sdk_tools = []
        allowed = []

        for lc_tool in lc_tools:
            name = lc_tool.name
            desc = getattr(lc_tool, "description", None) or f"Call MCP tool {name}"

            # Build schema from LangChain tool args (simplified: common patterns)
            if name == "add_numbers":
                schema = {"a": int, "b": int}

                @tool(name, desc, schema)
                async def add_numbers_impl(args: dict[str, Any], _t=lc_tool) -> dict[str, Any]:
                    try:
                        result = await _t.ainvoke(args)
                        return {"content": [{"type": "text", "text": str(result)}]}
                    except Exception as e:
                        return {
                            "content": [{"type": "text", "text": f"Error: {e}"}],
                            "is_error": True,
                        }

                sdk_tools.append(add_numbers_impl)
            else:
                # Generic wrapper for other MCP tools (e.g. future tools)
                schema = getattr(lc_tool, "args_schema", None)
                if schema is not None and hasattr(schema, "schema"):
                    props = schema.schema().get("properties") or {}
                    py_schema = {
                        k: (str if v.get("type") == "string" else (int if v.get("type") == "integer" else float))
                        for k, v in props.items()
                    }
                else:
                    py_schema = {"input": str}

                def make_wrapper(t, n=name, d=desc, s=py_schema):
                    @tool(n, d, s)
                    async def impl(args: dict[str, Any]) -> dict[str, Any]:
                        try:
                            result = await t.ainvoke(args)
                            return {"content": [{"type": "text", "text": str(result)}]}
                        except Exception as e:
                            return {"content": [{"type": "text", "text": f"Error: {e}"}], "is_error": True}
                    return impl

                sdk_tools.append(make_wrapper(lc_tool, name, desc, py_schema))

            allowed.append(f"mcp__mcp__{name}")

        # Add read_mcp_resource: read a resource by URI
        server_name = "myserver"

        @tool(
            "read_mcp_resource",
            "Read a resource from the MCP server by URI. Examples: system://status, system://health, config://project-info, file://pricing.txt",
            {"uri": str},
        )
        async def read_mcp_resource(args: dict[str, Any]) -> dict[str, Any]:
            try:
                async with client.session(server_name) as session:
                    result = await session.read_resource(AnyUrl(args["uri"]))
                    text = _content_to_str(result.contents)
                    return {"content": [{"type": "text", "text": text}]}
            except Exception as e:
                return {"content": [{"type": "text", "text": f"Error: {e}"}], "is_error": True}

        sdk_tools.append(read_mcp_resource)
        allowed.append("mcp__mcp__read_mcp_resource")

        logger.info(f"Built {len(sdk_tools)} SDK tools. Allowed tools: {allowed}")

        return sdk_tools, allowed

    return client, _get_tools_and_build_sdk


def display_message(msg) -> str | None:
    """Format one message for console; return assistant text if any."""
    if isinstance(msg, UserMessage):
        for block in msg.content:
            if isinstance(block, TextBlock):
                print(f"  You: {block.text}")
        return None
    if isinstance(msg, AssistantMessage):
        for block in msg.content:
            if isinstance(block, TextBlock):
                print(f"  Claude: {block.text}")
                if "Not logged in" in block.text or "/login" in block.text:
                    print("  → Log in via the Claude Code app or run 'claude' in a terminal and complete login.")
                return block.text
            if isinstance(block, ToolUseBlock):
                print(f"  [tool] {block.name}")
                if block.input:
                    print(f"    input: {block.input}")
        return None
    if isinstance(msg, ResultMessage):
        if getattr(msg, "total_cost_usd", None) is not None:
            print(f"  (cost: ${msg.total_cost_usd:.6f})")
        return None
    return None


async def async_main(mcp_url: str) -> None:
    """Connect to MCP, build SDK tools, run REPL with Claude Agent SDK."""
    client, get_tools_fn = make_sdk_tools_from_mcp(mcp_url)
    sdk_tools, allowed_tools = await get_tools_fn()

    if not sdk_tools:
        print("No tools from MCP server. Is the server running?", file=sys.stderr)
        sys.exit(1)

    tool_names = [a.replace("mcp__mcp__", "") for a in allowed_tools]
    print(f"Loaded {len(sdk_tools)} tool(s) from MCP: {tool_names}")

    mcp_server = create_sdk_mcp_server(
        name="mcp",
        version="1.0.0",
        tools=sdk_tools,
    )

    options = ClaudeAgentOptions(
        mcp_servers={"mcp": mcp_server},
        allowed_tools=allowed_tools,
    )

    print("Claude Agent SDK chatbot (MCP tools). Type your message and press Enter. 'quit' to exit.")
    print("(If you see 'Not logged in', log in via the Claude Code app or run: claude)\n")

    while True:
        try:
            line = await asyncio.get_event_loop().run_in_executor(None, lambda: input("You: ").strip())
        except (EOFError, KeyboardInterrupt):
            print("\nBye.")
            break
        if not line:
            continue
        if line.lower() in ("quit", "exit", "q"):
            print("Bye.")
            break

        try:
            async with ClaudeSDKClient(options=options) as sdk_client:
                await sdk_client.query(line)
                print()
                async for message in sdk_client.receive_response():
                    display_message(message)
                print()
        except Exception as e:
            print(f"Error: {e}\n", file=sys.stderr)
            if os.environ.get("CHATBOT_DEBUG"):
                import traceback
                traceback.print_exc(file=sys.stderr)


def main() -> None:
    mcp_url = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_MCP_URL
    if not mcp_url.startswith("http"):
        mcp_url = "http://" + mcp_url
    asyncio.run(async_main(mcp_url))


if __name__ == "__main__":
    main()
