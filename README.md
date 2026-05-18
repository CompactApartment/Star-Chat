# Star Agent

一个基于 LangGraph 的智能 AI Agent，支持 TUI 终端界面和 Web 双模式运行，具备技能插件系统、长期记忆和人工确认机制。

## 特性

- **双界面** — 支持 Textual TUI 终端界面和 FastAPI + WebSocket Web 界面
- **多后端** — 兼容 OpenAI API 格式的 LLM 后端（DeepSeek、Ollama 等）
- **技能插件** — 可扩展的技能系统，支持热重载和权限确认
- **长期记忆** — 基于时间衰减和 ChromaDB 向量检索的记忆系统
- **梦境提炼** — 自动对历史对话进行总结和知识提炼
- **高危确认** — 敏感操作需人工确认后才执行

## 快速开始

### 环境要求

- Python >= 3.10
- pip

### 安装

```bash
git clone git@github.com:CompactApartment/Star-Chat.git
cd Star-Chat
pip install -r requirements.txt
```

### 配置

```bash
cp config.example.json config.json
# 编辑 config.json，填入你的 API Key 和模型配置
```

### 运行

**Web 界面：**

```bash
./start_web.sh
# 浏览器打开 http://localhost:7861
```

**TUI 终端界面：**

```bash
python main.py
```

## 项目结构

```
Star/
├── main.py              # TUI 终端入口 (Textual)
├── web_server.py        # Web 服务入口 (FastAPI + WebSocket)
├── gateway.py           # LangGraph Agent 编排核心
├── llm_client.py        # LLM 客户端封装
├── config.json          # 配置文件 (不纳入版本控制)
├── config.example.json  # 配置模板
├── skills/              # 技能插件目录
│   ├── calculator/      # 计算器技能
│   └── shell_demo/      # Shell 演示技能
├── memory/              # 记忆系统
│   ├── manager.py       # 记忆管理器 (ChromaDB)
│   └── dream_processor.py  # 梦境提炼处理器
├── utils/               # 工具模块
├── workspace/           # AI 人格配置文件
│   ├── SOUL.md          # 性格、语气、价值观
│   ├── IDENTITY.md      # 身份定义
│   └── USER.md          # 用户信息
├── static/              # Web 前端静态资源
└── start_web.sh / stop_web.sh  # Web 服务启停脚本
```

## 可用命令

| 命令 | 说明 |
|---|---|
| `/new` | 创建新会话 |
| `/clear` | 清除聊天显示 |
| `/reset` | 重置对话上下文 |
| `/skills` | 列出已加载的技能 |
| `/reload <name>` | 热重载指定技能 |
| `/dream` | 触发梦境提炼 |
| `/help` | 显示帮助信息 |

## 技术栈

- [LangGraph](https://github.com/langchain-ai/langgraph) — Agent 状态图编排
- [FastAPI](https://fastapi.tiangolo.com/) + WebSocket — Web 服务
- [Textual](https://github.com/Textualize/textual) — TUI 终端界面
- [ChromaDB](https://www.trychroma.com/) — 向量记忆存储
- OpenAI Compatible API — LLM 后端
