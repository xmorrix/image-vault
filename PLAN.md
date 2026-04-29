# image-vault — 执行计划

> **状态**：进行中  
> **创建**：2026-04-28  
> **最后更新**：2026-04-29（补充 clean 命令与文档同步）  
> **计划基准日期**：2026-04-28  
> **负责人**：lesterliu@energytrust-cn.com

---

## 概述

### 目标

构建一个独立的 CLI 工具 `image-vault`，用于管理 AI 生成图片的资产库。
核心能力：给定文字描述（prompt），优先从本地库中复用已有图片，未命中时调用 gpt-image-2 API 生成并入库；
同时提供 YAML resolve 命令，将 `ppt-engine` YAML 中的 `placeholder` 字段替换为本地图片路径，输出可直接渲染的 resolved YAML。

### 背景

`ppt-engine` 采用 YAML 驱动生成 PPT，支持在 `heroImage`、`backgroundImage`、`content.image`、`cards.items[].image`、`columns.items[].image` 等字段中写 `placeholder` 作为图片占位。
当前缺少对这些占位的图片生成与复用管理能力，导致每次生成 PPT 时图片无法复用，成本高且一致性差。
`image-vault` 作为独立工具补齐这一能力，通过文件（resolved YAML + 本地图片）与 `ppt-engine` 解耦集成。

### 范围

**包含（Phase 1 & 2）：**

- CLI 工具 `vault`，入口命令：`resolve` / `generate` / `import` / `list` / `show` / `search` / `stats` / `init` / `clean`
- 本地图片资产库（文件系统 + SQLite 元数据）
- 精确匹配复用（prompt hash）
- 调用 fal.ai `fal-ai/gpt-image-2` 生成图片
- 扫描 ppt-engine YAML 的所有 placeholder 字段，输出 resolved YAML
- 视觉识别导入：对本地图片/文件夹调用 Claude Vision 自动生成描述和标签并入库
- `--json` 输出支持，方便 agent 调用

**不包含（本次不做）：**

- CLIP 向量化与语义相似度检索（Phase 3，图片积累后再做）
- Web UI / 图片预览界面
- 多用户 / 云端同步
- 视频、音频资产管理

### 关键约束

- **技术栈**：Python + uv；Click CLI；PyYAML；fal-client；anthropic
- **CLI 风格**：`--json` 全局输出、子命令分组、友好报错
- **存储**：SQLite，图片文件存文件系统，元数据存 DB；`vault/core/db.py` 管理连接、DDL 与 FTS5 扩展加载
- **接口契约**：与 `ppt-engine` 唯一接口是文件（resolved YAML + 本地图片路径），语言无关
- **图像生成 API**：优先 fal.ai（`FAL_KEY`），预留 OpenAI 直连切换口（`OPENAI_API_KEY`）
- **视觉识别 API**：使用 小米 MiMo-v2-omni 模型 `XIAOMI_API_KEY` + `XIAOMI_BASE_URL`

---

## 阶段规划

### 总览

| 阶段    | 名称                    | 开始日期           | 结束日期           | 状态      |
| ------- | ----------------------- | ------------------ | ------------------ | --------- |
| Phase 1 | 项目骨架 & 核心库管理   | 2026-04-28         | 2026-04-28         | ✅ 已完成 |
| Phase 2 | resolve 集成 & 完善 CLI | 2026-04-28         | 2026-04-28         | ✅ 已完成 |
| Phase 3 | 语义检索（CLIP）        | [待定: 2026-05-DD] | [待定: 2026-05-DD] | 待开始    |

---

### Phase 1 — 项目骨架 & 核心库管理

**目标**：`vault init` 可用，`vault generate` 能调 API 生成图片入库，`vault list` 能展示库内资产。

#### 任务

- [x] **初始化项目结构**  
       `uv init image-vault`，建立目录结构，配置 `pyproject.toml`（dependencies: click, pyyaml, fal-client, pillow, rich, anthropic）。采用标准 Click 应用布局：`vault/cli.py`（根 group）+ `vault/commands/` 子命令 + `vault/core/`（业务逻辑）。

- [x] **实现 `vault init`**  
       交互式询问 vault 目录，默认值为 `~/Pictures/image-vault`，用户可直接回车采用默认或输入自定义路径：

  ```
  $ vault init

  Welcome to image-vault 🖼

  Vault directory (default: ~/Pictures/image-vault): _
  ```

  确认后创建目录结构（`$VAULT_DIR/images/`）并初始化 SQLite 数据库（`$VAULT_DIR/vault.db`，建表）。打印 shell 配置片段：

  ```
  ✓ Created ~/Pictures/image-vault/images/
  ✓ Initialized ~/Pictures/image-vault/vault.db

  Add this to your fish config (~/.config/fish/conf.d/vault.fish):

    set -x VAULT_DIR ~/Pictures/image-vault

  Reload with: source ~/.config/fish/conf.d/vault.fish
  ```

  若 `$VAULT_DIR` 已设置则跳过询问，直接使用环境变量值（支持幂等重复执行）。  
  使用 `click.prompt()` 实现交互，`pathlib.Path.expanduser()` 处理 `~` 展开。

- [x] **实现 `vault clean`（安全清理）**  
       提供与 `init` 互补的清理命令，删除数据库相关文件（`vault.db` / `vault.db-wal` / `vault.db-shm` / `vault.db-journal`），保留 `images/` 目录及其中资产文件，避免误删重要图片。

- [x] **设计 SQLite 数据库结构**  
       实现 `vault/core/db.py`，负责 SQLite 连接管理、DDL 建表、FTS5 虚拟表。核心表结构：

  ```sql
  CREATE TABLE images (
    id          TEXT PRIMARY KEY,          -- img_abc123
    file        TEXT NOT NULL,             -- 绝对路径
    source      TEXT NOT NULL,             -- generated | imported
    prompt      TEXT NOT NULL DEFAULT '',
    prompt_hash TEXT NOT NULL DEFAULT '',
    file_hash   TEXT NOT NULL DEFAULT '',  -- 文件内容 MD5，用于 import 去重
    model       TEXT,                      -- gpt-image-2 | null
    width       INTEGER,
    height      INTEGER,
    created_at  TEXT NOT NULL,
    used_count  INTEGER NOT NULL DEFAULT 0
  );

  CREATE TABLE tags (
    image_id    TEXT NOT NULL REFERENCES images(id) ON DELETE CASCADE,
    tag         TEXT NOT NULL,
    source      TEXT NOT NULL DEFAULT 'manual'  -- manual | auto
  );

  -- FTS5 全文搜索，覆盖 prompt + auto_description + tags
  -- tokenizer 由运行环境决定：优先 simple（加载 libsimple 扩展），不可用时回退 unicode61
  CREATE VIRTUAL TABLE images_fts USING fts5(
    id UNINDEXED,
    prompt,
    auto_description,
    tags_text,           -- 所有 tag 拼接为空格分隔字符串
    content='images',
              tokenize='simple | unicode61'
  );
  ```

提供函数：`get_db(vault_dir)` / `init_db(vault_dir)` / `load_extension(conn)` / `find_by_prompt_hash(db, hash)` / `find_by_file_hash(db, hash)` / `insert_image(db, record)` / `add_tags(db, image_id, tags, source)`。

- [x] **接入 SQLite FTS5 全文搜索扩展**  
       `init_db()` 初始化时尝试加载 libsimple 扩展并自动选择 tokenizer（`simple` 优先，失败回退 `unicode61`）；`get_db()` 连接阶段同样尝试加载扩展，保证查询侧 tokenizer 行为一致。

- [x] **实现 auto_description 字段存储**  
       `images` 表新增 `auto_description TEXT` 列（`vault import` 写入，`vault generate` 为空）。FTS5 虚拟表同步索引此字段，支持全文搜索。

- [x] **实现 `vault generate <prompt>`**  
       调用 `fal_client.subscribe("fal-ai/gpt-image-2", arguments={...})`，下载图片到 `$VAULT_DIR/images/`，生成 `img_{8位随机hex}` ID，写入 SQLite。支持选项：`--size 1792x1024`（默认）、`--model gpt-image-2`（预留切换口）、`--tag 商务,会议室`、`--json`。prompt_hash 用 `hashlib.md5(prompt.encode()).hexdigest()[:8]`，写入前先 `find_by_prompt_hash` 检查去重。

- [x] **实现 `vault list`**  
       Rich 表格输出：ID、缩略 prompt（前 30 字）、尺寸、model、创建日期、使用次数。支持 `--tag <tag>` 过滤、`--limit 20`、`--json`。

- [x] **实现 `vault stats`**  
       输出：总图片数、总文件大小、各 model 分布、最近生成时间。

- [x] **编写单元测试**  
       使用 `pytest` + `tmp_path` fixture，覆盖：`find_by_prompt_hash` 命中/未命中、`insert_image` 写入后可读取、`generate` mock fal_client 后正确入库、`add_tags` 写入后可按 tag 查询。

**依赖：**

- 前置：`FAL_KEY` 可用（fal.ai 账号充值完成）
- 后置：Phase 2 依赖本阶段的 `db.py` 核心模块

**验收标准：**

- [x] `vault init` 执行后 `$VAULT_DIR/vault.db` 存在，`images` / `tags` / `images_fts` 表已建立
- [x] `vault generate "一张商务会议室照片"` 执行后图片文件落盘，`images` 表新增一条记录
- [x] 重复执行相同 prompt，DB 不重复写入（prompt_hash 精确命中）
- [x] `vault list` 输出 Rich 表格，`--json` 输出合法 JSON
- [x] `pytest` 全部通过

---

### Phase 2 — resolve 集成 & 完善 CLI

**目标**：`vault resolve` 可处理 ppt-engine YAML，将所有 placeholder 替换为本地图片路径，输出 resolved YAML，与 `ppt-engine` 完成端到端联调。

YAML 文件中 placeholder 字段示例：

```yaml
slides:
  - type: rich-content
    title: '商务会议'
    subtitle: '团队围绕大屏讨论数据'
    blocks:
      - type: image
        placeholder: '一张商务会议室照片，8人围坐，现代化设计，数据分析场景'
        aspectRatio: '16:9'
        w: 4.8
```

#### 任务

- [x] **实现 YAML placeholder 扫描器**  
       递归遍历 YAML 结构，提取所有包含 `placeholder` 字段的图片槽位，返回 `(yaml_path, placeholder_text)` 列表。需覆盖的字段路径：
  - `slides[*].heroImage.placeholder`
  - `slides[*].backgroundImage.placeholder`
  - `slides[*].image.placeholder`
  - `slides[*].items[*].image.placeholder`
    实现为纯函数，独立于 CLI，方便测试。

- [x] **实现 `vault resolve <yaml>`**  
       对每个 placeholder：先 `find_by_hash` 精确查询，命中则复用；未命中则调用 generate 逻辑生成并入库。将原 YAML 中的 `placeholder` 节点替换为 `path: <本地绝对路径>`，保留其他字段（`fit`、`placeholderLabel` 等）不变。支持选项：`-o <output.yaml>`（默认在原文件名加 `.resolved` 后缀）、`--dry-run`（只打印将要生成的 prompt，不实际调用 API）、`--json`（输出处理摘要）。

- [x] **实现 `vault search <query>`**  
       Phase 2 利用 SQLite FTS5 做全文搜索，检索 `prompt`、`auto_description`、`tags_text` 三个字段，generated 和 imported 图片均可命中。输出匹配图片列表，支持 `--json`。为 Phase 3 CLIP 检索预留接口，搜索模块抽象为 `core/search.py`，后续在 FTS5 之上叠加向量召回即可。

- [x] **实现 `vault show <id>`**  
       显示单张图片的完整元数据（Rich 面板），包含 `used_in` 列表。

- [x] **实现视觉识别核心模块 `core/vision.py`**  
       调用 小米 MiMo-v2-omni 模型，对单张图片输出结构化 JSON：

  ```python
  # 返回结构
  {
    "description": "一间现代化会议室，8人围坐...",
    "tags": ["会议室", "商务", "团队", "数据"],
    "aspect": "横版",
    "dominant_colors": ["深蓝", "白色"]
  }
  ```

  prompt 固定为中文，要求模型只返回 JSON，不含 markdown 代码块。图片以 base64 编码传入（支持 jpg/png/webp）。实现为纯函数 `describe_image(image_path) -> dict`，独立于 CLI。

- [x] **实现 `vault import <path>`**  
       支持单文件和文件夹两种输入：
  - 单文件：复制图片到 `$VAULT_DIR/images/`，调用 `describe_image()` 获取描述和标签，写入 SQLite
  - 文件夹：递归扫描 jpg/png/webp 文件，逐一处理（支持 `--recursive`）

  支持选项：`--tag 商务,人物`（手动追加标签，写入 `tags` 表 source=manual）、`--dry-run`（只打印将处理的文件列表，不调用 API）、`--skip-existing`（跳过已按 `file_hash` 入库的图片）、`--json`（输出处理摘要）。  
  文件去重用文件内容 MD5 hash（`file_hash` 字段），写入前先 `find_by_file_hash` 检查。

- [x] **在 resolve 中记录 used_count**  
       每次 resolve 复用图片时，对应 `images.used_count` +1，方便 `vault stats` 统计复用率。

- [ ] **end-to-end 联调** _(待办)_  
       取一份真实 ppt-engine `content/demo-1.yaml`（含 placeholder），执行完整流程：

  ```bash
  vault resolve content/demo-1.yaml -o content/demo-1.resolved.yaml
  bun run.js content/demo-1.resolved.yaml --open
  ```

  确认 resolved YAML 中 path 字段正确，pptx 图片渲染无报错。

- [x] **补充集成测试**  
       覆盖 `resolve` 命令的：全命中（无 API 调用）、全未命中（全部生成）、部分命中场景。mock fal_client。

- [ ] **完善 README.md** _(待办)_  
       快速上手、命令参考、环境变量表、与 ppt-engine 集成示例、数据模型说明。

**依赖：**

- 前置：Phase 1 全部验收通过
- 后置：Phase 3 语义检索在 `core/search.py` 接口上叠加

**验收标准：**

- [ ] `vault resolve content/demo.yaml` 处理含 3 个 placeholder 的 YAML，耗时 < 60s（含 API 调用） _(待 end-to-end 联调)_
- [ ] 第二次执行相同 YAML，全部命中本地库，无 API 调用，耗时 < 1s _(待 end-to-end 联调)_
- [ ] resolved YAML 可被 `bun run.js` 直接渲染为合法 pptx，图片正常显示 _(待 end-to-end 联调)_
- [x] `--dry-run` 不触发任何 API 调用，仅打印 prompt 列表
- [x] `vault import ./assets/meeting.jpg` 执行后图片入库，`auto_description` 和 `auto_tags` 非空
- [x] `vault import ./assets/photos/ --recursive` 批量处理文件夹，重复文件（相同 file_hash）自动跳过
- [x] `vault search "会议室"` 能同时命中 generated 和 imported 的图片
- [x] `pytest` 全部通过（含集成测试，41 个测试全绿）

---

### Phase 3 — 语义检索（CLIP）

**目标**：图片积累到 50 张以上后，引入 CLIP 向量化，支持语义相似度检索，进一步提升复用率。

#### 任务

- [ ] **选型与集成 CLIP**  
       优先使用 `transformers` 本地跑 `openai/clip-vit-base-patch32`（macOS arm64 可用）；或 fal.ai 托管 CLIP API。对库内所有图片批量生成向量，存入 SQLite `images` 表新增的 `embedding BLOB` 列（numpy array 序列化为 bytes）。

- [ ] **实现语义搜索**  
       替换 `core/search.py` 的子串搜索实现，改为：文字 query → CLIP 文本向量 → 余弦相似度排序 → Top-K 结果。相似度阈值设为 0.85（可配置）。

- [ ] **在 resolve 中启用语义复用**  
       `find_by_hash` 未命中后，追加语义搜索；相似度 > 阈值则复用，否则生成新图。

**依赖：**

- 前置：Phase 2 全部验收通过；库内图片 ≥ 50 张

**验收标准：**

- [ ] `vault search "商务会议"` 能召回 prompt 为"团队围绕大屏讨论数据"的图片（语义相关但字面不同）
- [ ] resolve 时语义复用率相比纯精确匹配提升可观察到

---

## 风险登记

| #   | 风险描述                                                                | 概率 | 影响 | 缓解措施                                                                                                    |
| --- | ----------------------------------------------------------------------- | ---- | ---- | ----------------------------------------------------------------------------------------------------------- |
| R1  | fal.ai `gpt-image-2` 端点限流，批量 resolve 多个 placeholder 时触发 429 | 中   | 中   | 请求间加 `time.sleep(1)`，失败自动 retry 3 次（指数退避）                                                   |
| R2  | fal.ai 定价变动导致成本超预期                                           | 低   | 中   | `--dry-run` 先预览 prompt 数量，`vault stats` 跟踪累计生成次数（DB 记录）                                   |
| R3  | ppt-engine YAML 结构升级，新增图片槽位字段，scanner 漏扫                | 中   | 低   | scanner 独立为纯函数 + 单测，ppt-engine 升级时同步更新字段列表                                              |
| R4  | macOS arm64 上 CLIP 模型加载慢（首次 >30s），影响 Phase 3 体验          | 中   | 低   | Phase 3 向量化做成后台批处理命令 `vault embed`，不阻塞 resolve 主流程                                       |
| R5  | MiMo-v2-omni 对图片的中文标签描述不稳定，auto_tags 质量参差             | 中   | 低   | prompt 中给出标签示例和格式约束；`vault import` 支持 `--tag` 手动覆盖；后续可重新识别 `vault reimport <id>` |
| R6  | 批量 import 大文件夹时 API 限流（MiMo-v2-omni 并发限制）                | 中   | 中   | 串行处理，请求间 `time.sleep(0.5)`；失败单张记录错误继续处理，最后汇总失败列表                              |

---

## 技术决策记录

### 存储：SQLite

**背景**：需要存储图片元数据并支持查询（按 hash、按 tag、全文搜索）。  
**选项：**

- 方案 A：`index.json` — 零依赖，人类可读；查询需全量加载，图片积累后性能下降
- 方案 B：SQLite — 查询能力强，支持 FTS5 全文检索；Python 标准库内置，零额外依赖

**决策**：选方案 B（SQLite）  
**原因**：FTS5 支持 `prompt` + `auto_description` + `tags` 联合全文搜索，Phase 2 即可获得远强于子串匹配的搜索质量；图片积累后查询性能稳定，无需后期迁移。  
**影响**：`vault/core/db.py` 管理连接、DDL、FTS5 虚拟表及 triggers；`$VAULT_DIR/vault.db` 为唯一数据文件，图片文件仍存文件系统。

### 视觉识别模型：MiMo-v2-omni vs GPT-4o Vision vs fal.ai

**背景**：需要对导入图片自动生成中文描述和标签，用于后续检索和复用匹配。  
**选项：**

- 方案 A：MiMo-v2-omni（`XIAOMI_API_KEY` + `XIAOMI_BASE_URL`）— 描述质量高，中文友好，与 placeholder 文字风格匹配度最高
- 方案 B：GPT-4o Vision — 质量相近；需要额外 `OPENAI_API_KEY`，与生成 API key 分离
- 方案 C：fal.ai 托管视觉模型 — 统一 key，但中文描述质量相对弱

**决策**：选方案 A（MiMo-v2-omni）  
**原因**：中文描述和标签的准确性直接影响后续 `search` 和 Phase 3 语义检索的命中率；MiMo-v2-omni 中文理解能力最强；`XIAOMI_API_KEY` 对开发者来说通常已有。  
**影响**：新增 `XIAOMI_API_KEY` 和 `XIAOMI_BASE_URL` 环境变量依赖；`core/vision.py` 抽象接口，预留后续切换其他模型。

### 图像生成 API：fal.ai vs OpenAI 直连

**背景**：gpt-image-2 可通过 fal.ai 或 OpenAI 官方 API 调用。  
**选项：**

- 方案 A：fal.ai — 已有账号充值，SDK 成熟，统一管理多模型
- 方案 B：OpenAI 直连 — 官方 GA（2026-05 初），无中间层

**决策**：默认 fal.ai，代码预留 `--provider openai` 切换口  
**原因**：fal.ai 现已可用无需等待；统一 `FAL_KEY` 管理；未来可扩展 FLUX 等其他模型。  
**影响**：`core/generate.py` 抽象为 `generate_image(prompt, provider)` 接口。

---

## 目录结构

```
image-vault/
  vault/
    cli.py                  # 根 Click group，注册所有子命令
    core/
      db.py                 # SQLite 连接、DDL、FTS5 虚拟表、find/insert 函数
      generate.py           # 调用 fal-client，抽象 provider 接口
      vision.py             # 小米 MiMo-v2-omni 识别，describe_image() 纯函数
      scanner.py            # 扫描 YAML placeholder 字段
      search.py             # 搜索接口（Phase 2 FTS5，Phase 3 叠加 CLIP）
    commands/
      init_cmd.py           # vault init / vault clean / vault stats
      generate_cmd.py       # vault generate
      import_cmd.py         # vault import（单文件 / 文件夹）
      list_cmd.py           # vault list / vault show
      resolve_cmd.py        # vault resolve
      search_cmd.py         # vault search
  tests/
    conftest.py             # tmp_vault_dir fixture，含 init_db
    test_db.py              # find_by_prompt_hash / insert_image / add_tags
    test_scanner.py
    test_generate.py        # mock fal_client
    test_vision.py          # mock anthropic client
    test_import.py          # mock vision.py + 真实图片 fixture
    test_resolve.py         # mock fal_client + 真实 YAML fixture
  pyproject.toml
  README.md
  PLAN.md
```

---

## 环境变量

| 变量               | 默认值                                            | 说明                                                              |
| ------------------ | ------------------------------------------------- | ----------------------------------------------------------------- |
| `VAULT_DIR`        | `~/Pictures/image-vault`（`vault init` 交互设置） | 库根目录（vault.db + images/）                                    |
| `FAL_KEY`          | _(必填)_                                          | fal.ai API Key，用于图片生成                                      |
| `VAULT_SIMPLE_EXT` | _(可选)_                                          | SQLite libsimple 扩展路径（不含后缀），用于 FTS5 simple tokenizer |
| `XIAOMI_API_KEY`   | _(必填，import 命令)_                             | 小米 MiMo-v2-omni API Key，用于图片识别打标                       |
| `XIAOMI_BASE_URL`  | _(必填，import 命令)_                             | 小米 MiMo-v2-omni API Base URL，用于图片识别打标                  |
| `OPENAI_API_KEY`   | _(可选)_                                          | OpenAI 直连备用（`--provider openai`）                            |

---

## 验收标准汇总

### 功能验收

- [x] `vault init` → `vault generate` → `vault list` 完整流程可用
- [x] `vault clean` 仅清理 DB 文件，保留 `images/` 目录与资产
- [x] `vault import <file>` 单张图片入库，`auto_description` 和 `auto_tags` 非空且为中文
- [x] `vault import <folder> --recursive` 批量入库，重复文件自动跳过
- [x] `vault resolve` 处理 ppt-engine YAML，输出 resolved YAML（逻辑已实现，end-to-end 联调待做）
- [x] 相同 prompt 第二次不触发 API 调用
- [x] `vault search` 可同时检索 generated 和 imported 图片
- [x] `--json` 在所有命令上输出合法 JSON

### 性能验收

- [ ] 含 5 个 placeholder 的 YAML，全部未命中时 resolve 完成 < 120s _(待 end-to-end 联调)_
- [ ] 全部命中本地库时 resolve 完成 < 1s _(待 end-to-end 联调)_

### 上线前检查

- [x] `pytest` 全部通过（52 个测试）
- [ ] `ruff check` 无报错
- [ ] README.md 包含快速上手、命令参考
- [x] `FAL_KEY` 未设置时报错友好（not `KeyError`，而是明确提示）

---

## 变更日志

| 日期       | 变更内容                                                                                              | 变更人 |
| ---------- | ----------------------------------------------------------------------------------------------------- | ------ |
| 2026-04-28 | 初稿创建                                                                                              | -      |
| 2026-04-28 | Phase 2 新增视觉识别导入能力（vault import + core/vision.py）                                         | -      |
| 2026-04-28 | vault init 改为交互式询问目录，默认值改为 ~/Pictures/image-vault                                      | -      |
| 2026-04-28 | 存储由 index.json 改为 SQLite（vault.db）                                                             | -      |
| 2026-04-28 | Phase 1 完成：init/generate/list/show/stats 命令 + db.py 核心模块 + 15 个单元测试全绿                 | -      |
| 2026-04-28 | Phase 2 完成：resolve/search/import 命令 + scanner.py/search.py/vision.py + 26 个测试全绿（共 41 个） | -      |
| 2026-04-29 | 新增安全清理命令 `vault clean`，仅清理 DB 文件并保留 `images/` 资产                                   | -      |
| 2026-04-29 | 测试用例扩充并全绿（共 52 个）                                                                        | -      |
| 2026-04-29 | SQLite 接入 FTS5 tokenizer 扩展加载（libsimple），并在扩展不可用时自动回退 `unicode61`                | -      |
