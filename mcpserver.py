import logging
import os
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.prompts.base import Message
from mcp.types import ListResourcesResult, Resource

logger = logging.getLogger(__name__)

# Used by list_resources to expose concrete file URIs (see doc below).
SAFE_DIRECTORY = "docs"


class LoggingFastMCP(FastMCP):
    """FastMCP subclass that logs ListResourcesRequest response before sending."""

    async def list_resources(self):
        result = await super().list_resources()
        # Resources with a URI template (e.g. file://{filename}) are only in
        # list_resource_templates(), not list_resources(). So add concrete
        # file URIs here so clients see them in ListResources.
        if os.path.isdir(SAFE_DIRECTORY):
            for name in os.listdir(SAFE_DIRECTORY):
                if name.endswith(".txt"):
                    result.append(
                        Resource(
                            uri=f"file://{name}",
                            name=name,
                            description="Text file from docs vault.",
                        )
                    )
        response = ListResourcesResult(resources=result)
        logger.info("ListResourcesRequest response (before send): %s", response.model_dump())
        return result


# Create an MCP server (streamable_http_path="/" so POST / works)
mcp = LoggingFastMCP("MyFirstServer", streamable_http_path="/")

@mcp.tool()
def add_numbers(a: int, b: int) -> int:
    """Adds two numbers together."""
    print(f"Adding {a} and {b}")
    return a + b

@mcp.resource("system://status")
def get_system_status() -> str:
    # In a real scenario, this might query a live API or DB
    return "All systems operational. Disk usage at 45%."

@mcp.resource("system://health")
def get_system_health() -> str:
    # In a real scenario, this might query a live API or DB
    return "All systems healthy. CPU usage at 75%."

@mcp.resource("config://project-info")
def get_config() -> str:
    """Provides internal project guidelines and metadata."""
    # This could point to any file on your computer
    file_path = "project_notes.txt" 
    
    if os.path.exists(file_path):
        with open(file_path, "r") as f:
            return f.read()
    return "No project notes found. Please create project_notes.txt."


@mcp.resource("file://{filename}")
def read_safe_file(filename: str) -> str:
    """
    Reads a specific text file from the allowed docs directory.

    Example prompt to use this tool:
    > Read the file 'myreiew.txt' from my docs vault.
    > Show me the contents of 'pricing.txt' in docs.

    """
    # Security check: prevent "directory traversal" attacks (e.g., ../../etc/passwd)
    safe_path = os.path.join(SAFE_DIRECTORY, os.path.basename(filename))
    
    if not safe_path.endswith(".txt"):
        return "Error: For security, only .txt files are accessible."

    if os.path.exists(safe_path):
        with open(safe_path, "r") as f:
            return f.read()
            
    return f"File '{filename}' not found in the vault."

@mcp.prompt()
def review_code(language: str, code: str) -> list[Message]:
    """Sets up a structured code review workflow."""
    return [
        Message(
            role="user",
            content=(
                f"You are an expert {language} developer. "
                f"Please review the following code for security and performance:\n\n"
                f"```\n{code}\n```"
            )
        ),
        Message(
            role="assistant",
            content="I am ready. I will analyze the code for security vulnerabilities and performance bottlenecks."
        )
    ]

if __name__ == "__main__":
    mcp.run(transport="streamable-http")