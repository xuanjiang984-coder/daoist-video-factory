# 供应商与能力声明

## 选择原则

工作流不绑定模型厂商。每类能力由 config 中的供应商名选择：

```yaml
providers:
  image: duomi-image
  video: duomi-video
  speech: dashscope-speech
  asr: dashscope-asr
  vision: dashscope-vision
```

第一版包含多米与百炼参考适配器，以及可配置的自定义 HTTPS 适配器。

## 统一能力

适配器必须声明：

- 支持的任务类型。
- 画幅和分辨率。
- 单次最大时长。
- 是否支持参考图。
- 是否异步、是否返回 task ID 和费用。
- 是否可能带水印。
- 必需环境变量名。

调用前比较请求与能力声明。不要根据模型名称猜测能力。

## 多米

- 生图默认使用 `gpt-image-2`，默认提交地址为
  `https://duomiapi.com/v1/images/generations`，任务查询地址为
  `https://duomiapi.com/v1/tasks/{task_id}`。
- 图生视频默认模型为 `grok-video-1.5`，但 Skill 不携带用户套餐的
  私有端点或凭证。首次使用前，按用户自己的多米控制台/API 文档填写
  `base_url`、`submit_path`、`status_path`、`upload_path` 和字段映射。
- 默认把 grok-video-1.5 声明为 16:9、720P、5 秒；用户确认厂商支持其他规格后再修改 config。
- 密钥环境变量：`DUOMI_API_KEY`。
- 请求设置连接/读取超时；非 2xx 响应只记录该次失败，不自动重试。

## 百炼

- 生图、万相视频、CosyVoice、ASR 与 Qwen-VL 分别配置 API 区域、
  base URL、模型、提交/状态/上传路径、超时和轮询间隔。模板中的路径与字段
  映射是可配置参考；在付费调用前必须与用户当前区域和官方文档一致。
- 万相分辨率能力必须按照用户所选模型与区域填写。
- voice ID 只从用户 config 读取，不提供公共默认音色。
- 万相、ASR 和 Qwen-VL 如果接收本地文件，必须配置当前账号可用的
  HTTPS 上传地址；也可为视频适配器直接传入供应商可访问的 HTTPS URL。
- ASR 本地产物固定归一化为 `full_text`、`sentences` 和 `timestamps`
  的 UTF-8 JSON；无文本时按失败处理。
- Qwen-VL 只写入真实工具响应。OCR 请求含 `expected_text` 时，输出
  `expected_text`、`observed_text` 和严格比较的 `matches`；缺失观测文本时不猜测。
- 密钥环境变量：`DASHSCOPE_API_KEY`。

## 自定义供应商

自定义 HTTP 适配器要求：

- 只允许 HTTPS。
- 配置提交地址、状态地址、认证环境变量名和字段映射。
- 响应摘要只保留 request ID、task ID、归一化状态、model、usage 数值和
  错误码；不把认证头、密钥、prompt/输入内容或原始二进制响应写入
  日志、manifest 或 `response_summary`。
- 非 2xx 响应只记录一次失败，不自动重试。
- `supports_reference_image`、`asynchronous`、`returns_task_id`、
  `returns_cost` 和 `may_watermark` 的任一值为 `null` 时拒绝启用。

### 统一适配器契约

所有适配器都接收同一种规范化请求，并返回同一种规范化结果；脚本不得依赖某个供应商的原始字段。

请求至少包含：

```text
operation: image | video | speech | asr | vision
inputs: local paths or HTTPS URLs
spec: model, ratio, resolution, duration, and operation-specific options
budget: currency and estimated-cost limit
```

提交或查询结果至少包含：

```text
state: submitted | running | succeeded | failed | canceled
provider_task_id: opaque provider identifier, when asynchronous
outputs: approved local paths or HTTPS URLs, only when succeeded
cost: estimated amount, actual amount, and currency when known
error: sanitized code and message, only when failed or canceled
```

将供应商的排队、处理中、完成、失败和取消状态映射到上述 `state`。异步请求必须保存其 `provider_task_id`，并只用该标识查询同一供应商的状态。未知状态、缺少必要输出、无效成本字段或未净化的错误均视为失败；不得在供应商边界之外保留或暴露原始响应，只向调用方返回规范化结果。即使结果标记为可重试，工作流也不得自动再次提交。

## 费用规则

- 适配器返回费用时记录实际费用。
- 只能估算时展示估算值。
- 费用未知时显示 `unknown` 并要求用户单独确认。
- 不把未知费用当作零费用。
- 模板对未获得可核对价格的适配器使用 `estimated_cost: unknown`。
  外层护栏在收到 `None` 时必须停止；用户确认并在当期执行计划写明可核对的
  估算后，才能将数值传入生成护栏。

## 执行与失败语义

- 归一化状态只有 `submitted`、`running`、`succeeded`、`failed` 和
  `canceled`。未知状态按 `failed` 处理，不贴上未经证实的成功标签。
- 适配器只提交一次。异步状态查询不是重新提交；达到配置的等待上限后
  保留 `submitted`/`running` 和 task ID，不自动发起新任务。
- 输出 URL 必须为 HTTPS，下载路径必须是请求中已解析且位于项目根目录下的
  路径。
