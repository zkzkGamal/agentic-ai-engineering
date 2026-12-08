from langchain.tools import tool

from .mcp_client import call_mcp_tool


# Each wrapper returns the server's answer as text, or an "ERROR: ..." message.
# It never returns [], {} or True/False on its own: the agent would read that as
# "your inbox is empty" or "the email was sent" when it does not know.

@tool()
async def send_email(subject: str, body: str, to_email: list[str]) -> str:
    """
        Send an email.
        args:
            subject: str
            body: str
            to_email: list[str]
        returns:
            the server's reply, or an ERROR message if the email was not sent
    """
    return await call_mcp_tool(
        "send_email", {"subject": subject, "body": body, "to_email": to_email}
    )


@tool()
async def check_inbox(limit: int = 5) -> str:
    """Fetch recent emails from inbox. Returns list of dicts with subject, from, body snippet."""
    return await call_mcp_tool("check_inbox", {"limit": limit})


@tool()
async def read_email(email_id: str) -> str:
    """Read a specific email by its ID."""
    return await call_mcp_tool("read_email", {"email_id": email_id})


@tool()
async def reply_to_email(email_id: str, body: str) -> str:
    """Reply to a specific email by its ID."""
    return await call_mcp_tool("reply_to_email", {"email_id": email_id, "body": body})
