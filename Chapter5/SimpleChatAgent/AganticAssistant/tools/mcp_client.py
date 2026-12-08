"""
One place that calls the MCP server for every tool wrapper.

The agent trusts whatever a tool returns. If a failed call came back as
0, [] or False, the agent would report it as a real answer
("42 + 17 = 0", "your inbox is empty"). So a failed call always comes
back as a message that starts with "ERROR:" and says the tool did not run.
"""
import json
import logging
import pathlib

import environ
from mcp import ClientSession
from mcp.client.sse import sse_client

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

base_path = pathlib.Path(__file__).parent.parent
e = environ.Env()
e.read_env(str(base_path / ".env"))

MCP_SERVER_URL = e("MCP_SERVER_URL", default="http://localhost:8000")

_NO_GUESS = "There is no result. Tell the user the tool failed; do not guess a value."


def _root_cause(exc: BaseException) -> BaseException:
    # The MCP client runs inside a task group, so the real error arrives
    # wrapped as "unhandled errors in a TaskGroup". Unwrap it.
    while getattr(exc, "exceptions", None):
        exc = exc.exceptions[0]
    return exc


def _result_text(result) -> str:
    parts = [c.text for c in result.content if getattr(c, "text", None)]
    if parts:
        return "\n".join(parts)
    if result.structuredContent is not None:
        return json.dumps(result.structuredContent)
    return ""


async def call_mcp_tool(name: str, arguments: dict) -> str:
    """Call one MCP tool. Returns its text, or an "ERROR: ..." message."""
    try:
        async with sse_client(f"{MCP_SERVER_URL.rstrip('/')}/sse") as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(name, arguments=arguments)
    except Exception as exc:
        cause = _root_cause(exc)
        logger.error(f"MCP call to {name} failed: {cause!r}")
        return (
            f"ERROR: the {name} tool did not run. The call to the MCP server at "
            f"{MCP_SERVER_URL} failed ({type(cause).__name__}: {cause}). {_NO_GUESS}"
        )

    text = _result_text(result)
    if result.isError:
        logger.error(f"MCP tool {name} returned an error: {text}")
        return f"ERROR: the {name} tool failed on the MCP server: {text}. {_NO_GUESS}"

    logger.info(f"MCP tool {name} returned: {text[:200]}")
    return text
