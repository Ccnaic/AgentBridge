# AgentBridge

Delegate text to OpenCode, Tencent CodeBuddy CLI or a local worker via CLI, Python or MCP. Python 3.11+. Core uses only the standard library.

## Offline demo

From a source checkout with Python on PATH, run:

```sh
echo "hello" | python bridge.py demo --config examples/demo.toml
python -m pip install .
agentbridge list
```

## Live use

Install and sign in to each provider CLI separately. Requests may incur charges. Choose oc for OpenCode, wb for CodeBuddy CLI or both for concurrent calls with identical input. By default each CLI selects its model.

```sh
echo "Suggest CSV parser tests" | agentbridge oc --timeout 90
```

Each line is an independent JSON result containing text or error. Exit 1 preserves partial results. Use --model for a single worker or --oc and --wb for both. Python callers can use `from agentbridge import delegate` and `delegate("oc", "Your task")`.

Install the optional MCP server with `python -m pip install ".[mcp]"`. Launch `agentbridge-mcp` over stdio. Tools are list_workers and delegate_text(worker, prompt, timeout). AGENTBRIDGE_WORKERS is a comma-separated allowlist that defaults to oc.

See [example config](examples/config.toml). Set AGENTBRIDGE_CONFIG to the absolute path of a trusted TOML file. Custom workers receive UTF-8 stdin and return plain text or JSON with a text field. Use absolute paths for scripts.

Children inherit user permissions and environment variables. Treat configuration as executable code. Tool restrictions do not provide sandboxing. Do not submit secrets. Providers can store sessions. Optional --log-dir writes plaintext. No account or credentials are bundled. Independent project under MIT.
