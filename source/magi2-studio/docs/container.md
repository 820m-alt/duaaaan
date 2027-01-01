# Docker 与 AutoDL 发布

## 使用离线 Docker 包

仅需映射 6006 即可进入快捷界面和原生 ComfyUI。请在带 NVIDIA 驱动和 NVIDIA Container Toolkit 的 Linux x86-64 Docker 主机上执行。需要 zstd 命令。把两个压缩包及 SHA256SUMS.txt 放在同一目录后，可先验证整包。

```bash
sha256sum -c SHA256SUMS.txt
zstd -dc magi2-studio-linux-amd64.tar.zst | docker load
docker image ls magi2-preview-studio
```

预期出现 `pro-1.0.0`、`lite-1.0.0`、`stream-1.0.0`、`fitq-1.0.0` 和 `int8-1.0.0` 五个标签。具体以随包清单为准。无需执行下文的 docker build。仍需分别准备模型和运行目录，各版本均不会自动下载大文件。普通 Docker 主机可用这个离线包。AutoDL 算力云通过系统盘保存镜像，请使用社区镜像或主机脚本。

## 三种构建目标

| 文件 | 用途 | 包含内容 |
|---|---|---|
| `docker/Dockerfile.studio` | Linux amd64、单卡、Pro、Lite、Stream、Compact 或 INT8 | Python、CUDA 版 PyTorch、ComfyUI、一个节点包、参考仓库、Studio |
| `docker/Dockerfile.portal` | ARM64 或 amd64 上的编辑和管理 | 已构建前端与 API，不安装推理引擎 |
| `docker/Dockerfile.infer` | 具备独立资格和多卡资源的正式版用户 | 官方依赖的启动封装，源码和权重另挂载 |

### 1 · 常规 GPU 主机

要求有 Docker、Compose v2、NVIDIA 驱动和 NVIDIA Container Toolkit。不要尝试在未开启嵌套容器能力的 AutoDL 租用实例内再启动 Docker 守护进程。以下在 Studio 工程根目录执行。Docker 需要能拉取基础镜像，并访问 PyPI、PyTorch 和 npm。带有 `vendor/*.pack` 的源码包可在构建时离线检出六个上游仓库中的对应版本。使用 BuildKit 构建，不要删掉 vendor 目录。

```bash
export EDITION=pro
export MODELS_DIR=/data/magi2/$EDITION/models
export STATE_DIR=/data/magi2/$EDITION/run
mkdir -p "$MODELS_DIR" "$STATE_DIR"
docker build --platform linux/amd64 --build-arg EDITION="$EDITION" \
  -f docker/Dockerfile.studio -t "magi2-preview-studio:$EDITION-1.0.0" .
```

换用其他版本时把第一行 EDITION 改为 lite、stream、fitq 或 int8，并使用单独的模型与状态目录。预期镜像带完整源代码和运行时，不包含权重、上传文件或访问码。已预置模型的目录需包含对应 `.ok` 校验标记。首次可借助镜像向挂载的主机目录下载，以下命令不分配 GPU。

```bash
docker run --rm -v "$MODELS_DIR":/weights -e MAGI_READONLY=0 \
  "magi2-preview-studio:$EDITION-1.0.0" weights --source cn --refiner
```

只使用基础档可省略 `--refiner`。已有文件可改为 `weights --verify`。完成后正常服务只读挂载。模型目录与运行目录不得指向同一位置。下列启动方式选一种。

```bash
docker run -d --init --name magi2-studio --gpus 'device=0' --shm-size 8g \
  -p 127.0.0.1:6006:6006 -v "$MODELS_DIR":/weights:ro -v "$STATE_DIR":/data \
  "magi2-preview-studio:$EDITION-1.0.0"
docker exec magi2-studio ./studio key
docker exec magi2-studio ./studio status
curl -fsS http://127.0.0.1:6006/healthz
```

或直接使用 Compose。GPU 服务以 1 个 GPU 作为资源预留。

```bash
docker compose -f docker/docker-compose.yml config --quiet
docker compose -f docker/docker-compose.yml up -d --build
docker compose -f docker/docker-compose.yml exec studio ./studio key
docker compose -f docker/docker-compose.yml exec studio ./studio status
docker compose -f docker/docker-compose.yml logs --tail=30
```

完成后分别用 `docker stop -t 65 magi2-studio` 或 `docker compose -f docker/docker-compose.yml down`。绑定的宿主目录保持不变。不要在有任务执行时强制销毁容器。

| 参数 | 默认值 | 用法 |
|---|---|---|
| EDITION | pro | 构建时选择 pro、lite、stream、fitq 或 int8，决定节点包及引擎 |
| HOST_PORT | 6006 | Compose 对宿主机的回环端口 |
| PORT | 6006 | Studio 容器内部或源代码模式的 API 与网页端口 |
| COMFY_PORT | 8188 | 同一容器内的引擎私用端口，默认不发布 |
| WEIGHTS_DIR | /weights | Docker 中的只读模型目录 |
| MAGI_HOME | /data | 输入、输出、访问码、SQLite、日志与缓存 |
| MAGI_READONLY | 1 | 在容器的 Studio 网页中禁止改写权重。实际只读由挂载参数 `:ro` 保证 |

INT8 Docker 构建将推理引擎放在 `/root/magi2-studio/.venv`，轻量 Web API 在 `.web-venv`，共用底层 CUDA 镜像层。源代码安装则使用 `.int8-venv` 作为引擎。两种环境都通过 `./studio` 选择对应 Python。首次下载可用 `weights --source cn --only text`。Stream 在普通 Docker 中需要单独下载适配器，已含于默认清单。

### 已有模型卷

若有另一份已挂载的权重文件夹，可在宿主机使用 `--link-cache` 功能核验后复用。所有引用路径都要在运行容器中相同。以下示例中 `CACHE_DIR` 指向已有文件夹，核验容器及推理容器都需要把它挂载为 `/approved`。

```bash
docker run --rm -v "$MODELS_DIR":/weights -v "$CACHE_DIR":/approved:ro \
  -e MAGI_READONLY=0 -e STUDIO_MODEL_CACHE=/approved \
  "magi2-preview-studio:$EDITION-1.0.0" weights --link-cache
```

启动推理服务的示例命令还需要加 `-v "$CACHE_DIR":/approved:ro`。使用 Compose 时也需添加等效的只读挂载。不要把某台实例专属路径上的软链接直接打进跨实例公开镜像。

### 2 · 独立管理界面

```bash
docker build -f docker/Dockerfile.portal -t magi2-preview-studio:portal-1.0.0 .
docker run -d --name magi2-portal -p 127.0.0.1:16006:6006 \
  -v "$STATE_DIR":/data -v "$MODELS_DIR":/weights:ro magi2-preview-studio:portal-1.0.0
docker exec magi2-portal ./studio key
```

访问宿主机 16006，可编辑和导出工作流。该构建不提供图像或视频推理。不要与其他服务同时打开同一个状态目录。

### 3 · 推送有权限的镜像仓库

以下示例用环境变量指明自己的注册表和命名空间。访问令牌交给 Docker 登录提示或已有凭证助手，不放到构建参数、Git 或公开说明里。

```bash
export REGISTRY=registry.example.com
export NAMESPACE=your-namespace
export EDITION=pro
TARGET="$REGISTRY/$NAMESPACE/magi2-preview-studio:$EDITION-1.0.0"
docker login "$REGISTRY"
docker tag "magi2-preview-studio:$EDITION-1.0.0" "$TARGET"
docker push "$TARGET"
docker buildx imagetools inspect "$TARGET"
```

预期返回仓库摘要，用 `sha256` 摘要固定下游部署。公开发布前检查基础镜像、CUDA、节点包、前端与第三方许可。只推送自己有权限发布的构建物。示例域名需要替换。

### 4 · AutoDL 社区镜像路径

1. 从 AutoDL 算力云的干净基础实例创建环境，使用源码安装步骤。将对应 Git 项目保留在 /root，权重、缓存、结果、密钥均放在独立数据盘。用 GPU 运行真实任务，确认运行时、画面、音轨及下载能力。
2. 保存结果到自己的设备。停掉 Studio，检查新实例中是否残留个人配置、命令历史、下载凭证、访问码、私人输入和输出。不要直接发布自己的日常工作机快照。
3. 实例关机后，从「更多 → 保存镜像」创建系统盘镜像。在「我的镜像」里等待保存成功。数据盘不跟随快照，不能把数据盘上存在的权重宣传成内置。
4. 进入 [AutoDL.Art 发布镜像](https://www.autodl.art/publish/image)，填写与 /root 中一致的 GitHub 仓库、镜像名、描述。第二步选择已保存镜像，填写框架、版本、CUDA 和建议磁盘。第三步填写新手步骤、许可与实测边界，再提交审核。
5. 记录平台回执。只有平台审核通过并在公开页可访问后才对外称已上架。应用广场与托管式 ComfyUI API 是其他发布渠道，需要分别取得可用的发布入口或平台合作。不要把普通镜像链接作为托管 API 的地址。

参考 [算力云镜像管理](https://api.autodl.com/docs/image/)、[AutoDL.Art 镜像说明](https://www.autodl.art/docs/image/) 和 [平台 ComfyUI API](https://www.autodl.art/docs/comfyui_api/)。
