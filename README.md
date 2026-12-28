# AgentBridge

把本机已配置的 AI 命令行工具接到同一个接口。可以在终端派发文本任务，从 Python 调用，或让支持 MCP 的客户端选择一个已授权的助手。

**Python 3.11+ · 核心零第三方依赖 · 可选 MCP · UTF-8 JSON Lines**

[English quick start](README.en.md) · [示例配置](examples/config.toml) · [可选 Skill](skills/agent-bridge/SKILL.md)

## 先试一次，不需要账号

在源码目录使用 PowerShell 7 或 Bash 运行以下命令。离线示例只回显文本，不访问模型。

```sh
echo "Hello AgentBridge" | python bridge.py demo --config examples/demo.toml
```

返回的 JSON 中应包含 `"worker": "demo"` 和 `"text": "Hello AgentBridge"`。如果系统使用 python3，请同时将示例配置中的 python 改为 python3。Windows PowerShell 5.1 输入中文前设置 `$OutputEncoding = [Text.UTF8Encoding]::new($false)`。

## 接入真实模型

先自行安装并登录 [OpenCode](https://opencode.ai/) 或 [腾讯 CodeBuddy CLI](https://www.workbuddy.cn/docs/cli/quickstart)。只需要安装准备使用的那一个。模型调用可能消耗订阅额度或产生费用。

```sh
python -m pip install .
agentbridge list
echo "Suggest three date parser edge cases." | agentbridge oc
echo "Review this claim: all years divisible by four are leap years." | agentbridge wb
echo "Compare merge sort and quicksort." | agentbridge both --timeout 90
```

| 名称 | 行为 |
| --- | --- |
| oc | 调用 opencode run，标题以 AgentBridge- 开头，保留会话编号（若返回） |
| wb | 调用 codebuddy 的非交互模式。使用 CLI 自己的登录信息，桌面登录和会员权益可能不同 |
| both | 同一任务同时发送给上述两端，先完成的先输出 |
| list | 检查配置和程序能否找到，不检测账号或额度 |

未指定模型时沿用底层 CLI 的默认选择。单端用 `--model`，双端用 `--oc` 和 `--wb` 分别指定。先用 `opencode models` 核对可用 ID。源码目录也可用 `python bridge.py` 或 `python -m agentbridge` 替代 `agentbridge`。

每个任务输出一行 JSON，包含 worker、title、started_at、requested_model、elapsed_seconds 以及 text 或 error。requested_model 只表示请求值。默认超时 150 秒，允许 1 到 3600 秒。退出码 0 表示成功，1 表示至少一个任务或日志写入失败，2 表示参数或输入错误。双端调用请逐行读取并保留成功结果。

## Python

```python
from agentbridge import delegate

result = delegate("oc", "List three edge cases for a CSV parser.", timeout=90)
print(result.get("text") or result["error"])
```

## MCP 客户端

执行 `python -m pip install ".[mcp]"`。以下为常见的 stdio 客户端配置片段，请按客户端格式合并。桌面程序找不到命令时，将 command 换成安装环境中 agentbridge-mcp 的绝对路径。默认仅开放 oc。按需添加 wb 或其他已配置的名称。

```json
{
  "mcpServers": {
    "agentbridge": {
      "command": "agentbridge-mcp",
      "env": { "AGENTBRIDGE_WORKERS": "oc" }
    }
  }
}
```

调用 `list_workers` 查看允许使用的名称，调用 `delegate_text` 传入 worker、prompt 和可选 timeout。模型由本地配置决定。工具不接受命令行、文件路径配置或模型覆盖。服务仅使用标准输入输出。

## 自定义助手

配置查找顺序依次为显式传入的 `--config`、环境变量 `AGENTBRIDGE_CONFIG`、用户目录中的 `.config/agentbridge/config.toml`。Python 可传 config 参数。内置助手允许仅覆盖 model 或 command。自定义助手需定义 kind 和 command。

```toml
[workers.review]
kind = "json"
command = ["python", "/absolute/path/to/reviewer.py"]
```

自定义程序从 stdin 读取 UTF-8 任务，可读取 AGENTBRIDGE_MODEL 环境变量。text 模式输出纯文本，json 模式输出含 text 的 JSON 对象或多行对象，返回 error 字段表示失败。也可用 opencode 或 codebuddy 复用对应适配器。每次运行使用独立临时工作目录，脚本参数请用绝对路径。配置示例见 examples 目录。

## 数据与权限

- 只加载自己信任的配置和本地程序。配置能指定要执行的程序。子进程继承环境变量和当前用户权限。临时目录和工具限制无法提供系统级隔离。内置适配器要求关闭工具，实际执行取决于底层版本及插件。
- 真实请求会把任务发给所选服务。不要输入密钥、私人材料或未经授权的代码。模型输出需要复核。超时后不自动重试，远程服务可能仍计费。
- 默认不另存桥接日志。传入 `--log-dir` 或设置 `AGENTBRIDGE_LOG_DIR` 可保存明文指令与回复。Python 接口使用 log_dir 参数。底层 CLI 可能另有会话历史。OpenCode 会话位于临时工作目录对应的项目下。
- 本项目不包含账号、订阅、第三方 CLI 或桌面端内部组件。个人版的 desktop 入口没有内置，需自行配置受支持的客户端。腾讯端请使用独立 CLI 登录。

## 开发

```sh
python -m pip install -e ".[mcp]"
python -m unittest discover -s tests -v
```

测试使用本地模拟进程和真实 MCP 标准输入输出，不调用付费模型。欢迎提交适配器和脱敏的协议样例。请在提交前清除本机路径、日志与账号信息。

MIT License · 独立社区项目，与各模型服务商无官方隶属关系。
