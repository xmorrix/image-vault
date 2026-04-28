# image-vault — 执行计划

> **状态**：草稿  
> **创建**：2026-04-28  
> **最后更新**：2026-04-28  
> **计划基准日期**：2026-04-28  
> **负责人**：lesterliu@energytrust-cn.com

---

## 概述

### 目标

构建一个独立的 CLI 工具 `image-vault`，用于管理 AI 生成图片的资产库。核心能力：给定文字描述（prompt），优先从本地库中复用已有图片，未命中时调用 gpt-image-2 API 生成并入库；同时提供 YAML resolve 命令，将 `ppt-engine` YAML 中的 `placeholder` 字段替换为本地图片路径，输出可直接渲染的 resolved YAML。

### 背景

`ppt-engine` 采用 YAML 驱动生成 PPT，支持在 `heroImage`、`backgroundImage`、`content.image`、`cards.items[].image`、`columns.items[].image` 等字段中写 `placeholder` 作为图片占位。当前缺少对这些占位的图片生成与复用管理能力，导致每次生成 PPT 时图片无法复用，成本高且一致性差。`image-vault` 作为独立工具补齐这一能力，通过文件（resolved YAML + 本地图片）与 `ppt-engine` 解耦集成。

### 范围

**包含（Phase 1 & 2）：**
- CLI 工具 `vault`，入口命令：`resolve` / `generate` / `list` / `search` / `stats` / `init`
- 本地图片资产库（文件系统 + `index.json` 元数据）
- 精确匹配复用（prompt hash）
- 调用 fal.ai `fal-ai/gpt-image-2` 生成图片
- 扫描 ppt-engine YAML 的所有 placeholder 字段，输出 resolved YAML
- `--json` 输出支持，方便 agent 调用

**不包含（本次不做）：**
- CLIP 向量化与语义相似度检索（Phase 3，图片积累后再做）
- Web UI / 图片预览界面
- 多用户 / 云端同步
- 视频、音频资产管理

### 关键约束

- **技术栈**：Python + uv（对齐 `pkb` 项目规范）；Click CLI；PyYAML；fal-client
- **CLI 风格**：参考 `pkb`：`--json` 全局输出、子命令分组、友好报错
- **存储**：本地文件系统 + `index.json`（无需数据库，Phase 1 保持零重依赖）
- **接口契约**：与 `ppt-engine` 唯一接口是文件（resolved YAML + 本地图片路径），语言无关
- **API**：优先 fal.ai（`FAL_KEY`），预留 OpenAI 直连切换口（`OPENAI_API_KEY`）

---

## 阶段规划

### 总览

| 阶段 | 名称 | 开始日期 | 结束日期 | 状态 |
|------|------|---------|---------|------|
| Phase 1 | 项目骨架 & 核心库管理 | 2026-04-28 | 2026-05-04 | 待开始 |
| Phase 2 | resolve 集成 & 完善 CLI | 2026-05-05 | 2026-05-11 | 待开始 |
| Phase 3 | 语义检索（CLIP） | [待定: 2026-05-DD] | [待定: 2026-05-DD] | 待开始 |

**Phase 1 + 2 总计**：约 14 天（含调试缓冲）

---

### Phase 1 — 项目骨架 & 核心库管理

**目标**：`vault init` 可用，`vault generate` 能调 API 生成图片入库，`vault list` 能展示库内资产。

#### 任务

- [ ] **初始化项目结构**（估算：2h）  
  `uv init image-vault`，建立目录结构，配置 `pyproject.toml`（dependencies: click, pyyaml, fal-client, pillow, rich）。目录结构参考 `pkb`：`vault/cli.py`（根 group）+ `vault/commands/` 子命令 + `vault/core/`（业务逻辑）。

- [ ] **实现 `vault init`**（估算：2h）  
  创建 `~/.config/image-vault/` 目录，初始化空 `index.json`（结构见下方数据模型）。打印 fish/bash 环境变量配置片段（`VAULT_DIR`、`VAULT_INDEX`、`FAL_KEY` 提示），对齐 `pkb init` 体验。

- [ ] **设计 index.json 数据模型**（估算：1h）  
  ```json
  {
    "version": 1,
    "images": [
      {
        "id": "img_abc123",
        "file": "~/.config/image-vault/images/img_abc123.png",
        "prompt": "团队围绕大屏讨论业务数据的横版照片",
        "prompt_hash": "a3f2c1d9",
        "model": "gpt-image-2",
        "size": "1792x1024",
        "aspect_ratio": "16:9",
        "created_at": "2026-04-28T10:23:00Z",
        "used_in": ["content/q1-review.yaml"],
        "tags": []
      }
    ]
  }
  ```
  实现 `vault/core/index.py`：`load_index()` / `save_index()` / `find_by_hash()` / `add_image()`。

- [ ] **实现 `vault generate <prompt>`**（估算：4h）  
  调用 `fal_client.subscribe("fal-ai/gpt-image-2", arguments={...})`，下载图片到 `$VAULT_DIR/images/`，生成 `img_{8位随机hex}` ID，写入 `index.json`。支持选项：`--size 1792x1024`（默认）、`--model gpt-image-2`（预留切换口）、`--tag 商务,会议室`、`--json`。prompt_hash 用 `hashlib.md5(prompt.encode()).hexdigest()[:8]`。

- [ ] **实现 `vault list`**（估算：2h）  
  Rich 表格输出：ID、缩略 prompt（前 30 字）、尺寸、model、创建日期、使用次数。支持 `--tag <tag>` 过滤、`--limit 20`、`--json`。

- [ ] **实现 `vault stats`**（估算：1h）  
  输出：总图片数、总文件大小、各 model 分布、最近生成时间。

- [ ] **编写单元测试**（估算：3h）  
  使用 `pytest` + `tmp_path` fixture，覆盖：`find_by_hash` 命中/未命中、`add_image` 写入后可读、`generate` mock fal_client 后正确入库。参考 `pkb/tests/conftest.py` 结构。

**依赖：**
- 前置：`FAL_KEY` 可用（fal.ai 账号充值完成）
- 后置：Phase 2 依赖本阶段的 `index.py` 核心模块

**验收标准：**
- [ ] `vault init` 执行后 `~/.config/image-vault/index.json` 存在且合法
- [ ] `vault generate "一张商务会议室照片"` 执行后图片文件落盘，`index.json` 新增一条记录
- [ ] 重复执行相同 prompt，`index.json` 不重复写入（hash 精确命中）
- [ ] `vault list` 输出 Rich 表格，`--json` 输出合法 JSON
- [ ] `pytest` 全部通过

---

### Phase 2 — resolve 集成 & 完善 CLI

**目标**：`vault resolve` 可处理 ppt-engine YAML，将所有 placeholder 替换为本地图片路径，输出 resolved YAML，与 `ppt-engine` 完成端到端联调。

#### 任务

- [ ] **实现 YAML placeholder 扫描器**（估算：3h）  
  递归遍历 YAML 结构，提取所有包含 `placeholder` 字段的图片槽位，返回 `(yaml_path, placeholder_text)` 列表。需覆盖的字段路径：
  - `slides[*].heroImage.placeholder`
  - `slides[*].backgroundImage.placeholder`
  - `slides[*].image.placeholder`
  - `slides[*].items[*].image.placeholder`
  实现为纯函数，独立于 CLI，方便测试。

- [ ] **实现 `vault resolve <yaml>`**（估算：4h）  
  对每个 placeholder：先 `find_by_hash` 精确查询，命中则复用；未命中则调用 generate 逻辑生成并入库。将原 YAML 中的 `placeholder` 节点替换为 `path: <本地绝对路径>`，保留其他字段（`fit`、`placeholderLabel` 等）不变。支持选项：`-o <output.yaml>`（默认在原文件名加 `.resolved` 后缀）、`--dry-run`（只打印将要生成的 prompt，不实际调用 API）、`--json`（输出处理摘要）。

- [ ] **实现 `vault search <query>`**（估算：2h）  
  Phase 2 仅做字符串子串搜索（prompt 字段包含 query）。输出匹配图片列表，支持 `--json`。为 Phase 3 CLIP 检索预留接口，搜索模块抽象为 `core/search.py`，后续替换实现即可。

- [ ] **实现 `vault show <id>`**（估算：1h）  
  显示单张图片的完整元数据（Rich 面板），包含 `used_in` 列表。

- [ ] **end-to-end 联调**（估算：3h）  
  取一份真实 ppt-engine `content/demo-1.yaml`（含 placeholder），执行完整流程：  
  ```bash
  vault resolve content/demo-1.yaml -o content/demo-1.resolved.yaml
  bun run.js content/demo-1.resolved.yaml --open
  ```  
  确认 resolved YAML 中 path 字段正确，pptx 图片渲染无报错。

- [ ] **补充集成测试**（估算：2h）  
  覆盖 `resolve` 命令的：全命中（无 API 调用）、全未命中（全部生成）、部分命中场景。mock fal_client。

- [ ] **完善 README.md**（估算：2h）  
  快速上手、命令参考、环境变量表、与 ppt-engine 集成示例、数据模型说明。

**依赖：**
- 前置：Phase 1 全部验收通过
- 后置：Phase 3 语义检索在 `core/search.py` 接口上扩展

**验收标准：**
- [ ] `vault resolve content/demo.yaml` 处理含 3 个 placeholder 的 YAML，耗时 < 60s（含 API 调用）
- [ ] 第二次执行相同 YAML，全部命中本地库，无 API 调用，耗时 < 1s
- [ ] resolved YAML 可被 `bun run.js` 直接渲染为合法 pptx，图片正常显示
- [ ] `--dry-run` 不触发任何 API 调用，仅打印 prompt 列表
- [ ] `vault search "会议室"` 返回包含该词的图片记录
- [ ] `pytest` 全部通过（含集成测试）

---

### Phase 3 — 语义检索（CLIP）

**目标**：图片积累到 50 张以上后，引入 CLIP 向量化，支持语义相似度检索，进一步提升复用率。

#### 任务

- [ ] **选型与集成 CLIP**（估算：4h）  
  优先使用 `transformers` 本地跑 `openai/clip-vit-base-patch32`（macOS arm64 可用）；或 fal.ai 托管 CLIP API。对库内所有图片批量生成向量，存入 `index.json`（`embedding` 字段）或独立 `embeddings.npy`。

- [ ] **实现语义搜索**（估算：4h）  
  替换 `core/search.py` 的子串搜索实现，改为：文字 query → CLIP 文本向量 → 余弦相似度排序 → Top-K 结果。相似度阈值设为 0.85（可配置）。

- [ ] **在 resolve 中启用语义复用**（估算：2h）  
  `find_by_hash` 未命中后，追加语义搜索；相似度 > 阈值则复用，否则生成新图。

**依赖：**
- 前置：Phase 2 全部验收通过；库内图片 ≥ 50 张

**验收标准：**
- [ ] `vault search "商务会议"` 能召回 prompt 为"团队围绕大屏讨论数据"的图片（语义相关但字面不同）
- [ ] resolve 时语义复用率相比纯精确匹配提升可观察到

---

## 风险登记

| # | 风险描述 | 概率 | 影响 | 缓解措施 |
|---|---------|------|------|---------|
| R1 | fal.ai `gpt-image-2` 端点限流，批量 resolve 多个 placeholder 时触发 429 | 中 | 中 | 请求间加 `time.sleep(1)`，失败自动 retry 3 次（指数退避） |
| R2 | fal.ai 定价变动导致成本超预期 | 低 | 中 | `--dry-run` 先预览 prompt 数量，`vault stats` 跟踪累计费用（记录在 index.json） |
| R3 | ppt-engine YAML 结构升级，新增图片槽位字段，scanner 漏扫 | 中 | 低 | scanner 独立为纯函数 + 单测，ppt-engine 升级时同步更新字段列表 |
| R4 | macOS arm64 上 CLIP 模型加载慢（首次 >30s），影响 Phase 3 体验 | 中 | 低 | Phase 3 向量化做成后台批处理命令 `vault embed`，不阻塞 resolve 主流程 |

---

## 技术决策记录

### 存储：index.json vs SQLite

**背景**：需要存储图片元数据并支持查询（按 hash、按 tag、按日期）。  
**选项：**
- 方案 A：`index.json` — 零依赖，人类可读，易于 git 追踪；查询需全量加载
- 方案 B：SQLite（对齐 pkb）— 查询能力强，支持 FTS5；引入 db 层复杂度

**决策**：Phase 1-2 选方案 A（index.json）  
**原因**：图片库初期规模小（< 500 张），全量加载 JSON 无性能问题；保持零重依赖，快速起步；Phase 3 若性能成为瓶颈再迁移 SQLite。  
**影响**：`core/index.py` 接口需设计为可替换后端（`load/save/find/add`），迁移时只改实现不改调用方。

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
      index.py              # load/save/find_by_hash/add_image
      generate.py           # 调用 fal-client，抽象 provider 接口
      scanner.py            # 扫描 YAML placeholder 字段
      search.py             # 搜索接口（Phase 2 子串，Phase 3 CLIP）
    commands/
      init_cmd.py           # vault init / vault stats
      generate_cmd.py       # vault generate
      list_cmd.py           # vault list / vault show
      resolve_cmd.py        # vault resolve
      search_cmd.py         # vault search
  tests/
    conftest.py             # tmp_vault_dir fixture
    test_index.py
    test_scanner.py
    test_generate.py        # mock fal_client
    test_resolve.py         # mock fal_client + 真实 YAML fixture
  pyproject.toml
  README.md
  PLAN.md
```

---

## 环境变量

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `VAULT_DIR` | `~/.config/image-vault` | 库根目录（图片 + index.json） |
| `VAULT_INDEX` | `$VAULT_DIR/index.json` | 元数据文件路径 |
| `FAL_KEY` | _(必填)_ | fal.ai API Key |
| `OPENAI_API_KEY` | _(可选)_ | OpenAI 直连备用 |

---

## 验收标准汇总

### 功能验收
- [ ] `vault init` → `vault generate` → `vault list` 完整流程可用
- [ ] `vault resolve` 处理 ppt-engine YAML，输出 resolved YAML 可被直接渲染
- [ ] 相同 prompt 第二次不触发 API 调用
- [ ] `--json` 在所有命令上输出合法 JSON

### 性能验收
- [ ] 含 5 个 placeholder 的 YAML，全部未命中时 resolve 完成 < 120s
- [ ] 全部命中本地库时 resolve 完成 < 1s

### 上线前检查
- [ ] `pytest` 全部通过
- [ ] `ruff check` 无报错
- [ ] README.md 包含快速上手、命令参考、与 ppt-engine 集成示例
- [ ] `FAL_KEY` 未设置时报错友好（not `KeyError`，而是明确提示）

---

## 变更日志

| 日期 | 变更内容 | 变更人 |
|------|---------|--------|
| 2026-04-28 | 初稿创建 | - |
