"""
A failed tool call must never look like a real answer.

Before this fix, when the MCP server was down, add(42, 17) returned 0 and
check_inbox returned [], so the agent told the user "42 + 17 = 0" and
"your inbox is empty". Now a failure comes back as an "ERROR: ..." message.
"""
import asyncio
import importlib.util
import smtplib
import socket
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from mcp.types import CallToolResult, TextContent

import tools.mcp_client as mcp_client
from tools.mcp_mail import check_inbox, read_email, reply_to_email, send_email
from tools.mcp_math import add, multiply

ROOT = Path(__file__).resolve().parents[1]
MCP_SERVER = ROOT / "McpServer"

TOOL_CALLS = [
    (add, {"args": [42, 17]}),
    (multiply, {"args": [6, 7]}),
    (send_email, {"subject": "hi", "body": "test", "to_email": ["a@example.com"]}),
    (check_inbox, {"limit": 3}),
    (read_email, {"email_id": "1"}),
    (reply_to_email, {"email_id": "1", "body": "thanks"}),
]


def _url_with_nothing_listening():
    # Take a free port and close it again, so nothing answers there.
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    return f"http://127.0.0.1:{port}"


def _fake_server(monkeypatch, result):
    """Make every MCP call return `result` without a real server."""

    class FakeSession:
        def __init__(self, read, write):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def initialize(self):
            pass

        async def call_tool(self, name, arguments):
            return result

    @asynccontextmanager
    async def fake_sse_client(url):
        yield (None, None)

    monkeypatch.setattr(mcp_client, "sse_client", fake_sse_client)
    monkeypatch.setattr(mcp_client, "ClientSession", FakeSession)


def _load_server_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("tool, tool_input", TOOL_CALLS, ids=lambda x: getattr(x, "name", ""))
def test_server_down_gives_an_error_not_a_fake_value(monkeypatch, tool, tool_input):
    monkeypatch.setattr(mcp_client, "MCP_SERVER_URL", _url_with_nothing_listening())

    result = asyncio.run(tool.ainvoke(tool_input))

    assert result not in (0, [], {}, False, True)
    assert isinstance(result, str)
    assert result.startswith("ERROR:")
    assert tool.name in result


def test_error_from_the_server_is_passed_on(monkeypatch):
    _fake_server(monkeypatch, CallToolResult(
        content=[TextContent(type="text", text="Error executing tool check_inbox: login failed")],
        isError=True,
    ))

    result = asyncio.run(check_inbox.ainvoke({"limit": 3}))

    assert result.startswith("ERROR:")
    assert "login failed" in result


def test_success_returns_the_server_text(monkeypatch):
    _fake_server(monkeypatch, CallToolResult(content=[TextContent(type="text", text="59.0")]))

    assert asyncio.run(add.ainvoke({"args": [42, 17]})) == "59.0"


def test_server_check_inbox_raises_instead_of_returning_empty(monkeypatch):
    module = _load_server_module("mcp_check_inbox", MCP_SERVER / "tools" / "emails" / "check_inbox.py")

    def refuse(*args, **kwargs):
        raise ConnectionRefusedError("IMAP server refused the connection")

    monkeypatch.setattr(module.imaplib, "IMAP4_SSL", refuse)

    with pytest.raises(ConnectionRefusedError):
        module.check_inbox(limit=1)


def test_server_send_email_raises_instead_of_returning_false(monkeypatch):
    module = _load_server_module("mcp_send_mail", MCP_SERVER / "tools" / "emails" / "send_mail.py")

    def refuse(*args, **kwargs):
        raise smtplib.SMTPAuthenticationError(535, b"bad password")

    monkeypatch.setattr(module.smtplib, "SMTP_SSL", refuse)
    monkeypatch.setattr(module.smtplib, "SMTP", refuse)

    with pytest.raises(smtplib.SMTPAuthenticationError):
        module.send_email(subject="hi", body="test", to_email=["a@example.com"])


def test_server_add_raises_on_bad_input():
    module = _load_server_module("mcp_add_errors", MCP_SERVER / "tools" / "math" / "add.py")

    with pytest.raises(TypeError):
        module.add(args=[1, "not a number"])
