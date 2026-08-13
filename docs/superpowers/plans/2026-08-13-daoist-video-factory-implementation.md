# 黑金道家视频工厂 Skill Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建一个可由 AI Agent 安装、由用户自带供应商 API、通过人工审核节点制作黑金道家治愈系短视频的开源 Skill 初版。

**Architecture:** GitHub 仓库与可安装 Skill 分层；`SKILL.md` 负责触发、流程和资源导航，Python 脚本负责配置、状态机、供应商适配、合成、QA 和交付。每期生产状态写入 `manifest.yaml`，外部 API 通过能力声明与统一协议接入，所有付费调用均受状态和预算护栏约束。

**Tech Stack:** Markdown、Python 3.10+、PyYAML、Requests、ffmpeg、ffprobe、Pillow、ASS 字幕、MIT License。

## Global Constraints

- 仓库名和 Skill 名均为 `daoist-video-factory`，展示名为「黑金道家视频工厂」。
- 默认制作 30 至 60 秒、5 镜头、16:9 的黑金道家治愈系短视频。
- 固定原创文案、黑金视觉、人工审核、成本护栏、成片 QA 和交付结构；供应商、模型、品牌、声音和 BGM 可配置。
- 第一版内置多米和百炼参考适配器，并提供自定义供应商模板。
- 第一版不自动登录或发布到抖音、视频号等平台。
- 任何付费调用前必须检查审核状态、供应商能力和预算；失败不得自动重试。
- 禁止公开密钥、voice ID、克隆样本、商业音乐、既有账号品牌资产、对标原始素材、真实任务记录和本机绝对路径。
- approved 资产、manifest 和最终交付包不得被自动删除。
- 用户已明确当前阶段不测试：不创建 `tests/`，不运行真实 API、付费冒烟、功能测试或跨环境验证；初版不得宣称已经验证可用。
- 当前阶段允许的检查仅限文件审阅、`git diff --check` 和提交范围核对。

---

## Planned File Map

```text
daoist-video-factory/
├── README.md                              # 用户定位、安装、配置和使用入口
├── LICENSE                                # MIT License
├── .gitignore                             # 密钥、缓存、生产物和系统文件隔离
├── skills/daoist-video-factory/
│   ├── SKILL.md                           # Agent 触发与主流程
│   ├── agents/openai.yaml                 # UI 展示元数据
│   ├── references/
│   │   ├── workflow.md                    # 首次初始化与每期状态机
│   │   ├── writing-style.md               # 原创文案结构
│   │   ├── visual-style.md                # 黑金视觉与封面规范
│   │   ├── providers.md                   # 适配器配置和能力模型
│   │   ├── qa-and-delivery.md             # 成片 QA 与交付结构
│   │   └── safety.md                      # 密钥、成本、版权和清理边界
│   ├── assets/project-template/
│   │   ├── config.yaml                    # 用户项目配置模板
│   │   ├── .env.example                   # 环境变量名模板
│   │   ├── manifest.template.yaml         # 每期状态模板
│   │   ├── prompts/
│   │   │   ├── image-style.txt            # 黑金生图公共前缀
│   │   │   └── cover-style.txt            # 封面公共前缀
│   │   └── templates/publish-info.md       # 发布信息模板
│   └── scripts/
│       ├── requirements.txt                # Python 依赖
│       ├── init_project.py                 # 创建用户生产项目
│       ├── episode.py                      # 新建、查看、审核和推进一期生产
│       ├── generate.py                     # 受护栏控制的供应商调用入口
│       ├── build_subtitles.py              # ASR 时间戳转 ASS 字幕
│       ├── compose_video.py                # ffmpeg 成片合成
│       ├── qa_video.py                     # 成片规格与定格检查
│       ├── package_delivery.py             # 生成标准交付目录
│       └── daoist_factory/
│           ├── __init__.py
│           ├── config.py                   # 配置读取与脱敏
│           ├── models.py                   # 共享数据类型
│           ├── manifest.py                 # 状态机与原子写入
│           ├── guards.py                   # 审核、能力和预算护栏
│           └── providers/
│               ├── __init__.py             # 注册表
│               ├── base.py                 # 统一协议与能力声明
│               ├── duomi_image.py          # 多米生图
│               ├── duomi_video.py          # 多米图生视频
│               ├── dashscope_image.py      # 百炼生图
│               ├── dashscope_video.py      # 万相图生视频
│               ├── dashscope_speech.py     # CosyVoice TTS
│               ├── dashscope_asr.py        # 百炼 ASR
│               ├── dashscope_vision.py     # Qwen-VL OCR/视觉理解
│               └── custom.py               # 自定义 HTTP 适配模板
└── examples/
    ├── neutral-config.yaml                 # 无品牌、无密钥示例
    └── first-request.md                    # 首次调用示例
```

---

### Task 1: 建立仓库基础与 Skill 骨架

**Files:**
- Create: `README.md`
- Create: `LICENSE`
- Create: `.gitignore`
- Create: `skills/daoist-video-factory/SKILL.md`
- Create: `skills/daoist-video-factory/agents/openai.yaml`
- Create directories: `skills/daoist-video-factory/scripts/`, `skills/daoist-video-factory/references/`, `skills/daoist-video-factory/assets/`

**Interfaces:**
- Consumes: 已确认设计稿 `docs/superpowers/specs/2026-08-13-daoist-video-factory-design.md`。
- Produces: 可被后续任务填充的标准 Skill 目录，以及仓库级安装入口。

- [ ] **Step 1: 使用官方初始化脚本创建 Skill 目录**

运行：

```bash
python3 "${CODEX_HOME:-$HOME/.codex}/skills/.system/skill-creator/scripts/init_skill.py" \
  daoist-video-factory \
  --path skills \
  --resources scripts,references,assets \
  --interface 'display_name=黑金道家视频工厂' \
  --interface 'short_description=制作可审核的黑金道家治愈系短视频' \
  --interface 'default_prompt=用黑金道家视频工厂为我创建一期原创视频，并在每个付费节点前等待确认。'
```

初始化产生的示例占位内容在 Task 2 中全部替换，不保留未使用的示例文件。

- [ ] **Step 2: 创建 `.gitignore`**

写入以下规则：

```gitignore
.DS_Store
__pycache__/
*.py[cod]
.venv/
venv/
.env
.env.*
!.env.example
state/
productions/
output/
dist/
*.log
*.mp3
*.wav
*.m4a
*.mp4
*.mov
```

- [ ] **Step 3: 创建 MIT License**

使用标准 MIT License 全文，版权行固定为：

```text
Copyright (c) 2026 Jiangxuan
```

- [ ] **Step 4: 创建 README 初始结构**

README 依次包含：项目定位、核心能力、非目标、安装方式、首次配置、每期流程、供应商支持、安全边界、未验证声明和许可证。安装示例同时提供自然语言方式与手动复制方式：

```text
请安装 GitHub 仓库中的 skills/daoist-video-factory Skill。
```

```bash
cp -R skills/daoist-video-factory "${CODEX_HOME:-$HOME/.codex}/skills/"
```

README 明确写出：当前版本未完成跨环境或真实 API 验证，使用付费服务前由用户自行确认价格与供应商条款。

- [ ] **Step 5: 只提交仓库基础文件**

```bash
git add README.md LICENSE .gitignore skills/daoist-video-factory
git diff --cached --check
git commit -m "chore: scaffold daoist video factory skill"
```

---

### Task 2: 编写 Skill 主指令与按需参考文档

**Files:**
- Modify: `skills/daoist-video-factory/SKILL.md`
- Modify: `skills/daoist-video-factory/agents/openai.yaml`
- Create: `skills/daoist-video-factory/references/workflow.md`
- Create: `skills/daoist-video-factory/references/writing-style.md`
- Create: `skills/daoist-video-factory/references/visual-style.md`
- Create: `skills/daoist-video-factory/references/providers.md`
- Create: `skills/daoist-video-factory/references/qa-and-delivery.md`
- Create: `skills/daoist-video-factory/references/safety.md`

**Interfaces:**
- Consumes: Task 1 的 Skill 骨架。
- Produces: Agent 可触发、可导航、不会一次加载全部细节的操作说明。

- [ ] **Step 1: 写入 SKILL.md 元数据**

YAML frontmatter 只保留：

```yaml
---
name: daoist-video-factory
description: 制作黑金道家治愈系短视频的完整工作流。用于用户希望创建或继续一个道家、国风治愈、人生感悟、识人处世类短视频项目，并需要完成原创选题、口播文案、五镜头分镜、生图、配音、图生视频、成片合成、质量检查与发布包交付时。支持用户自带多米、百炼或自定义供应商 API，并在所有付费节点前强制等待人工确认。
---
```

- [ ] **Step 2: 写入 SKILL.md 主流程**

正文使用祈使句，控制在 500 行以内，包含以下固定顺序：

1. 判断是新项目、继续项目还是状态检查。
2. 新项目先读取 `references/workflow.md`、`references/providers.md` 和 `references/safety.md`。
3. 创作文案时读取 `references/writing-style.md`。
4. 分镜、封面和视觉审核时读取 `references/visual-style.md`。
5. 合成、QA 和交付时读取 `references/qa-and-delivery.md`。
6. 每次执行前读取 config 与 manifest。
7. 付费生成前展示预计费用并等待确认。
8. 失败不自动重试，审核失败只返回对应阶段。
9. 不自动发布，不删除受保护资产。

- [ ] **Step 3: 编写工作流与状态机参考**

`workflow.md` 定义首次初始化、每期目录、八个状态及允许转换：

```text
initialized -> research_optional -> script_review -> storyboard_review
-> images_review -> voice_review -> videos_review -> final_review
-> delivery_ready
```

同时写明跳过对标研究时允许 `initialized -> script_review`，但任何付费阶段均不能跳过其上游人工确认。

- [ ] **Step 4: 编写文案与视觉参考**

`writing-style.md` 固定原创结构、语言边界、30 至 60 秒长度和五镜头语义分配；`visual-style.md` 固定黑底、金色发光线描、高反差人物、圆月、东方留白、16:9 源图、字幕安全区和中性封面布局。

禁止写入既有账号的原文、品牌名、声音或素材指纹。

- [ ] **Step 5: 编写供应商、QA 和安全参考**

`providers.md` 说明选择、能力声明和自定义适配器接口；`qa-and-delivery.md` 说明 ffprobe、定格检测、OCR、音频与交付目录；`safety.md` 说明密钥脱敏、预算、版权、失败不重试和清理边界。

- [ ] **Step 6: 对齐 openai.yaml**

确保内容为：

```yaml
interface:
  display_name: 黑金道家视频工厂
  short_description: 制作可审核的黑金道家治愈系短视频
  default_prompt: 用黑金道家视频工厂为我创建一期原创视频，并在每个付费节点前等待确认。
```

保留初始化脚本生成且符合当前 Codex schema 的其他必需结构，不增加用户未提供的品牌色或图标。

- [ ] **Step 7: 提交指令文档**

```bash
git add skills/daoist-video-factory/SKILL.md skills/daoist-video-factory/agents/openai.yaml skills/daoist-video-factory/references
git diff --cached --check
git commit -m "docs: define daoist video production workflow"
```

---

### Task 3: 创建中性用户项目模板

**Files:**
- Create: `skills/daoist-video-factory/assets/project-template/config.yaml`
- Create: `skills/daoist-video-factory/assets/project-template/.env.example`
- Create: `skills/daoist-video-factory/assets/project-template/manifest.template.yaml`
- Create: `skills/daoist-video-factory/assets/project-template/prompts/image-style.txt`
- Create: `skills/daoist-video-factory/assets/project-template/prompts/cover-style.txt`
- Create: `skills/daoist-video-factory/assets/project-template/templates/publish-info.md`
- Create: `examples/neutral-config.yaml`
- Create: `examples/first-request.md`

**Interfaces:**
- Consumes: Task 2 的工作流、风格和供应商配置规范。
- Produces: `init_project.py` 可复制的无品牌、无密钥项目模板。

- [ ] **Step 1: 定义 config.yaml schema**

使用以下顶层字段并写入安全默认值：

```yaml
project:
  name: ""
  output_dir: output
brand:
  account_name: ""
  seal_text: ""
  intro: ""
video:
  aspect_ratio: "16:9"
  resolution: "720P"
  duration_seconds: 40
  shot_count: 5
audio:
  voice_id: ""
  bgm_path: ""
  bgm_volume: 0.18
budget:
  currency: CNY
  per_episode: 10.0
providers:
  image: duomi-image
  video: duomi-video
  speech: dashscope-speech
  asr: dashscope-asr
  vision: dashscope-vision
```

供应商的 `base_url`、模型和能力参数放在同一文件的 `provider_settings` 下；密钥只通过环境变量名引用。

- [ ] **Step 2: 创建环境变量示例**

`.env.example` 只包含空值变量：

```dotenv
DUOMI_API_KEY=
DASHSCOPE_API_KEY=
CUSTOM_IMAGE_API_KEY=
CUSTOM_VIDEO_API_KEY=
```

- [ ] **Step 3: 定义 manifest 模板**

固定字段为：`schema_version`、`episode`、`stage`、`approvals`、`providers`、`budget`、`tasks`、`assets`、`qa`、`delivery` 和 `history`。初始 `stage` 为 `initialized`，所有审核值为 `pending`，任务与资产列表为空。创建新一期时把 config 的 `budget.per_episode` 复制为 manifest 的 `budget.limit`，并将 `budget.spent` 初始化为 `0.0`。

- [ ] **Step 4: 创建风格与发布模板**

两份 Prompt 文件只写通用黑金方法，不出现真实账号名；`publish-info.md` 使用明确字段：账号名、账号简介、封面词、短标题、描述、话题。

- [ ] **Step 5: 创建无品牌示例**

`neutral-config.yaml` 使用示例账号名「松月集」，不包含真实 API、voice ID 或音乐路径；`first-request.md` 给出新建项目、继续项目和查看状态三种自然语言请求。

- [ ] **Step 6: 提交模板与示例**

```bash
git add skills/daoist-video-factory/assets examples
git diff --cached --check
git commit -m "feat: add neutral daoist project template"
```

---

### Task 4: 实现配置、模型与 Manifest 状态机

**Files:**
- Create: `skills/daoist-video-factory/scripts/requirements.txt`
- Create: `skills/daoist-video-factory/scripts/daoist_factory/__init__.py`
- Create: `skills/daoist-video-factory/scripts/daoist_factory/models.py`
- Create: `skills/daoist-video-factory/scripts/daoist_factory/config.py`
- Create: `skills/daoist-video-factory/scripts/daoist_factory/manifest.py`

**Interfaces:**
- Consumes: Task 3 的 config 与 manifest schema。
- Produces: `load_config(path) -> ProjectConfig`、`load_manifest(path) -> Manifest`、`save_manifest(path, manifest) -> None`、`transition(manifest, target, actor, note) -> Manifest`。

- [ ] **Step 1: 固定 Python 依赖**

`requirements.txt` 写入：

```text
PyYAML>=6.0,<7
requests>=2.31,<3
Pillow>=10,<12
```

- [ ] **Step 2: 定义共享数据类型**

在 `models.py` 定义：

```python
class Stage(str, Enum):
    INITIALIZED = "initialized"
    RESEARCH_OPTIONAL = "research_optional"
    SCRIPT_REVIEW = "script_review"
    STORYBOARD_REVIEW = "storyboard_review"
    IMAGES_REVIEW = "images_review"
    VOICE_REVIEW = "voice_review"
    VIDEOS_REVIEW = "videos_review"
    FINAL_REVIEW = "final_review"
    DELIVERY_READY = "delivery_ready"

@dataclass(frozen=True)
class ProjectConfig:
    root: Path
    raw: dict[str, Any]

@dataclass
class Manifest:
    raw: dict[str, Any]

@dataclass(frozen=True)
class TaskRecord:
    provider: str
    kind: str
    task_id: str | None
    status: str
    estimated_cost: float | None
    actual_cost: float | None
    outputs: tuple[str, ...]
    error: str | None
```

- [ ] **Step 3: 实现配置读取与脱敏**

在 `config.py` 实现：

```python
def load_config(path: Path) -> ProjectConfig:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("config.yaml 顶层必须是映射")
    return ProjectConfig(root=path.parent.resolve(), raw=raw)

def require_fields(config: ProjectConfig, dotted_names: Sequence[str]) -> None:
    for dotted_name in dotted_names:
        value: Any = config.raw
        for part in dotted_name.split("."):
            if not isinstance(value, dict) or part not in value:
                raise ValueError(f"缺少配置字段: {dotted_name}")
            value = value[part]

def masked_environment(names: Sequence[str]) -> dict[str, str]:
    return {
        name: "configured" if os.environ.get(name, "").strip() else "missing"
        for name in names
    }
```

`masked_environment` 只能返回 `missing` 或 `configured`，不得返回环境变量值。

- [ ] **Step 4: 实现允许的状态转换**

在 `manifest.py` 固定：

```python
ALLOWED_TRANSITIONS = {
    Stage.INITIALIZED: {Stage.RESEARCH_OPTIONAL, Stage.SCRIPT_REVIEW},
    Stage.RESEARCH_OPTIONAL: {Stage.SCRIPT_REVIEW},
    Stage.SCRIPT_REVIEW: {Stage.STORYBOARD_REVIEW},
    Stage.STORYBOARD_REVIEW: {Stage.IMAGES_REVIEW},
    Stage.IMAGES_REVIEW: {Stage.VOICE_REVIEW},
    Stage.VOICE_REVIEW: {Stage.VIDEOS_REVIEW},
    Stage.VIDEOS_REVIEW: {Stage.FINAL_REVIEW},
    Stage.FINAL_REVIEW: {Stage.DELIVERY_READY},
    Stage.DELIVERY_READY: set(),
}
```

`transition()` 检查目标状态、写入 actor/note/timestamp 历史，并返回更新后的 manifest；不允许倒退或跨级。

- [ ] **Step 5: 实现原子写入和任务记录**

`save_manifest()` 先写同目录临时文件，再用 `Path.replace()` 原子替换。增加：

```python
def append_task(manifest: Manifest, task: TaskRecord) -> Manifest:
    manifest.raw.setdefault("tasks", []).append(asdict(task))
    return manifest

def mark_approval(manifest: Manifest, gate: str, actor: str, note: str) -> Manifest:
    manifest.raw.setdefault("approvals", {})[gate] = {
        "status": "approved",
        "actor": actor,
        "note": note,
        "at": datetime.now(timezone.utc).isoformat(),
    }
    return manifest
```

审核必须记录时间、actor 和 note；不得只写布尔值。

- [ ] **Step 6: 提交核心状态模块**

```bash
git add skills/daoist-video-factory/scripts/requirements.txt skills/daoist-video-factory/scripts/daoist_factory
git diff --cached --check
git commit -m "feat: add configuration and manifest state model"
```

---

### Task 5: 实现供应商协议、能力声明与护栏

**Files:**
- Create: `skills/daoist-video-factory/scripts/daoist_factory/providers/__init__.py`
- Create: `skills/daoist-video-factory/scripts/daoist_factory/providers/base.py`
- Create: `skills/daoist-video-factory/scripts/daoist_factory/providers/custom.py`
- Create: `skills/daoist-video-factory/scripts/daoist_factory/guards.py`

**Interfaces:**
- Consumes: Task 4 的 `ProjectConfig`、`Manifest` 和 `TaskRecord`。
- Produces: `ImageProvider`、`VideoProvider`、`SpeechProvider`、`AsrProvider`、`VisionProvider` 协议；`get_provider(name, config)`；`assert_generation_allowed(manifest, gate, capabilities, request, estimated_cost)`。

- [ ] **Step 1: 定义能力和请求结果类型**

在 `providers/base.py` 定义：

```python
@dataclass(frozen=True)
class CapabilitySet:
    kinds: frozenset[str]
    aspect_ratios: frozenset[str]
    resolutions: frozenset[str]
    max_duration_seconds: int | None
    supports_reference_image: bool
    asynchronous: bool
    returns_task_id: bool
    returns_cost: bool
    may_watermark: bool
    required_env: tuple[str, ...]

@dataclass(frozen=True)
class GenerationResult:
    task_id: str | None
    status: str
    output_paths: tuple[Path, ...]
    estimated_cost: float | None
    actual_cost: float | None
    response_summary: dict[str, Any]
```

分别定义 `ImageRequest`、`VideoRequest`、`SpeechRequest`、`AsrRequest` 和 `VisionRequest`，所有输出路径必须是调用方传入项目根目录下的解析路径。

- [ ] **Step 2: 定义供应商协议**

每种协议均暴露 `name`、`capabilities()` 和单一执行方法，例如：

```python
class ImageProvider(Protocol):
    name: str
    def capabilities(self) -> CapabilitySet:
        raise NotImplementedError
    def generate(self, request: ImageRequest) -> GenerationResult:
        raise NotImplementedError
```

其他四种协议沿用相同结构，方法名分别为 `generate`、`synthesize`、`transcribe` 和 `inspect`。

- [ ] **Step 3: 实现注册表**

`providers/__init__.py` 使用显式映射：

```python
PROVIDER_FACTORIES = {
    "duomi-image": DuomiImageProvider,
    "duomi-video": DuomiVideoProvider,
    "dashscope-image": DashScopeImageProvider,
    "dashscope-video": DashScopeVideoProvider,
    "dashscope-speech": DashScopeSpeechProvider,
    "dashscope-asr": DashScopeAsrProvider,
    "dashscope-vision": DashScopeVisionProvider,
    "custom": CustomHttpProvider,
}
```

各实现文件在 Task 6 和 Task 7 创建后再启用对应 import；Task 5 先使用惰性模块路径字符串，避免不存在文件导致导入失败。

- [ ] **Step 4: 实现三层护栏**

在 `guards.py` 实现：

```python
def assert_gate_approved(manifest: Manifest, gate: str) -> None:
    approval = manifest.raw.get("approvals", {}).get(gate, {})
    if approval.get("status") != "approved":
        raise GuardError(f"审核节点尚未批准: {gate}")

def assert_capability(capabilities: CapabilitySet, request: object) -> None:
    ratio = getattr(request, "aspect_ratio", None)
    resolution = getattr(request, "resolution", None)
    duration = getattr(request, "duration_seconds", None)
    if ratio and ratio not in capabilities.aspect_ratios:
        raise GuardError(f"供应商不支持画幅: {ratio}")
    if resolution and resolution not in capabilities.resolutions:
        raise GuardError(f"供应商不支持分辨率: {resolution}")
    if duration and capabilities.max_duration_seconds is not None:
        if duration > capabilities.max_duration_seconds:
            raise GuardError(f"单次时长超过上限: {duration}")

def assert_budget(manifest: Manifest, estimated_cost: float | None) -> None:
    if estimated_cost is None:
        raise GuardError("费用未知，必须由用户单独确认")
    budget = float(manifest.raw["budget"]["limit"])
    spent = float(manifest.raw["budget"].get("spent", 0))
    if spent + estimated_cost > budget:
        raise GuardError("预计费用超过本期预算")

def assert_generation_allowed(
    manifest: Manifest,
    gate: str,
    capabilities: CapabilitySet,
    request: object,
    estimated_cost: float | None,
) -> None:
    assert_gate_approved(manifest, gate)
    assert_capability(capabilities, request)
    assert_budget(manifest, estimated_cost)
```

任一检查失败均抛出可读异常并在外层 CLI 中转成非零退出码；不得自动降级模型、降低分辨率或重试。

- [ ] **Step 5: 创建自定义 HTTP 适配模板**

`custom.py` 从 config 读取 `base_url`、`submit_path`、`status_path`、认证头环境变量名和 JSON 字段映射。只允许 HTTPS；响应摘要必须删除认证头、输入密钥和原始二进制数据。

- [ ] **Step 6: 提交协议与护栏**

```bash
git add skills/daoist-video-factory/scripts/daoist_factory/providers skills/daoist-video-factory/scripts/daoist_factory/guards.py
git diff --cached --check
git commit -m "feat: add provider contracts and generation guards"
```

---

### Task 6: 实现多米生图与图生视频适配器

**Files:**
- Create: `skills/daoist-video-factory/scripts/daoist_factory/providers/duomi_image.py`
- Create: `skills/daoist-video-factory/scripts/daoist_factory/providers/duomi_video.py`
- Modify: `skills/daoist-video-factory/scripts/daoist_factory/providers/__init__.py`
- Modify: `skills/daoist-video-factory/assets/project-template/config.yaml`
- Modify: `skills/daoist-video-factory/references/providers.md`

**Interfaces:**
- Consumes: Task 5 的 `ImageProvider`、`VideoProvider`、`CapabilitySet` 和 `GenerationResult`。
- Produces: `DuomiImageProvider.generate(ImageRequest)`、`DuomiVideoProvider.generate(VideoRequest)`。

- [ ] **Step 1: 实现共享的安全 HTTP 行为**

两个适配器均从 `DUOMI_API_KEY` 读取密钥，在内存中构造认证头；日志和 `response_summary` 不得包含 header 或 key。请求必须设置连接与读取超时，非 2xx 响应转为单次失败，不重试。

- [ ] **Step 2: 实现多米生图**

默认提交地址为 `https://duomiapi.com/v1/images/generations`，任务查询地址模板为 `https://duomiapi.com/v1/tasks/{task_id}`。请求映射使用 config 中的 `model`、`size`、`n` 和 prompt；下载结果写入 `ImageRequest.output_dir`。

能力声明至少包含：`kinds={"image"}`、`aspect_ratios={"16:9","9:16","3:4","4:3"}`、`asynchronous=True`、`returns_task_id=True`、`required_env=("DUOMI_API_KEY",)`。

- [ ] **Step 3: 实现多米图生视频**

由于多米视频产品的提交路径和响应字段可能随用户套餐不同，默认 model 固定为 `grok-video-1.5`，但 `base_url`、`submit_path`、`status_path` 和字段映射必须由 `provider_settings.duomi_video` 配置提供。默认能力固定为 `16:9`、`720P`、5 秒镜头、异步任务；配置不得把未验证分辨率冒充为支持能力。

- [ ] **Step 4: 更新模板与供应商文档**

config 为多米生图写入已知默认地址；多米视频保留明确的用户配置字段并在 README 标注：首次使用前按用户自己的多米控制台/API 文档填写，Skill 不携带任何私有端点或凭证。

- [ ] **Step 5: 启用注册表条目并提交**

```bash
git add skills/daoist-video-factory/scripts/daoist_factory/providers/duomi_image.py skills/daoist-video-factory/scripts/daoist_factory/providers/duomi_video.py skills/daoist-video-factory/scripts/daoist_factory/providers/__init__.py skills/daoist-video-factory/assets/project-template/config.yaml skills/daoist-video-factory/references/providers.md
git diff --cached --check
git commit -m "feat: add duomi generation adapters"
```

---

### Task 7: 实现百炼图像、视频、语音、ASR 与视觉适配器

**Files:**
- Create: `skills/daoist-video-factory/scripts/daoist_factory/providers/dashscope_image.py`
- Create: `skills/daoist-video-factory/scripts/daoist_factory/providers/dashscope_video.py`
- Create: `skills/daoist-video-factory/scripts/daoist_factory/providers/dashscope_speech.py`
- Create: `skills/daoist-video-factory/scripts/daoist_factory/providers/dashscope_asr.py`
- Create: `skills/daoist-video-factory/scripts/daoist_factory/providers/dashscope_vision.py`
- Modify: `skills/daoist-video-factory/scripts/daoist_factory/providers/__init__.py`
- Modify: `skills/daoist-video-factory/assets/project-template/config.yaml`
- Modify: `skills/daoist-video-factory/references/providers.md`

**Interfaces:**
- Consumes: Task 5 的五类协议与 Task 4 的任务记录模型。
- Produces: 以 `DASHSCOPE_API_KEY` 鉴权的百炼参考适配器。

- [ ] **Step 1: 固定百炼公共行为**

所有适配器只从 `DASHSCOPE_API_KEY` 读取密钥；API region、base URL、model、超时和轮询间隔都从 config 读取。响应摘要只保留 request id、task id、status、usage、model 和错误码等非敏感字段。

- [ ] **Step 2: 实现图像与万相视频适配器**

`dashscope_image.py` 将文生图请求映射到配置指定的百炼模型；`dashscope_video.py` 支持本地图片上传或供应商可访问 URL，并将任务提交、状态轮询和下载归一化为 `GenerationResult`。

视频能力声明按 config 精确列出 480P、720P 或 1080P，不得根据模型名称猜测支持范围。

- [ ] **Step 3: 实现 CosyVoice TTS 与 ASR**

`dashscope_speech.py` 接收 text、voice_id、rate、pitch、volume 和 output_path；voice_id 必须来自用户 config。`dashscope_asr.py` 接收本地音频并输出 UTF-8 JSON，字段至少包含全文、分句和可用时间戳。

- [ ] **Step 4: 实现 Qwen-VL 视觉检查**

`dashscope_vision.py` 接收本地图片和检查问题，使用配置指定的 Qwen-VL 模型返回结构化文字结果。OCR 场景要求返回 `expected_text`、`observed_text` 和 `matches`；不得在未获得工具结果时猜测图片内容。

- [ ] **Step 5: 更新配置、文档和注册表**

为每个适配器写出环境变量名、模型、base URL、支持能力和费用未知时的处理规则。费用未知必须显示为 `unknown` 并要求用户确认，不能按零成本放行。

- [ ] **Step 6: 提交百炼适配器**

```bash
git add skills/daoist-video-factory/scripts/daoist_factory/providers/dashscope_*.py skills/daoist-video-factory/scripts/daoist_factory/providers/__init__.py skills/daoist-video-factory/assets/project-template/config.yaml skills/daoist-video-factory/references/providers.md
git diff --cached --check
git commit -m "feat: add dashscope media adapters"
```

---

### Task 8: 实现项目初始化、状态查看与审核命令

**Files:**
- Create: `skills/daoist-video-factory/scripts/init_project.py`
- Create: `skills/daoist-video-factory/scripts/episode.py`
- Create: `skills/daoist-video-factory/scripts/generate.py`
- Modify: `skills/daoist-video-factory/references/workflow.md`
- Modify: `skills/daoist-video-factory/SKILL.md`

**Interfaces:**
- Consumes: Tasks 3–7 的模板、状态机、注册表和护栏。
- Produces: Agent 可调用的 `init_project.py`、`episode.py` 和 `generate.py` CLI。

- [ ] **Step 1: 实现项目初始化 CLI**

接口固定为：

```bash
python3 scripts/init_project.py --project-dir PATH --account-name NAME --seal-text TEXT
```

脚本解析目标为绝对路径，拒绝 `/`、用户主目录和 Skill 安装目录；目标已存在且非空时停止。复制项目模板后，只写入账号名与印章，不创建 `.env.local` 密钥内容。

- [ ] **Step 2: 实现 episode CLI**

提供四个子命令：

```bash
python3 scripts/episode.py new --project-dir PATH --title TITLE
python3 scripts/episode.py status --manifest PATH
python3 scripts/episode.py approve --manifest PATH --gate GATE --actor USER --note NOTE
python3 scripts/episode.py advance --manifest PATH --target STAGE --actor USER --note NOTE
```

`status` 默认只输出阶段、审核、预算、任务状态和文件路径，不打印环境变量。`approve` 只改变指定审核点，`advance` 必须通过状态转换规则。

- [ ] **Step 3: 实现受保护的生成 CLI**

提供：

```bash
python3 scripts/generate.py image --manifest PATH --purpose shot --shot SHOT --prompt-file FILE
python3 scripts/generate.py image --manifest PATH --purpose cover --aspect-ratio 3:4 --prompt-file FILE
python3 scripts/generate.py image --manifest PATH --purpose cover --aspect-ratio 4:3 --prompt-file FILE
python3 scripts/generate.py video --manifest PATH --shot SHOT --image FILE --prompt-file FILE
python3 scripts/generate.py speech --manifest PATH --text-file FILE
python3 scripts/generate.py asr --manifest PATH --audio FILE
python3 scripts/generate.py vision --manifest PATH --image FILE --question-file FILE
```

每个命令先读取 manifest、选择 provider、计算或显示预计费用、调用 `assert_generation_allowed()`，执行一次供应商调用，再立即原子记录任务。命令本身不实现循环重试。

- [ ] **Step 4: 同步 Skill 和工作流文档**

在 SKILL 中明确 Agent 调用 CLI 前必须先把计划和预计费用展示给用户；只有当前对话中获得清晰批准后才执行。将 CLI 示例写入 `workflow.md`，不写密钥值。

- [ ] **Step 5: 提交生产控制 CLI**

```bash
git add skills/daoist-video-factory/scripts/init_project.py skills/daoist-video-factory/scripts/episode.py skills/daoist-video-factory/scripts/generate.py skills/daoist-video-factory/references/workflow.md skills/daoist-video-factory/SKILL.md
git diff --cached --check
git commit -m "feat: add project and episode control commands"
```

---

### Task 9: 实现字幕、成片合成与本地 QA

**Files:**
- Create: `skills/daoist-video-factory/scripts/build_subtitles.py`
- Create: `skills/daoist-video-factory/scripts/compose_video.py`
- Create: `skills/daoist-video-factory/scripts/qa_video.py`
- Modify: `skills/daoist-video-factory/references/qa-and-delivery.md`
- Modify: `skills/daoist-video-factory/SKILL.md`

**Interfaces:**
- Consumes: 已批准镜头、旁白、字幕、BGM、config 和 manifest。
- Produces: 草稿成片和 `qa/report.json`；只有 QA 通过后才允许进入 `final_review`。

- [ ] **Step 1: 实现 ASR 时间戳到 ASS 字幕转换**

`build_subtitles.py` 接收：

```bash
python3 scripts/build_subtitles.py --manifest PATH --asr-json FILE --output subtitles.ass
```

脚本读取分句或逐字时间戳，生成 UTF-8 ASS；默认字幕位于画面下方但高于平台操作区，允许 config 指定字体路径、字号、描边色、主色和关键词强调色。无时间戳时停止，不用平均分配伪造时间轴。

- [ ] **Step 2: 实现合成参数读取与输入校验**

`compose_video.py` 接收：

```bash
python3 scripts/compose_video.py --manifest PATH --output FILE
```

脚本确认所有视频镜头已批准、旁白存在、BGM 路径属于项目目录或用户明确配置路径、输出不覆盖 approved 文件。缺失输入时停止。

- [ ] **Step 3: 实现 ffmpeg 合成**

按镜头顺序拼接，叠加 ASS 字幕、用户印章与免责声明，混合旁白和 BGM。静帧补时使用 zoompan 的 `on` 计数：

```text
z='min(1.0+0.004*on,1.25)'
```

禁止在 `-loop 1` 静帧流上依赖 `zoom` 变量累加。合成命令以参数数组传给 `subprocess.run()`，不得使用 `shell=True`。

- [ ] **Step 4: 实现 ffprobe 规格检查**

`qa_video.py` 接收：

```bash
python3 scripts/qa_video.py --manifest PATH --video FILE --report qa/report.json
```

解析 ffprobe JSON，记录 width、height、duration、fps、bitrate、video codec、audio codec 和音轨数量；将计划规格与实际规格逐项比较。

- [ ] **Step 5: 实现分镜开头定格检测**

根据 manifest 的镜头时间点，在每个镜头开头抽取间隔 0.5 秒的两帧，用 Pillow `ImageChops.difference()` 计算平均绝对差。对标记为推近或运镜的段落使用默认门槛 `>= 5`，每镜结果写入报告。

- [ ] **Step 6: 汇总人工与自动 QA**

报告字段固定为：`spec`、`freeze_detection`、`ocr`、`narration_duration`、`bgm`、`passed`。OCR 结果由已配置视觉适配器写入；任一必需项缺失或失败时 `passed=false`，不得自动推进状态。

- [ ] **Step 7: 更新文档并提交**

```bash
git add skills/daoist-video-factory/scripts/build_subtitles.py skills/daoist-video-factory/scripts/compose_video.py skills/daoist-video-factory/scripts/qa_video.py skills/daoist-video-factory/references/qa-and-delivery.md skills/daoist-video-factory/SKILL.md
git diff --cached --check
git commit -m "feat: add video composition and qa commands"
```

---

### Task 10: 实现交付包、清理清单与公开说明

**Files:**
- Create: `skills/daoist-video-factory/scripts/package_delivery.py`
- Modify: `skills/daoist-video-factory/references/qa-and-delivery.md`
- Modify: `skills/daoist-video-factory/references/safety.md`
- Modify: `skills/daoist-video-factory/SKILL.md`
- Modify: `README.md`
- Modify: `examples/first-request.md`

**Interfaces:**
- Consumes: `final_review` 已批准 manifest、成片、封面和发布信息。
- Produces: `00N-标题/视频.mp4`、两种封面和 `发布信息.md`；只读清理候选清单。

- [ ] **Step 1: 实现标准交付命令**

CLI：

```bash
python3 scripts/package_delivery.py build --manifest PATH --delivery-root PATH
```

命令检查 final review 已批准、QA `passed=true`，并确认 manifest 中 3:4 与 4:3 两张封面都已通过 OCR 和人工审核。随后创建编号目录，复制而非移动最终资产，并拒绝覆盖非空交付目录。

- [ ] **Step 2: 生成发布信息**

根据模板输出账号名、简介、封面词、短标题、描述和 3 至 5 个话题。字段缺失时停止，不用空字符串生成正式包。

- [ ] **Step 3: 实现只读清理候选清单**

CLI：

```bash
python3 scripts/package_delivery.py cleanup-list --manifest PATH
```

只列出临时、失败和被取代文件及其大小，不执行删除。输出必须排除 approved、manifest、交付目录和其解析后的父子路径。

- [ ] **Step 4: 完成 README 使用路径**

README 给出从安装、初始化、配置、创建一期、审核、生成、合成、QA 到交付的完整命令顺序。每个付费命令前插入醒目的人工确认说明；明确第一版不自动发布、不自动删除、不保证跨环境可用。

- [ ] **Step 5: 完成示例对话**

`first-request.md` 展示 Agent 如何询问账号名、供应商、预算、声音和 BGM，如何在每个付费节点暂停，以及如何从 manifest 恢复。示例不包含真实密钥、真实品牌、商业音乐或 voice ID。

- [ ] **Step 6: 提交交付能力**

```bash
git add skills/daoist-video-factory/scripts/package_delivery.py skills/daoist-video-factory/references/qa-and-delivery.md skills/daoist-video-factory/references/safety.md skills/daoist-video-factory/SKILL.md README.md examples/first-request.md
git diff --cached --check
git commit -m "feat: add delivery packaging workflow"
```

---

### Task 11: 当前阶段收尾与未验证标记

**Files:**
- Modify: `README.md`
- Modify: `skills/daoist-video-factory/SKILL.md`
- Create: `docs/release-readiness.md`

**Interfaces:**
- Consumes: Tasks 1–10 的全部产物。
- Produces: 明确标记为未测试初版的本地开源仓库，不推送 GitHub。

- [ ] **Step 1: 做提交范围审阅**

只查看 `git status --short`、`git log --oneline` 和 staged diff。确认 `.DS_Store`、`.env.local`、媒体文件、state、productions 和私有路径没有进入提交；不运行功能测试或 API 调用。

- [ ] **Step 2: 写入发布准备清单**

`docs/release-readiness.md` 明确记录当前未执行的验证项：Skill 官方校验、密钥扫描、绝对路径扫描、单元测试、mock 全流程、真实多米/百炼冒烟、全新 Agent 安装、跨环境验证和成片视觉验收。该文件只描述事实，不把任何项目标记为通过。

- [ ] **Step 3: 确认未验证声明一致**

README 与 SKILL 都使用一致表述：

```text
当前版本为未验证初版。尚未完成真实 API、跨环境与完整生产流程测试；在调用付费服务前，请核对供应商文档、价格、能力和授权条款。
```

- [ ] **Step 4: 提交收尾文档**

```bash
git add README.md skills/daoist-video-factory/SKILL.md docs/release-readiness.md
git diff --cached --check
git commit -m "docs: mark initial release validation status"
```

- [ ] **Step 5: 停在本地仓库**

不创建 GitHub 远端、不推送、不发布 release。向用户汇报本地提交、未跟踪文件和所有未验证项，等待用户决定何时进入测试与公开发布阶段。
