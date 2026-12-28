"""Optional stdio server. Only explicitly enabled aliases are exposed."""

import os

from .core import delegate, workers


def create_server():
    from mcp.server.fastmcp import FastMCP

    server = FastMCP("AgentBridge")
    names = [
        x.strip()
        for x in os.getenv("AGENTBRIDGE_WORKERS", "oc").split(",")
        if x.strip()
    ]
    table = workers()
    if not names or not set(names) <= set(table):
        raise ValueError("check AGENTBRIDGE_WORKERS")

    @server.tool()
    def list_workers() -> list[str]:
        """List allowed aliases."""
        return names

    @server.tool()
    def delegate_text(worker: str, prompt: str, timeout: int = 150) -> dict:
        """Send text to a configured external provider. This can consume credits."""
        if worker not in names:
            return {"error": "worker disabled"}
        return delegate(
            worker, prompt, timeout=timeout, log_dir=os.getenv("AGENTBRIDGE_LOG_DIR")
        )

    return server


def main():
    try:
        create_server().run(transport="stdio")
    except ModuleNotFoundError as exc:
        if exc.name != "mcp":
            raise
        raise SystemExit("Install the mcp extra first.") from None


if __name__ == "__main__":
    main()
