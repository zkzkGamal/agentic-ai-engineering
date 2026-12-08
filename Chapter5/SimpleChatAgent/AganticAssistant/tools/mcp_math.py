from langchain.tools import tool

from .mcp_client import call_mcp_tool


# Each wrapper returns the server's answer as text, or an "ERROR: ..." message.
# It never returns 0 on failure: the agent would read that as the real result.

@tool()
async def add(*args, **kwargs) -> str:
    """Add any number of arguments."""
    return await call_mcp_tool("add", {"args": args, "kwargs": kwargs})


@tool()
async def multiply(*args, **kwargs) -> str:
    """Multiply any number of arguments."""
    return await call_mcp_tool("multiply", {"args": args, "kwargs": kwargs})
