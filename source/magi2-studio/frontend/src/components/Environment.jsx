import { useState } from "react"
import {
  ArrowUpRight,
  Check,
  CheckCircle2,
  CircleDashed,
  Copy,
  Download,
  RefreshCw,
  ScanLine,
  Server,
  ShieldCheck,
} from "lucide-react"
import { useStudio } from "../store"
import { sizeGB, duration } from "../lib/api"

export function ShellBlock({ text }) {
  const { say } = useStudio()
  const [done, setDone] = useState(false)
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text)
      setDone(true)
      setTimeout(() => setDone(false), 1600)
    } catch {
      say("请选中命令手动复制")
    }
  }
  return (
    <div className="cmd">
      <code>{text}</code>
      <button onClick={copy} title="复制命令" aria-label="复制命令">
        {done ? <Check /> : <Copy />}
      </button>
    </div>
  )
}
function CheckLine({ good, caption, text }) {
  return (
    <div className="checkItem">
      {good ? <CheckCircle2 className="yes" /> : <CircleDashed className="wait" />}
      <span>
        <b>{caption}</b>
        <small>{text}</small>
      </span>
    </div>
  )
}
export function Environment() {
  const { status: s, p, submit, modelAction, busy, refresh, confirm, say } = useStudio()
  const lite = s.edition !== "pro"
  const int8 = s.edition === "int8"
  const models = s.models
  const [full, setFull] = useState(p.preset === "refine")
  const [textOnly, setTextOnly] = useState(int8 && !p.image && p.preset !== "refine")
  const [source, setSource] = useState("cn")
  const wanted = full ? models.full : textOnly ? models.text : models.base,
    a = models.progress || {}
  const missing = wanted.missing.length
  const matched = (models.cache_candidates || []).filter((x) => wanted.missing.includes(x)).length
  const shortage = Math.max(0, (wanted.required_free_bytes || 0) - models.free_bytes)
  const ack = (x) => useStudio.setState({ confirm: x })
  const progress = a.total ? Math.min(100, (100 * a.received) / a.total) : 0
  return (
    <div className="env">
      <div className="between">
        <h3>运行检查</h3>
        <button className="link" onClick={() => refresh().then(() => say("已刷新运行状态"))}>
          <RefreshCw />
          刷新
        </button>
      </div>
      <div className="checks">
        <CheckLine
          good={s.gpu_ok}
          caption={
            s.device?.type === "cuda"
              ? s.device.name.replace(/^cuda:\d+\s*/, "").split(" : ")[0]
              : "未检测到可用 GPU"
          }
          text={
            s.gpu_ok
              ? "总显存 " + (s.device.vram_total / 2 ** 30).toFixed(1) + " GiB"
              : "需要 " +
                (int8
                  ? "单张大显存 CUDA 卡，建议 80–96GB 和高速 SSD"
                  : s.edition === "stream" || s.edition === "fitq"
                    ? "Ampere 或更新的 CUDA 卡 · 8–12GB 为实验档"
                    : lite
                      ? "单卡 RTX 5090 32GB，建议 90GB 以上内存"
                      : "单卡 RTX PRO 6000 96GB")
          }
        />
        <CheckLine
          good={s.connected && s.registered}
          caption={"ComfyUI " + (s.comfy_version || "")}
          text={
            s.registered
              ? "MAGI-2 Preview 节点已注册"
              : s.connected
                ? "未检测到所需节点"
                : "引擎未连接，无卡下载时可忽略"
          }
        />
        {s.expert_int4 && (
          <CheckLine
            good={s.int4_verified}
            caption="G16 专家权重 · 67.99 GB"
            text={
              s.int4_verified
                ? "三份本地分片已核验。下方另列配套文件。"
                : "需要手动转换及校验，参阅 docs/int4.md。"
            }
          />
        )}
        <CheckLine
          good={!missing}
          caption={"已校验 " + (wanted.count - missing) + " / " + wanted.count + " 个模型文件"}
          text={
            (s.expert_int4 ? "配套文件 " : "全套 ") +
            sizeGB(wanted.bytes) +
            " · 当前磁盘可用 " +
            sizeGB(models.free_bytes)
          }
        />
      </div>
      <button
        className="wide quiet"
        disabled={!s.registered || busy || s.active > 0}
        onClick={() => submit(true)}
      >
        <ScanLine />
        运行两秒色条自检
      </button>
      <p className="hint">检查节点、队列、静音轨与视频编码，无需模型权重。色条不能证明模型能出片。</p>
      <hr />
      <h3>模型管理</h3>
      {s.edition === "fitq" && (
        <p className="hint">
          Compact · FITQ 主模型约 35.41 GB，含配套文件共约 57.92
          GB。此数值是下载量。实际峰值与分辨率、时长和硬件相关，8–12GB 显卡属实验路径。
          {s.fitq_allocator_cap_gib ? "当前 PyTorch 分配器上限 " + s.fitq_allocator_cap_gib + " GiB。" : ""}
        </p>
      )}
      {s.expert_int4 && (
        <p className="hint">
          INT4 存储实验版 · CPU 按需将专家权重还原成 INT8
          进行计算。此处下载与校验只处理配套组件，主模型通过本机终端准备。
        </p>
      )}
      {int8 && !s.expert_int4 && (
        <p className="hint">
          INT8 ConvRot · 独立 ComfyUI 引擎。文生档约 149
          GB。首次使用首帧时，请切换到「基础模型」补齐编码器。主模型的索引和三个分片需要保存在同一文件夹。
        </p>
      )}
      {s.edition === "stream" && (
        <p className="hint">
          Stream · {s.bundled_adapter ? "已附 8-NFE 增量权重" : "模型清单含 8-NFE 适配器"}。
          {s.stream_profile ? "当前分层策略 " + s.stream_profile + "，此档位不是实际占用量。" : ""}
          {s.stream_allocator_cap_gib
            ? "当前 PyTorch 进程上限 " + s.stream_allocator_cap_gib + " GiB。"
            : ""}
        </p>
      )}
      <p className="sub">首次下载建议使用无卡模式。下载完成后切换到 GPU 模式，重新启动 Studio。</p>
      <div className="segmented">
        {int8 && (
          <button
            aria-pressed={textOnly}
            onClick={() => {
              ack(null)
              setFull(false)
              setTextOnly(true)
            }}
          >
            仅文生
          </button>
        )}
        <button
          aria-pressed={!full && !textOnly}
          onClick={() => {
            ack(null)
            setTextOnly(false)
            setFull(false)
          }}
        >
          基础模型
        </button>
        <button
          aria-pressed={full}
          onClick={() => {
            ack(null)
            setTextOnly(false)
            setFull(true)
          }}
        >
          基础 + 精修
        </button>
      </div>
      <details className="files">
        <summary>{missing ? "查看 " + missing + " 个待校验文件" : "所需文件已通过校验"}</summary>
        {wanted.missing.map((x) => (
          <code key={x}>{x}</code>
        ))}
      </details>
      {matched > 0 && models.writable && !models.downloading && (
        <div className="warning">
          <b>有 {matched} 个同大小的已挂载文件</b>
          <p>核对 SHA-256 后仅链接内容完全相同的文件，无需再下载这些项。请保持源目录挂载。</p>
          <button
            className="quiet"
            disabled={busy || !!s.active}
            onClick={() => modelAction({ mode: "link", refiner: full, text_only: textOnly })}
          >
            核验并复用
          </button>
        </div>
      )}
      {!models.downloading && a.stage === "复用完成" && <p className="hint">{a.file}</p>}
      {missing > 0 && !models.downloading && (
        <div className={shortage ? "warning" : "hint"}>
          {shortage > 0 ? (
            <>
              <b>还差约 {sizeGB(shortage)} 可用空间</b>
              <p>
                需要 {sizeGB(wanted.required_free_bytes)}，含 3 GiB
                余量。已扣除已有分段，请先检查数据盘或改用较小档位。不会自动购买磁盘。
              </p>
            </>
          ) : wanted.additional_bytes > 0 ? (
            <>预计新增 {sizeGB(wanted.additional_bytes)}，下载前会为输出和缓存保留至少 3 GiB。</>
          ) : (
            <>这些文件已在磁盘上，先点「完整校验」核对内容。</>
          )}
        </div>
      )}
      {models.downloading || a.stage === "暂停" ? (
        <div className="download-state">
          <div className="between">
            <b>{models.downloading ? a.stage || "准备中" : "已暂停"}</b>
            <span>{progress.toFixed(1)}%</span>
          </div>
          <div className="track">
            <i style={{ width: progress + "%" }} />
          </div>
          {a.total ? (
            <small>
              {sizeGB(a.received)} / {sizeGB(a.total)} · {a.mbps || 0} MB/s
              {a.remaining_seconds ? " · 约剩 " + duration(a.remaining_seconds) : ""}
            </small>
          ) : null}
          <p className="hint">{a.file}</p>
          {models.can_stop && (
            <button className="quiet" onClick={() => modelAction(null)}>
              暂停下载
            </button>
          )}
        </div>
      ) : null}
      {!models.downloading && models.writable && (
        <>
          <label>
            下载来源
            <select
              value={source}
              onChange={(e) => {
                ack(null)
                setSource(e.target.value)
              }}
            >
              <option value="cn">中国大陆 · 魔搭与 HF Mirror</option>
              <option value="hf">Hugging Face 官方</option>
            </select>
          </label>
          {confirm === "download" ? (
            <div className="warning">
              <b>将使用当前实例的磁盘与网络</b>
              <p>
                预计新增磁盘占用 {sizeGB(wanted.additional_bytes ?? wanted.missing_bytes)}。运行中的 GPU
                仍计费，不会自动扩容。请先查阅下方许可。
              </p>
              <div className="mini-actions">
                <button onClick={() => ack(null)}>返回</button>
                <button
                  className="smallmain"
                  onClick={() => modelAction({ source, refiner: full, text_only: textOnly })}
                >
                  确认下载
                </button>
              </div>
            </div>
          ) : (
            <div className="row">
              <button
                className="quiet"
                disabled={busy || !!s.active}
                onClick={() => modelAction({ mode: "verify", refiner: full, text_only: textOnly })}
              >
                <ShieldCheck />
                完整校验
              </button>
              <button
                className="primary"
                disabled={!missing || busy || !!s.active || shortage > 0}
                onClick={() => ack("download")}
              >
                <Download />
                {missing ? "下载或续传" : "已就绪"}
              </button>
            </div>
          )}
        </>
      )}
      {!models.writable && <p className="hint">当前权重卷为只读。请在宿主机上完成下载和校验。</p>}
      <p className="hint">也可以在 AutoDL 终端中运行</p>
      <ShellBlock
        text={
          "cd /root/magi2-studio\n" +
          (s.expert_int4
            ? "./studio int4 weights --source "
            : "bash scripts/download_weights.sh --source ") +
          source +
          (full ? " --refiner" : textOnly ? " --only text" : "")
        }
      />
      <p className="hint">
        分段续传并核对 SHA-256。权重许可请查看{" "}
        {s.edition === "fitq" && (
          <>
            <a href="https://huggingface.co/IHaBiS/MAGI-2-preview-FITQ" target="_blank" rel="noreferrer">
              Preview FITQ
            </a>
            、
          </>
        )}
        {int8 && (
          <>
            <a href="https://huggingface.co/appmana/MAGI-2-preview-int8" target="_blank" rel="noreferrer">
              INT8
            </a>
            、
            <a href="https://huggingface.co/appmana/Qwen3.5-27B-int8" target="_blank" rel="noreferrer">
              Qwen INT8
            </a>
            、
          </>
        )}
        <a href="https://huggingface.co/sand-ai/MAGI-2-preview" target="_blank" rel="noreferrer">
          MAGI-2 Preview
        </a>{" "}
        和{" "}
        <a
          href="https://huggingface.co/stabilityai/stable-audio-open-1.0/blob/main/LICENSE.md"
          target="_blank"
          rel="noreferrer"
        >
          Stable Audio Open
        </a>
        。下载和使用需符合各组件许可。
      </p>
    </div>
  )
}
export function Guide() {
  const { status, panelTo } = useStudio()
  const lite = status.edition !== "pro"
  const stream = status.edition === "stream"
  const int8 = status.edition === "int8"
  const fitq = status.edition === "fitq"
  return (
    <div className="guide">
      <div className="modeltitle">
        <img src="/mark.svg" alt="" />
        <div>
          <strong>
            MAGI-2 Preview ·{" "}
            {status.expert_int4
              ? "G16 实验"
              : fitq
                ? "Compact"
                : int8
                  ? "INT8"
                  : stream
                    ? "Stream · 8-NFE"
                    : lite
                      ? "Lite"
                      : "Pro"}
          </strong>
          <p>
            114B ·{" "}
            {status.expert_int4
              ? "INT4 存储 · W8A16 计算"
              : fitq
                ? "FITQ 2.0"
                : int8
                  ? "INT8 ConvRot"
                  : "NVFP4"}{" "}
            · Studio {status.version}
          </p>
        </div>
      </div>
      <h3>01　先准备运行环境</h3>
      <p>
        此版本运行在自己的实例上。
        {status.expert_int4
          ? "主模型保存在本机 G16 分片，其他组件沿用 INT8。转换后精度会变化，请保留原始模型作比较。"
          : fitq
            ? "使用 FITQ 分层加载和独立的 114B Preview 解码器，建议高速固态盘与高内存主机。"
            : int8
              ? "使用独立的 INT8 分片、文本编码器和 Turbo VAE。建议 80–96GB 显卡和高速本地盘。"
              : stream
                ? "使用分层加载和 Preview 专用蒸馏 LoRA。8–12GB 属实验路径，仍需充足主存和 SSD。"
                : lite
                  ? "使用 32GB 显卡分层加载。"
                  : "使用单张 96GB RTX PRO 6000。"}
        基础模型权重放在数据盘。{stream && "如随附蒸馏适配器，会在模型管理中标明。"}
      </p>
      <button className="quiet" onClick={() => panelTo("env")}>
        <Server />
        检查环境和文件
        <ArrowUpRight />
      </button>
      <h3>原生 ComfyUI</h3>
      <p>
        点击顶栏 ComfyUI，在新标签页打开完整编辑器。工作流列表中的 MAGI-2 Studio
        文件夹包含五套预设。两个入口使用同一引擎，任务记录分别保存在各自界面。
      </p>
      <h3>02　先试镜头，再做成片</h3>
      <p>
        从任意一组镜头灵感开始，或直接填写提示词。描述一个连续动作，补充镜头位置、光线与环境声。图生视频会使用首帧作为参考。
      </p>
      <p>
        {stream
          ? "基础阶段固定为 8 次单分支前向计算，精修另外执行 5 步。"
          : "试跑用 8 步验证流程。标准档默认 100 步，精修档再加 5 步。"}
        {lite ? "片长取决于模型帧数取整，短片属于实验功能。" : "模型目标时长固定为 10 秒。"}
        细节和运动效果受提示词、步数和种子影响。
      </p>
      <h3>03　保留可复用的参数</h3>
      <p>
        在任务记录中下载 MP4、复用种子，或导出当前 ComfyUI API
        工作流。首帧图片需另存。关闭页面后服务会继续工作，关机会中断生成。
      </p>
      <h3>04　复用与批量试镜</h3>
      <p>
        高级参数中可以导入或保存
        .studio.json、调整种子数量。多条任务逐个运行，最终耗时随数量增加。工作流仅引用首帧文件名，跨实例时请重新上传图片。
      </p>
      <h3>终端与 API</h3>
      <ShellBlock
        text={
          'cd /root/magi2-studio\n./studio status\n./studio run --prompt "一片银杏叶落到水面，微风声" --wait'
        }
      />
      <ShellBlock
        text={
          'cd /root/magi2-studio\nKEY=$(./studio key)\ncurl -s http://127.0.0.1:6006/api/status -H "Authorization: Bearer $KEY"\nunset KEY'
        }
      />
      <p>详见镜像内的 docs/api-usage.md 。服务访问码仅供本机和本人使用，不能放入分享链接或公开工作流。</p>
      <p>音频解码组件 · Powered by Stability AI</p>
      <p className="hint">
        社区工具，推理基于{" "}
        <a target="_blank" rel="noreferrer" href="https://github.com/SandAI-org/MAGI-2-preview">
          Sand AI Preview
        </a>
        ，不包含 482B 正式版。示例首帧使用 OpenAI 图像生成。音频解码组件适用 Stability AI 的独立条款。
      </p>
    </div>
  )
}

export function BatchConfirm() {
  const { p, copies, submit, busy, close } = useStudio()
  return (
    <div className="env">
      <h3>确认排入 {copies} 条视频</h3>
      <p className="sub">
        每条执行 {p.steps} 个基础采样步骤{p.preset === "refine" ? "和 5 个精修步骤" : ""}，从
        {p.seed === "" ? "随机种子" : "种子 " + p.seed}开始，每次递增
        1。每条都是单独一次推理，会增加运行时长和算力费用。
      </p>
      <div className="row">
        <button className="quiet" onClick={close}>
          返回修改
        </button>
        <button className="primary" disabled={busy} onClick={() => submit(false, true)}>
          确认提交 {copies} 条
        </button>
      </div>
    </div>
  )
}
