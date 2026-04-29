# image-vault

用于管理 AI 生成图片与导入图片的本地资产库 CLI。

- 生成图片并按 prompt 复用（避免重复调用 API）
- 导入本地图片并自动打标
- 解析 ppt-engine YAML placeholder，输出可直接渲染的 resolved YAML
- 内置 SQLite FTS5 全文搜索（支持可选 simple tokenizer 扩展）

## 快速开始

### 1) 安装依赖

```bash
uv sync
```

### 2) 初始化库

```bash
uv run vault init
```

默认会初始化到 `~/Pictures/image-vault`（可交互修改），并创建：

- `$VAULT_DIR/vault.db`
- `$VAULT_DIR/images/`

### 3) 配置环境变量

至少需要：

- `VAULT_DIR`（`vault init` 后按提示写入 shell 配置）
- `FAL_KEY`（生成图片）

导入识别还需要：

- `XIAOMI_API_KEY`
- `XIAOMI_BASE_URL`

可选（FTS5 分词增强）：

- `VAULT_SIMPLE_EXT`（SQLite `libsimple` 扩展路径，不含 `.so/.dylib` 后缀）

## SQLite FTS5 全文搜索扩展

`vault search` 基于 SQLite FTS5。数据库初始化和连接阶段都会尝试加载 `libsimple` 扩展：

- 扩展可用：使用 `tokenize='simple'`
- 扩展不可用：自动回退 `tokenize='unicode61'`

如果不配置 `VAULT_SIMPLE_EXT`，程序会尝试默认路径：

- `~/.config/image-vault/libsimple`（自动匹配 `.dylib` 或 `.so`）

## 常用命令

### init

```bash
uv run vault init [--install-simple] [--simple-url URL]
```

初始化（或幂等重初始化）vault 目录和数据库。

### clean

```bash
uv run vault clean [--yes]
```

安全清理命令，只删除数据库相关文件：

- `vault.db`
- `vault.db-wal`
- `vault.db-shm`
- `vault.db-journal`

不会删除 `images/` 目录及其中图片资产。

### generate

```bash
uv run vault generate "一张商务会议室照片" \
	[--size 1792x1024] \
	[--model MODEL] \
	[--provider fal|openai] \
	[--tag "商务,会议室"] \
	[--json]
```

### import

```bash
uv run vault import ./assets \
	[--recursive] \
	[--skip-existing] \
	[--dry-run] \
	[--tag "手动标签A,手动标签B"] \
	[--json]
```

### list / show / search / stats

```bash
uv run vault list [--tag 标签] [--limit 20] [--json]
uv run vault show <image_id> [--json]
uv run vault search "会议室" [--limit 20] [--json]
uv run vault stats [--json]
```

### resolve

```bash
uv run vault resolve content/demo.yaml \
	[-o content/demo.resolved.yaml] \
	[--dry-run] \
	[--size 1792x1024] \
	[--model MODEL] \
	[--provider fal|openai] \
	[--json]
```

## 与 ppt-engine 集成

```bash
uv run vault resolve content/demo-1.yaml -o content/demo-1.resolved.yaml
bun run.js content/demo-1.resolved.yaml --open
```

## 开发与测试

```bash
uv run pytest -q
uv run ruff check .
```
