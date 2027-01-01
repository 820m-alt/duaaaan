# 排查与费用

优先运行以下命令。看到日志中有具体节点名称或文件名时，先按对应条目处理。分享报错前删除访问码、终端登录信息、私人路径、输入和提示词。

```bash
cd /root/magi2-studio
./studio doctor
./studio status
tail -n 60 /root/autodl-tmp/magi2/logs/launcher.log
tail -n 60 /root/autodl-tmp/magi2/logs/studio.log
tail -n 60 /root/autodl-tmp/magi2/logs/comfy.log
```

| 现象 | 处理 |
|---|---|
| 找不到 Python 或安装到了其他环境 | AutoDL 终端先执行 `export PATH=/root/miniconda3/bin:$PATH`。使用 `./studio` 选择项目里的 .venv。 |
| 只显示管理页，无法生成 | 检查 `nvidia-smi`。无卡模式只用于安装、下载和编辑。正常开机后运行 `./studio start`。若原进程仍是 portal，先正常停止再启动。 |
| 从 6006 怎么切换原生画布 | 顶栏点 ComfyUI。关闭模板弹窗，按 W → MAGI-2 Studio → 00 号色条自检。管理页模式下需先启动引擎。原生任务与快捷任务的历史独立。 |
| 提示节点未注册 | 检查项目父目录、源码版本和 `ComfyUI/custom_nodes` 的链接。两个 MAGI 节点包互斥。若整机环境被改动，先备份再在新目录重新安装。 |
| CUDA 架构或 Triton 报错 | 先看 `nvidia-smi --query-gpu=name,driver_version,compute_cap --format=csv`。复核 `.venv/bin/python -c 'import torch,triton; print(torch.__version__,torch.version.cuda,triton.__version__)'`。不同架构和驱动不能只按显存判断。 |
| 下载一直没进度 | 看日志、网络和磁盘。分别试 `./studio weights --source cn` 或 `--source hf`，不要开两个进程写同一目录。慢链路可设 `--workers 2`。不要手动把 .part 改成正式文件。 |
| 同名模型仍提示待校验 | 运行 `./studio weights --verify`，精修加 `--refiner`。校验以整个文件 SHA-256 为准。不同仓库的同名文件可能不同。 |
| 权重已经放在另一个盘 | 用 `./studio weights --reuse /已有模型目录 --verify` 导入可匹配文件，检查挂载在重启后是否仍然有效。链接源路径变化时需要重新挂载。 |
| 空间不足或校验不符 | 检查 `df -h /root/autodl-tmp` 和 `du -sh /root/autodl-tmp/magi2/*`。先移走不匹配的文件，保留原件与下载断点。容量不够先不选精修。 |
| 页面打开但样式或视频空白 | 直接打开 Studio 而非旧的开发预览地址。重试前清除旧标签页缓存，检查 dist/assets 是否和 index.html 来自同一次构建。代理需支持 WebSocket 和 HTTP Range。 |
| 401 或登录后又回到登录页 | 在实例终端运行 `./studio key`，使用当前工作区的码。确认浏览器允许同源 Cookie。不要使用 SSH 密码。 |
| 403 或反向代理访问被拒绝 | 网关应保留外部 Host 和 HTTPS 协议，并只允许可信来源。优先尝试 SSH 隧道。 |
| 409、429 | 可能是未就绪、文件缺失、相同请求键参数变化或活动队列已满。读响应 detail，再检查 `./studio status`。不重复点击生成。 |
| GPU 显存不足 | 先停掉其他占用本卡的任务，降低分辨率。Pro 用 GPU 分时编码或在主机内存充足时改 CPU 编码。Lite 先用短时长试跑。降低步数主要减少耗时，对常驻权重显存帮助有限。 |
| 程序退出 137 | 查 `cat /sys/fs/cgroup/memory.events` 中 oom_kill 的变化，可能是主机内存不足。选择更高内存配置。不要在 2GB 无卡模式运行实际推理。 |
| 首次采样等待较长 | 首次包含加载、编译与模型映射。查看 comfy.log 与 GPU 利用率。进度数字以采样节点为主，不等同于预计完成时间。 |
| 结果是测试色条 | 自检只调用潜变量与媒体通路。选择创作台上「生成视频」才会进行模型推理。 |
| 有记录但无法播放 | 核对 `output/Studio` 中对应 MP4 是否仍在。如果已移动会返回 410。可用 ffprobe 检查 H.264 和 AAC 音轨。 |
| 调用 API 后没有出现在网页里 | Studio 展示通过本工作区 6006 提交的任务。直接调用原生 8188 的记录在 ComfyUI 内查看。 |
| 应用商店找不到镜像 | 查看开发者审核状态、镜像所在分类、账号与实际分享链接。社区镜像、应用广场和平台托管工作流有不同入口。 |

## Lite 显存与内存排查

- 标准分层模式优先使用本地 SSD 与内存较大的单卡实例。主内存较紧时，先按短时长验证，确认是否有 cgroup OOM。两次推理之间的文件缓存仍可能占用内存。
- 若错误明确为显卡显存不足，先用 `./studio stop` 正常停止，再尝试 `MAGI2_VRAM='16 GB' MAGI2_EMPTY_CACHE=1 ./studio start`。这是把每层处理进一步拆分的保守选项，速度可能下降。保持分层加载和文件映射启用。这个参数名称并不代表所有 16GB 卡都可用。
- 只在确认 Studio 与原生工作流都空闲时关机。若原生工作流仍在运行，新版命令行会阻止普通 stop。强制关闭可能丢失正在计算的结果。

## 计费与数据安全

- 估算算力费用时用所有开机秒数乘实际每小时价格再除以 3600。模型下载、依赖安装、编译、空闲与生成都可能计入运行时间。实例单价、存储、折扣、峰值和结算以自己控制台为准。
- 第一次下载可以考虑 [无卡模式](https://autodl.com/docs/save_money/)，下次使用 GPU 要重新检查是否有空闲卡。停掉 Studio、关闭 SSH 或浏览器不会自动关机。关机后仍可能发生磁盘存储费。请参考 [计费规则](https://www.autodl.com/docs/price/)。
- 在实例关机、迁移、缩容或释放前保存所需结果。镜像只包含系统盘环境，数据盘中的权重、操作历史与输出不会自动跟随。恢复到其他实例需自行导入数据和检查文件。主动释放或平台到期释放会丢失实例本地资料。
- SSH 默认只在回环地址监听 Studio 和原生 ComfyUI。公开场景通过平台的受限服务配置可信 IP，禁止直接发布密钥、令牌和内部 8188。请参考 [AutoDL 的 SSH 代理说明](https://www.autodl.com/docs/ssh_proxy/)。

## 导入了工作流却找不到节点或分片

- 请查看 `cat /root/magi2-studio/edition.txt`。用同名的 `examples/版本/` 文件夹。即使都是 114B Preview，INT8 的独立分支、Lite 的分层节点与 Stream 专用采样节点仍有差别。缺少 StudioPreviewEight 通常是选择了其他环境。
- INT8 文生只需七个文件。打开首帧后请再下载基础档补齐参考 VAE。若三分片齐全但下拉框中没有主模型索引，检查 .index.json 是否与分片在同一层。重新校验后，刷新编辑器，再打开工作流。
- 访问码本身不应复制到公开链接。当前源码版网页会话在服务重启或 24 小时后需要重新登录。浏览器中同一实例的草稿与服务端任务历史各自保存。
- 空间预览会按分段文件实际占用扣减，显示未校验文件与新下载所需空间。已经存在的文件先点「完整校验」。不要通过手工编辑 .ok 标记跳过文件核验。
