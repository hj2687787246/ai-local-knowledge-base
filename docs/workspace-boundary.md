# 工作区边界

## 三个目录的职责

| 路径 | 职责 |
|---|---|
| `D:\Develop\Projects\ai-coding-commander` | 判断什么时候查知识库，以及如何把检索结果纳入指挥官工作流 |
| `D:\Develop\Projects\ai-local-knowledge-base` | 开发 MCP Server、索引器、采集器、检索逻辑、manifest、脚本 |
| `D:\Develop\Knowledge\AI-KB` | 保存 Markdown 知识卡片、官方文档摘录、项目经验、日报和索引数据 |

## 规则

1. 指挥官不沉淀大规模技术资料。
2. 工具代码仓不保存长期知识资产。
3. 知识库资产目录不承担复杂业务逻辑。
4. 三者通过 MCP、命令行或配置文件连接。

