# 黑金道家视频工厂

`daoist-video-factory` 是一套可由 AI Agent 安装和执行的开源 Skill，用于制作 30–60 秒、默认五镜头、16:9 的黑金国风治愈系短视频。它保留原创文案、人工审核、成本护栏、中断恢复、本地合成、完整 QA 和标准交付包。

## 安装

把本仓库 URL 交给支持 GitHub Skill 安装的 AI Agent，并说：

```text
请安装这个仓库中的 skills/daoist-video-factory Skill。
```

也可将 `skills/daoist-video-factory/` 整个复制到 Agent 的 Skill 目录。安装 Python 依赖，并确认本机可调用 `ffmpeg` 和 `ffprobe`：

```bash
python3 -m pip install -r scripts/requirements.txt
ffmpeg -version
ffprobe -version
```

## 从初始化到交付

以 Skill 目录为当前目录，用以下顺序建立用户项目：

```bash
python3 scripts/init_project.py --project-dir <PROJECT> --account-name <NAME> --seal-text <TEXT>
```

编辑 `<PROJECT>/config.yaml`，填写账号简介、供应商、预算、音色、BGM、字体和免责声明。密钥只放在 `<PROJECT>/.env.local` 或进程环境，不写入 config、manifest、日志或对话。多米视频等未提供公开固定端点的适配器，首次使用前须按用户自己的控制台/API 文档填写空配置；不得猜测私有端点或能力。

新建一期并查看状态：

```bash
python3 scripts/episode.py new --project-dir <PROJECT> --title <TITLE>
python3 scripts/episode.py status --manifest <MANIFEST>
```

在 Agent 展示完整文案后，用户明确批准，再记录审核并按状态机推进：

```bash
python3 scripts/episode.py approve --manifest <MANIFEST> --gate script_review --actor <USER> --note <NOTE>
python3 scripts/episode.py advance --manifest <MANIFEST> --target storyboard_review --actor <USER> --note <NOTE>
```

Agent 完成五镜头分镜和提示词后，让用户审核 `storyboard_review`。

> **付费确认：** 以下生成命令的每一次执行都必须先向用户展示供应商、模型、数量、规格、预计费用和输出，并在当前对话获得针对本次调用的清晰批准。不得将费用未知当作零元。

生成并逐张审核分镜图：

```bash
python3 scripts/generate.py image --manifest <MANIFEST> --purpose shot --shot shot-01 --prompt-file <PROMPT> --estimated-cost <COST>
```

完成五镜并批准 `images_review` 后，单次生成人声、做 ASR：

```bash
python3 scripts/generate.py speech --manifest <MANIFEST> --text-file <SCRIPT> --estimated-cost <COST>
python3 scripts/generate.py asr --manifest <MANIFEST> --audio <AUDIO> --estimated-cost <COST>
python3 scripts/build_subtitles.py --manifest <MANIFEST> --asr-json <ASR_JSON> --output subtitles/subtitles.ass
```

审核 `voice_review` 后，每镜单独生成和单独审核：

```bash
python3 scripts/generate.py video --manifest <MANIFEST> --shot shot-01 --image <IMAGE> --prompt-file <PROMPT> --estimated-cost <COST>
```

所有镜头批准后，本地合成并运行 QA：

```bash
python3 scripts/compose_video.py --manifest <MANIFEST> --output video/final/draft.mp4
python3 scripts/qa_video.py --manifest <MANIFEST> --video <VIDEO> --report qa/report.json
```

QA 必须包含 ffprobe 规格、分镜开头定格检测、视觉/OCR 证据、旁白时长和 BGM 抽查。任一项缺失都是 `passed=false`，QA 脚本不会自动推进状态。

> **付费确认：** 封面是新的付费节点。先展示两张封面的模型、规格和预计费用，获得当前明确批准，再记录 `cover_generation`。

```bash
python3 scripts/generate.py image --manifest <MANIFEST> --purpose cover --aspect-ratio 3:4 --prompt-file <COVER_PROMPT> --estimated-cost <COST>
python3 scripts/generate.py image --manifest <MANIFEST> --purpose cover --aspect-ratio 4:3 --prompt-file <COVER_PROMPT> --estimated-cost <COST>
python3 scripts/generate.py vision --manifest <MANIFEST> --image <COVER> --question-file <OCR_QUESTION> --estimated-cost <COST>
```

两张封面都通过 OCR 和人工审核后，一起展示成片、QA 报告、封面和发布信息，获得 `final_review` 批准，再打包：

```bash
python3 scripts/package_delivery.py build --manifest <MANIFEST> --delivery-root <DELIVERY_ROOT>
python3 scripts/package_delivery.py cleanup-list --manifest <MANIFEST>
```

标准交付目录包含 `视频.mp4`、`封面-3x4.png`、`封面-4x3.png` 和 `发布信息.md`。`cleanup-list` 只读列出临时、失败和被取代文件，不删除。

## 边界

- 第一版不自动登录或发布到任何平台。
- 第一版不自动删除文件；交付包、manifest 和 approved 资产永远不出现在清理候选中。
- 失败不自动重试，不擅自切换供应商、模型、分辨率、声音或 BGM。
- 未得到视觉/OCR 工具结果时，不猜测图像已通过。

## 许可证

[MIT License](LICENSE)
