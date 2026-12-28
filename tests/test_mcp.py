import importlib.util
import os
import sys
import unittest
from pathlib import Path


@unittest.skipUnless(importlib.util.find_spec("mcp"), "optional MCP extra")
class Protocol(unittest.IsolatedAsyncioTestCase):
    async def test_stdio(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        env = dict(
            os.environ,
            AGENTBRIDGE_CONFIG=str(Path("examples/demo.toml").resolve()),
            AGENTBRIDGE_WORKERS="demo",
            AGENTBRIDGE_LOG_DIR="",
        )
        params = StdioServerParameters(
            command=sys.executable, args=["-m", "agentbridge.server"], env=env
        )
        async with stdio_client(params) as streams, ClientSession(*streams) as client:
            await client.initialize()
            tools = await client.list_tools()
            self.assertEqual(
                {t.name for t in tools.tools}, {"list_workers", "delegate_text"}
            )
            for name, expected in [("demo", "hello"), ("oc", "worker disabled")]:
                result = await client.call_tool(
                    "delegate_text", {"worker": name, "prompt": "hello"}
                )
                self.assertIn(expected, result.content[0].text)
