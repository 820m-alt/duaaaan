# 日常用法

## 网页工作流

启动后打开 Studio，右上角查看显卡、节点与文件。无卡模式可准备模型、编辑镜头、导出 API 请求。生成时请确认 GPU 已开机、对应模型文件已校验。

**切换原生界面**　顶部 ComfyUI 会在新标签页打开原生编辑器，沿用登录会话。若遇到模板引导先关闭，按 W → MAGI-2 Studio → 00-环境自检 → 运行。看到两秒色条后，再选 01–05 生成。通过这个入口无须在公网开启 8188。

1. 在创作台选「文生视频」或「图生视频」。选择下方灵感卡会直接启用首帧。个人图片支持静态 JPEG、PNG、WebP，限 16 MiB、1600 万像素、长边不超过 8192，至少 16×16。服务会校正 EXIF 方向，转为 PNG 并生成随机文件名。
2. 用一个连续镜头描述主体、运动方向、机位、光线，再写节奏和环境音。尽量避免同时要求很多不相关的动作。例如「固定机位，一只红色纸船在街角积水上轻轻摇晃。出租车驶过，金色倒影沿着涟漪拉长。雨声持续，轮胎声由近及远，无配乐。」
3. 「试跑」默认 480×272、8 步，适合检查流程，细节有限。「标准」为 896×512、100 步。「精修」在标准采样后增加 5 步，目标 1920×1088。竖屏会交换宽高。标示为真实像素，1.75 的宽高比与标准 16:9 略有差异。基础帧率 12.5，精修帧率 25。片长按编码器实际输出为准。
4. 在「高级参数」调节引导、反向词与种子数量。单卡串行处理，即使提交多个请求，也会按队列执行。连续种子每次加 1。多条试跑会增加总耗时，界面在批量提交前会列出数量和步数。相同种子有助于复现，不保证不同硬件、后端或步数得到相同画面。
5. 「节点画布」拖动标题移动节点，选中连线按 Delete 或 Backspace 断开，连接同名输入端口，鼠标滚轮缩放。图生需要首帧连线，缺少必要连线时会阻止提交。在「任务记录」中可回看、下载、复用或归档。归档保留磁盘文件。用户上传首帧需另行备份。

## Stream 实验档

Stream 使用独立的 8-NFE 蒸馏节点。基础阶段固定 8 步，双引导归一为 1，默认不执行负向采样。使用 `--seconds 2` 进行首次短片测试。分层模式、分配器上限与注意事项见 [Stream 指南](stream.md)。

## INT8 实验档

使用 [INT8 版](int8.md) 时，`GET /api/status` 的 `models.text`、`models.base`、`models.full` 依次对应文生、图生与含精修的完整下载清单。`ready` 首先表示文生可用。服务还会逐条核对图生的首帧编码器及精修器。下载时 `POST /api/models` 可带 `{"text_only":true,"source":"cn"}` 以节省初次空间。原生请求使用 `/comfy/api/prompt`。

## 命令行

```bash
cd /root/magi2-studio
./studio --help
./studio run --help
./studio status
./studio probe --wait
./studio run --prompt '雪林里的赤狐停步倾听，风吹动树梢，细小落雪声' --steps 8 --seed 42 --wait
./studio run --prompt '杯中茶汤缓慢上升，逆光照亮蒸汽，听得到轻柔水声' --image frontend/public/tea.png --aspect tall --seed 120 --preset standard --wait
./studio run --prompt '雨夜红纸船随波摇晃，雨声由轻变重' --copies 2 --preset draft --seed 20
./studio history
```

每次请求标明真实 `task_id`。下列命令用自己的编号替换 `TASK_ID`。中止只针对指定任务，执行中的 CUDA 操作可能需要一段时间才会退出。

```bash
./studio get TASK_ID
./studio wait TASK_ID
./studio save TASK_ID --save /root/autodl-tmp/my-clip.mp4
./studio cancel TASK_ID
```

只导出工作流，不占用推理卡，可在 portal 模式执行。目标文件已存在时不会覆盖。

```bash
./studio run --prompt '蓝色暮光中的雪林，脚印延伸向远处' --seed 42 --export /root/autodl-tmp/shot.api.json
```

## 三段分镜

在快捷创作台输入一段描述，例如「灯亮。红纸船向前漂。纸船靠岸。环境声：细雨。」点击「三段分镜」→「规则拆分」，预览开场、动作变化、收尾和环境声。规则在 Studio 主机离线运行，不需要安装语言模型。也可直接手填三段。

检查草稿，按需编辑或撤销上一次拆分或改写。点击「应用分镜」才会写回主描述和分镜。直接关闭面板会丢弃未应用的编辑。应用后可先导出工作流，准备好再单独提交生成。

时间范围由目标时长的 0%、30%、70%、100% 自动计算。Studio 将文字转换为节点支持的 global_layer 与 dynamic_layer 格式，参考图继续走独立的首帧输入。时间点是引导，模型可能提前或延后动作。

也可以在 request 内加入以下字段。启用时三段均需填写，每段和环境声各不超过 320 字符。

```json
{"story":{"beats":["茶壶缓慢倾斜，茶汤流出","茶杯中泛起小气泡","壶嘴收回，最后一滴茶汤落下"],"ambience":"细小水声由强转弱，最后只剩室内环境声。"}}
```

### 可选的本机模型改写

如果 Studio 主机已有兼容 OpenAI `/v1/chat/completions` 的本地服务，可在队列空闲时按下例重启。把端口和模型标识换成该服务的实际值。容器部署时，本机指 Studio 容器内的回环地址。只接受数字回环地址 `127.0.0.1` 或 `[::1]` 和指定端口，不支持代理、重定向或 API 密钥。

```bash
./studio stop
STUDIO_DIRECTOR_ENDPOINT=http://127.0.0.1:8080/v1 STUDIO_DIRECTOR_MODEL=Qwen3-8B ./studio start
```

有效配置会显示「本机模型改写」。点击后才发送描述、时长、时间段和是否有首帧的标记，不发送图片。服务应直接返回 JSON，建议在服务侧关闭思考文本输出。超时、服务不可达或结果格式有误时，界面会提示并提供规则草稿。只编辑时可用 `./studio start --portal`。恢复纯规则模式时，在队列空闲后停止 Studio，清除上述两个环境变量并重新启动。

可用 Ollama 的本机 Qwen2.5 1.5B。模型与 Studio 需运行于同一主机。本项目不随附这些文字模型。只有启用本机改写并点击按钮才发送文本。精确标签 `qwen2.5:1.5b` 会发送当前文字及规则拆分的三段草稿、环境声，要求服务支持 JSON Schema，未发送图像。小模型即使符合格式也可能改变主体、文字或对白，应用前请对照原描述。详见 [本机复验](https://github.com/820m-alt/duaaaan/tree/main/evidence/director)。

```bash
STUDIO_DIRECTOR_ENDPOINT=http://127.0.0.1:11434/v1 STUDIO_DIRECTOR_MODEL=qwen2.5:1.5b ./studio start --portal
```

Studio 不会下载或启动语言模型。示例中的 Qwen3-8B 只负责文字草稿。生成视频仍使用原工作流配套的 Qwen3.5-27B 文本编码器及其对应精度版本。显存紧张时可直接使用规则拆分，或先完成改写再释放本机语言模型占用的显存。

### 分镜草稿 API

登录后向 `POST /api/director` 发送下列 JSON。请求体不套 `request`，不接受自定义模型或服务地址。

```json
{"prompt":"灯亮。红纸船向前漂。纸船靠岸。环境声：细雨。","seconds":10,"image":false,"action":"local","language":"auto"}
```

`image` 是布尔值。`language` 支持 `auto`、`zh`、`zh-Hant` 和 `en`。默认 `action=local`，显式选择 `rewrite` 才调用本机服务。`GET /api/status` 的 `director_rewrite` 只说明配置格式有效，不探测服务。改写未配置时返回 409，已有改写进行时返回 429。

响应中 `source` 为 `local` 或 `llm`。查看 `warning` 和 `original` 核对截断或回退情况。确认后可将 `prompt`、`story`、`seconds` 放入生成请求的 `request` 中。图生视频仍需单独上传首帧，并将上传返回的文件名写入生成请求的 `image`。

## HTTP 和鉴权

以下均在实例内部执行，`BASE` 为本机 6006。如果调整了 `PORT`，在启动和使用 CLI 时保持相同的环境变量。请勿把密钥直接写进源码、图片、截图或共享工作流。在多人共享系统上优先用 Python 客户端或 CLI，避免在命令行参数暴露访问码。

```bash
cd /root/magi2-studio
BASE=http://127.0.0.1:6006
KEY=$(./studio key)
curl -fsS "$BASE/healthz"
curl -fsS -H "Authorization: Bearer $KEY" "$BASE/api/status" | python3 -m json.tool
```

预期 `/healthz` 回复 `{"ok":true,"version":"1.0.0"}`。健康端点只表示 API 存活。模型可运行状态看 `ready`，精修另看 `models.full.missing`。基于 Studio 的请求体如下。

```json
{
  "request": {
    "prompt": "一只赤狐在雪松间停步，耳朵轻转。低机位跟拍，松涛与清晰踩雪声。",
    "preset": "draft",
    "aspect": "wide",
    "steps": 8,
    "seed": 42,
    "guidance_video": 5,
    "guidance_audio": 7,
    "encoder": "gpu",
    "seconds": 10
  },
  "copies": 1
}
```

`preset` 可取 draft、standard、refine，`aspect` 可取 wide、tall。采样步数为 1 到 120 的整数，种子不超过 9007199254740991，连续批次不能越界。留空或不传种子时使用随机值。画面和音频引导均为 0 到 15。可选 `negative`，留空沿用节点默认。Pro 的 `seconds` 固定为 10。Lite、Stream、Compact 与 INT8 允许 1 到 10，步长 0.5，短片为实验选项，时长受帧数取整影响。Lite 的量化编码器自动管理显存，忽略 Pro 的 `encoder` 参数。`copies` 只用于任务提交，取 1 到 4。队列最多 12 个活动任务。

### 提交并等待

```bash
EDITION=$(cat edition.txt)
REQUEST_KEY=$(python3 -c 'import uuid;print(uuid.uuid4())')
REPLY=$(curl -fsS "$BASE/api/tasks" -H "Authorization: Bearer $KEY" \
  -H 'Content-Type: application/json' -H "Idempotency-Key: $REQUEST_KEY" \
  --data-binary "@examples/$EDITION/01-text-draft.studio.json")
printf '%s\n' "$REPLY"
TASK=$(printf '%s' "$REPLY" | python3 -c 'import json,sys;print(json.load(sys.stdin)["task_id"])')
./studio wait "$TASK"
curl -fsS "$BASE/api/tasks/$TASK/output?download=true" -H "Authorization: Bearer $KEY" -o "/root/autodl-tmp/$TASK.mp4"
```

收到 HTTP 202 后只表示已入队，响应的 `task_id` 和 `prompt_id` 指向第一条。批量编号在 `tasks` 数组里。同一逻辑请求超时重传时沿用相同请求体和 Idempotency-Key。新的一批使用新键。状态为 queued、dispatching、running、finalizing、done、canceling、canceled 或 error。仅在 done 时下载。响应示意如下，尖括号代表实际编号。

```json
{"task_id":"<32位编号>","prompt_id":"<UUID>","status":"queued","tasks":[{"task_id":"<32位编号>","prompt_id":"<UUID>","status":"queued"}],"count":1}
```

### 首帧图生视频

```bash
IMAGE=$(curl -fsS "$BASE/api/upload/image" -H "Authorization: Bearer $KEY" \
  -F 'image=@frontend/public/boat.png' | python3 -c 'import json,sys;print(json.load(sys.stdin)["name"])')
curl -fsS "$BASE/api/tasks" -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' \
  --data "{\"request\":{\"prompt\":\"雨滴落在水面，纸船缓缓前行，清晰雨声。\",\"image\":\"$IMAGE\",\"seed\":603,\"preset\":\"draft\"}}"
unset KEY
```

上传和推理分开。服务只接受当前工作区内已存在的首帧名，不能填写外部链接或任意路径。程序调用另见 [Python 示例](../examples/rest_client.py)。

| 接口 | 说明 |
|---|---|
| `GET /api/status` | 检查设备、ComfyUI、队列与缺失文件 |
| `POST /api/probe` | 提交两秒色条，使用真实节点检查媒体通路 |
| `POST /api/director` | 预览三段分镜草稿，不入队 |
| `POST /api/recipe` | 规范化一组参数，不入队 |
| `POST /api/workflow` | 生成可导出的 ComfyUI API 请求体，不入队 |
| `POST /api/tasks` | 创建单次或批次任务 |
| `GET /api/tasks?limit=60&offset=0` | 分页读取队列与记录 |
| `GET /api/native-files?limit=24&offset=0` | 检查当前工作区的原生模板 MP4，按文件修改时间从新到旧列出 |
| `GET /api/native-files/{id}` | 使用上一步返回的影片标识下载原始 MP4 |
| `GET /api/native-files/{id}?preview=true` | 按需播放单支影片。支持单段字节范围、206、416 与 If-Range |
| `HEAD /api/native-files/{id}` | 读取总长度和 ETag，不读取响应体 |
| `GET /api/tasks/{id}` | 查询该任务的阶段、参数、输出与错误 |
| `GET /api/tasks/{id}/workflow` | 取出实际提交的图 |
| `GET /api/tasks/{id}/output` | 带 Range 的 MP4 播放，加 `?download=true` 下载 |
| `POST /api/tasks/{id}/cancel` | 中止本任务 |
| `DELETE /api/tasks/{id}` | 归档已结束记录，保留文件 |
| `GET /api/inputs/{name}` | 取回工作区中已验证的首帧 |
| `WS /ws/progress` | 使用同源会话或 Bearer 认证，接收 `tasks` 快照和心跳 |

浏览器首次访问使用 `POST /api/session` 提交访问码，服务写入 HttpOnly、SameSite=Strict 的会话，退出使用 `DELETE /api/session`。Studio 的 /comfy/ 和 /comfy/ws 会将同一登录会话转发到受限的原生 8188 服务。直接提交到原生 `/prompt` 的任务不会自动出现在 Studio 历史中。

```bash
cd /root/magi2-studio
EDITION=$(cat edition.txt)
curl -fsS http://127.0.0.1:8188/prompt -H 'Content-Type: application/json' \
  --data-binary "@examples/$EDITION/01-text-draft.api.json"
```

最后一条会另行占用 GPU。正常使用选 Studio 或原生方式之一即可。

## 找回原生影片

固定版 ComfyUI 0.46.0 的原生任务历史保存在内存中。重启后请重新登录 Studio，打开「任务记录」→「找回原生影片」，按文件修改时间、大小及短编号选择「播放」或「下载 MP4」。播放只加载选中的影片，收起后停止读取。此处也显示原生自检色条。数据盘仍挂载时，无卡管理模式也能使用。快捷创作台的任务记录仍由原来的数据库管理。

找回页只读当前 `$MAGI_HOME/output` 下的 `PreviewStudio`、`PreviewStudio/INT8`、`ND24` 和 `PreviewFITQ`。它只识别符合 SaveVideo 编号格式的独立 MP4 文件，例如 `PreviewStudio/check_00001_.mp4`，跳过链接和未通过基本容器结构检查的文件。列表只含 `id`、`group`、`modified`（Unix 秒）及 `bytes`。文件如已移动、替换或删除，请刷新列表。标识依赖工作区及文件状态，请勿用作永久链接。

清空、删除原生历史仍按 ComfyUI 的原有行为处理。找回页不保存原生历史，不会复原提示词、种子、工作流 JSON 或已删除的影片。需要保留参数时请在原生画布另存工作流。下载的影片保留原始内容，分享前请检查是否含敏感画面或元数据。基本容器检查不能证明生成成功或音画质量。

## 已有模型复用

`GET /api/status` 的 `models.cache_candidates` 仅列出可供本地核对的候选档位文件名。提交 `POST /api/models` 并传 `{"mode":"link","refiner":false}` 会启动本机内容校验，不联网下载，也不接受任意文件路径。核对后再查看 `missing` 和 `additional_bytes`。完整指令、软链接限制和平台环境差异见 [SSH 部署](commands-checklist.md)。

## 带参数到原生画布

在创作台填写描述和首帧后，点「带参数到 ComfyUI」。它会在新标签页打开原生图，保留种子、尺寸、引导、步数、时长、首帧及精修分支。空种子会补为本次实际使用的种子并回填。只有在原生页面按「运行」才会开始推理，任务结果记录在原生队列中。在同一实例中，首帧通过上传后的文件名引用。换到另一台实例需重新准备图片。

也可点「下载画布 JSON」保留 .ui.json。若浏览器阻止新窗口，界面会尝试直接下载画布。无卡管理模式可编辑和导出 JSON。原生 ComfyUI 需要对应节点并已启动。

程序可使用 `POST /api/editor`，请求体与单条 `POST /api/recipe` 相同。响应中的 workflow 为原生画布，url 是当前已登录工作区内的相对地址，seed 是已经固定的种子。新建草稿不会分配 GPU 或入队。临时引用保留 30 分钟、最多 48 份，重启服务后失效。不要用这种地址代替可公开分享的模板。初版镜像可参阅 [升级说明](update.md)。


## 剪辑用无声下载

已完成的快捷台生成任务，使用 `GET /api/tasks/{jid}/output/silent` 获取无声 MP4。限单视频 H.264、输入和输出各不超过 256 MiB，单服务同时允许一份导出，忙碌返回 429。使用 PyAV 只重新封装视频包，不重编码，不改写原片。会话须有效，临时文件使用工作区的 state 目录，下载结束后释放。未去除画面里生成的文字或位流内部信息，分享前检查文件。需要原始有声文件仍使用原下载入口。原生任务可在 ComfyUI 原窗口下载，或通过找回页播放并下载原片。
