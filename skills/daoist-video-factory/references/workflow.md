# 工作流与状态机

## 首次初始化

收集并写入用户项目：

- 项目名、账号名、账号简介和印章文字。
- 生图、图生视频、TTS、ASR 与视觉供应商。
- 画幅、分辨率、目标时长和默认五镜头。
- 音色、语速、音调、音量、BGM 路径与混音音量。
- 单期预算和交付根目录。

密钥只保存在用户项目 `.env.local`。不要把密钥写进 config、manifest、日志或对话。

## 用户项目结构

```text
project/
├── config.yaml
├── .env.local
├── episodes/
│   └── 001-title/
│       ├── manifest.yaml
│       ├── script/
│       ├── prompts/
│       ├── images/generated/
│       ├── images/approved/
│       ├── audio/
│       ├── video/shots/
│       ├── video/final/
│       ├── qa/
│       └── export/
└── delivery/
```

## 状态机

```text
initialized
  -> research_optional
  -> script_review
  -> storyboard_review
  -> images_review
  -> voice_review
  -> videos_review
  -> final_review
  -> delivery_ready
```

允许跳过可选研究：`initialized -> script_review`。

不允许倒退、跨级或直接修改 stage。任何付费阶段都必须保留其上游审核批准，不能因跳过可选研究而跳过人工确认。被否决时保留当前 stage，记录原因和下一步动作。需要重做某一镜时，通过资产状态区分版本，不回滚全局状态。

## 审核节点

| 阶段 | 必须看到的内容 | 批准后允许 |
|---|---|---|
| script_review | 主题、完整口播、预计时长 | 写正式分镜 |
| storyboard_review | 五镜头表、图片与运动提示词 | 付费生图 |
| images_review | 五宫格、规格与视觉检查 | TTS |
| voice_review | 完整试听、时长 | 图生视频 |
| videos_review | 每镜视频和任务费用 | 合成、QA 与封面付费确认 |
| final_review | 成片、QA 报告、两种封面及其 OCR/视觉审核结果、发布信息 | 交付 |

批准记录必须包含 `status`、`actor`、`note` 和 UTC 时间。

封面属于付费生成：在 `videos_review` 已批准、成片 QA 完成后，先展示封面数量、规格和预计费用并获得当前批准，再生成两种封面、完成 OCR 与视觉审核，最后进入 `final_review`。不得以成片批准代替封面付费批准，也不得在 `final_review` 批准前打包。

## 每期目录命名

使用三位编号和安全标题：`001-title`。标题只保留字母、数字、汉字、短横线与下划线，禁止路径分隔符。

## 恢复规则

1. 先读 config 与 manifest。
2. 汇报当前阶段、已批准项、失败项、费用和下一步。
3. 复用 approved 资产和成功任务。
4. 未经确认不继续付费动作。
5. manifest 与文件系统冲突时停止并说明差异。
