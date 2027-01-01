import { SilentDownload } from "./SilentDownload"
import { useRef, useState } from "react"
import {
  ArrowUpRight,
  ArrowRight,
  AudioLines,
  ChevronDown,
  Clock3,
  Clapperboard,
  Cpu,
  Dice5,
  Download,
  FileJson,
  Film,
  Focus,
  Image as ImageIcon,
  ImagePlus,
  LoaderCircle,
  Maximize,
  RotateCcw,
  RectangleHorizontal,
  RectangleVertical,
  SlidersHorizontal,
  Square,
  Type,
  UploadCloud,
  WandSparkles,
  X,
} from "lucide-react"
import { useStudio, dimensions, modeReady, presetName, presets, scenes, selected } from "../store"
import { closed, describe, labels, imgUrl, mediaUrl } from "../lib/api"

export function ButtonIcon({ label, children, ...props }) {
  return (
    <button type="button" className="iconbtn" title={label} aria-label={label} {...props}>
      {children}
    </button>
  )
}

export function Mode() {
  const { mode, setMode } = useStudio()
  return (
    <div className="mode segmented">
      <button aria-pressed={mode === "text"} onClick={() => setMode("text")}>
        <Type />
        文生视频
      </button>
      <button aria-pressed={mode === "image"} onClick={() => setMode("image")}>
        <ImageIcon />
        图生视频
      </button>
    </div>
  )
}
export function ImagePicker({ small = false }) {
  const { p, upload, patch, mode, setMode, scene } = useStudio()
  const [drag, setDrag] = useState(false)
  const input = useRef()
  const onFile = (file) => {
    if (file) upload(file)
    if (input.current) input.current.value = ""
  }
  if (mode === "text" && !small) return null
  return (
    <div
      className={"dropzone nodrag nopan " + (drag ? "over" : "")}
      onDragOver={(e) => {
        e.preventDefault()
        setDrag(true)
      }}
      onDragLeave={() => setDrag(false)}
      onDrop={(e) => {
        e.preventDefault()
        setDrag(false)
        onFile(e.dataTransfer.files[0])
      }}
    >
      <input
        type="file"
        ref={input}
        accept="image/png,image/jpeg,image/webp"
        aria-label="上传首帧"
        hidden
        onChange={(e) => onFile(e.target.files[0])}
      />
      <button className="drop-main" onClick={() => input.current?.click()}>
        {p.image ? <img alt="选中的首帧" src={imgUrl(p.image)} /> : <ImagePlus />}
        <span>
          <strong>{p.image ? "更换首帧" : "上传或拖入首帧"}</strong>
          <small>{p.image ? "保持主体外观与构图" : "PNG / JPG / WebP · 16 MB"}</small>
        </span>
      </button>
      {p.image ? (
        <ButtonIcon
          label="移除首帧"
          onClick={() => {
            patch({ image: null })
            if (small) setMode("text")
          }}
        >
          <X />
        </ButtonIcon>
      ) : (
        <button
          className="link tiny"
          onClick={() => {
            setMode("image")
            patch({ image: scenes[scene].id + ".png" })
          }}
        >
          用示例
        </button>
      )}
    </div>
  )
}

export function Prompt({ small = false }) {
  const { p, patch, panelTo } = useStudio()
  const el = useRef()
  return (
    <div className="prompt-wrap">
      <div className="fieldlabel">
        <label htmlFor="prompt">镜头描述</label>
        <span>
          <AudioLines />
          同步生成声音
        </span>
      </div>
      <div className="promptBox">
        <textarea
          ref={el}
          className="nodrag nopan nowheel"
          id="prompt"
          rows={small ? 5 : 6}
          value={p.prompt}
          maxLength={5000}
          onChange={(e) => patch({ prompt: e.target.value })}
          placeholder="写下主体、动作、镜头变化和你希望听见的声音…"
        />
        <div className="prompt-actions">
          <button
            className={"link story-action " + (p.story ? "active" : "")}
            onClick={() => panelTo("story")}
          >
            <Film />
            {p.story ? "编辑分镜 · 已启用" : "三段分镜"}
          </button>
          <button
            className="link"
            onClick={() => {
              patch({ prompt: "", story: null })
              el.current.focus()
            }}
            disabled={!p.prompt}
          >
            清空
          </button>
          <small>{p.prompt.length} / 5000</small>
        </div>
      </div>
    </div>
  )
}

export function Fields() {
  const { p, patch, choose, status } = useStudio()
  const lite = status?.edition !== "pro"
  const stream = status?.edition === "stream"
  return (
    <div className="fields nodrag nopan">
      <div className="fieldlabel">
        <label>画面方向</label>
        <small>{dimensions(p)} px</small>
      </div>
      <div className="segmented orientation">
        {[
          ["wide", "横屏", RectangleHorizontal],
          ["tall", "竖屏", RectangleVertical],
        ].map(([id, title, I]) => (
          <button key={id} aria-pressed={p.aspect === id} onClick={() => patch({ aspect: id })}>
            <I />
            {title}
          </button>
        ))}
      </div>
      <div className="fieldlabel">
        <label>生成档位</label>
        <small>
          {stream ? 8 : p.steps || "–"} 步{p.preset === "refine" ? " + 5 步" : ""} ·{" "}
          {p.preset === "refine" ? "25" : "12.5"} fps
        </small>
      </div>
      <div className="tier">
        {presets.map((id, i) => (
          <button key={id} aria-pressed={p.preset === id} onClick={() => choose(id)}>
            <strong>{presetName[id]}</strong>
            <span>{["272p", "512p", "1088p"][i]}</span>
          </button>
        ))}
      </div>
      {p.preset === "refine" && <p className="hint">先生成基础片，再用独立精修权重提升分辨率与帧率。</p>}
      {lite && (
        <div className="sliderline">
          <label>目标时长</label>
          <input
            aria-label="目标时长"
            type="range"
            min="1"
            max="10"
            step="0.5"
            value={p.seconds}
            onChange={(e) => patch({ seconds: +e.target.value })}
          />
          <b>{p.seconds} 秒</b>
        </div>
      )}
      {stream && (
        <p className="hint">
          {p.image
            ? "8-NFE · 先试标准 512p、5 秒。原声音轨可能出现额外人声，剪辑可下载无声版。"
            : "8-NFE · 纯文字可能产生异常字幕与形变，建议先用首帧。272p 短片仅供流程检查。"}
        </p>
      )}
      <div className="steps-seed">
        <label>
          采样步数
          <input
            type="number"
            min="1"
            max="120"
            step="1"
            disabled={stream}
            value={stream ? 8 : p.steps}
            onChange={(e) => patch({ steps: e.target.value })}
          />
        </label>
        <label>
          随机种子
          <div className="seed">
            <input
              aria-label="随机种子"
              type="text"
              inputMode="numeric"
              placeholder="每次随机"
              value={p.seed}
              onChange={(e) => patch({ seed: e.target.value })}
            />
            <ButtonIcon
              label="生成固定种子"
              onClick={() => patch({ seed: Math.floor(Math.random() * 4294967295) })}
            >
              <Dice5 />
            </ButtonIcon>
          </div>
        </label>
      </div>
    </div>
  )
}

export function Advanced() {
  const { p, patch, status, copies, saveRecipe, importRecipe } = useStudio()
  return (
    <details className="advanced">
      <summary>
        <SlidersHorizontal />
        高级参数
        <ChevronDown />
      </summary>
      <label>
        种子数量
        <select value={copies} onChange={(e) => useStudio.setState({ copies: +e.target.value })}>
          <option value="1">1 条 · 单次生成</option>
          <option value="2">2 条 · 对比相邻种子</option>
          <option value="3">3 条 · 连续种子</option>
          <option value="4">4 条 · 连续种子</option>
        </select>
      </label>
      <label>
        任务名称
        <input
          value={p.name}
          placeholder="默认使用提示词开头"
          maxLength={60}
          onChange={(e) => patch({ name: e.target.value })}
        />
      </label>
      {["pro", "int8"].includes(status?.edition) && (
        <label>
          文本编码器
          <select value={p.encoder} onChange={(e) => patch({ encoder: e.target.value })}>
            <option value="gpu">
              {status?.edition === "int8" ? "引擎自动分配" : "GPU 分时加载 · 节省内存"}
            </option>
            <option value="cpu">
              {status?.edition === "int8" ? "CPU 编码 · 占用主存" : "CPU 常驻 · 需约 64GB 空闲内存"}
            </option>
          </select>
        </label>
      )}
      {status?.edition !== "stream" &&
        ["video", "audio"].map((type) => (
          <div className="sliderline" key={type}>
            <label htmlFor={type}>{type === "video" ? "画面引导" : "声音引导"}</label>
            <input
              id={type}
              type="range"
              min="0"
              max="15"
              step="0.1"
              value={p["guidance_" + type]}
              onChange={(e) => patch({ ["guidance_" + type]: +e.target.value })}
            />
            <b>{(+p["guidance_" + type]).toFixed(1)}</b>
          </div>
        ))}
      {(status?.edition !== "stream" || p.preset === "refine") && (
        <label>
          反向提示词
          <textarea
            rows="2"
            placeholder="留空使用 MAGI-2 默认值"
            maxLength={2000}
            value={p.negative}
            onChange={(e) => patch({ negative: e.target.value })}
          />
        </label>
      )}
      <div className="mini-actions">
        <button type="button" onClick={() => saveRecipe()}>
          <Download />
          保存参数
        </button>
        <label className="filelabel">
          <UploadCloud />
          导入参数
          <input
            aria-label="导入参数"
            type="file"
            accept=".json,application/json"
            onChange={(e) => {
              importRecipe(e.target.files?.[0])
              e.target.value = ""
            }}
          />
        </label>
      </div>
    </details>
  )
}

export function Run({ compact = false }) {
  const { status, busy, submit, p, panelTo, online, exportGraph, copies } = useStudio()
  const ready = online && modeReady(status, p)
  return (
    <div className={"runline " + (compact ? "compact" : "")}>
      <button className="primary" disabled={busy} onClick={() => (ready ? submit() : panelTo("env"))}>
        {busy ? <LoaderCircle className="spin" /> : ready ? <WandSparkles /> : <Cpu />}
        {ready
          ? copies > 1
            ? "生成 " + copies + " 条"
            : "生成视频"
          : !online
            ? "检查连接"
            : status?.models?.downloading
              ? "查看下载进度"
              : status?.models?.base?.missing?.length ||
                  (p.preset === "refine" && status?.models?.full?.missing?.length)
                ? "准备模型"
                : "检查运行环境"}
        {!compact && <span>片长 {status?.edition !== "pro" ? p.seconds : 10} s</span>}
        <ArrowRight />
      </button>
      <ButtonIcon label="导出 ComfyUI API 工作流" onClick={() => exportGraph()}>
        <FileJson />
      </ButtonIcon>
    </div>
  )
}

export function Progress({ job }) {
  if (!job) return null
  return (
    <div className={"progress " + job.status}>
      <div>
        <span>{job.step}</span>
        <small>{!closed(job) && job.progress > 0 ? job.progress + "%" : labels[job.status]}</small>
      </div>
      {!closed(job) && (
        <div className="track">
          <i
            className={job.progress ? "" : "indeterminate"}
            style={{ width: (job.progress || 18) + "%" }}
          />
        </div>
      )}
      {job.error && <p className="error">{job.error}</p>}
    </div>
  )
}

export function Monitor({ node = false }) {
  const { p, mode, scene, select, template, reuse, manage, status, saveRecipe, choose } = useStudio()
  const j = useStudio(selected)
  const view = useRef()
  const img = mode === "image" && p.image ? p.image : scenes[scene].id + ".png"
  const [missing, setMissing] = useState("")
  const show = j?.media && j.id !== missing
  const isFrame = mode === "image" && p.image
  const kind = j
    ? j.kind === "probe"
      ? "环境自检 · 色条"
      : labels[j.status]
    : isFrame
      ? "输入首帧"
      : "示例首帧"
  const expand = () => {
    if (view.current.requestFullscreen)
      view.current.requestFullscreen().catch(() => window.open(imgUrl(img), "_blank", "noopener"))
    else window.open(imgUrl(img), "_blank", "noopener")
  }
  return (
    <div className={"monitor " + (node ? "node-monitor" : "")}>
      {!node && (
        <div className="between">
          <h2>{j ? "任务预览" : "画面预览"}</h2>
          {!j && status?.samples?.length > 0 && (
            <button className="link showcaseButton" onClick={() => useStudio.getState().panelTo("samples")}>
              <Film />
              实测样片
            </button>
          )}
          {j ? (
            <button className="link" onClick={() => select(null)}>
              <RotateCcw />
              返回编辑
            </button>
          ) : (
            <span className="mono">
              <Clock3 />
              {status?.edition !== "pro" ? p.seconds : 10} s<i />
              MP4
              <i />
              立体声
            </span>
          )}
        </div>
      )}
      <div ref={view} className={"screen nodrag nopan nowheel " + (show ? "video-screen" : "")}>
        {show ? (
          <video
            key={j.id}
            src={mediaUrl(j)}
            controls
            playsInline
            preload="metadata"
            onError={() => setMissing(j.id)}
          />
        ) : j ? (
          <div className="placeholder">
            <Film />
            <b>{j.id === missing ? "结果文件不可用" : describe(j)}</b>
            {!closed(j) && <LoaderCircle className="spin" />}
            <span>{j.id === missing ? "检查输出目录，参数仍可复用" : j.step}</span>
          </div>
        ) : (
          <img
            src={imgUrl(img)}
            className={img === "tea.png" || (isFrame && p.aspect === "tall") ? "contain" : ""}
            alt={isFrame ? "输入首帧" : "内置示例首帧"}
          />
        )}
        {!show && (
          <div className="caption">
            <span className="tag">
              <ImageIcon />
              {kind}
            </span>
            {!j && (
              <ButtonIcon label="全屏预览" onClick={expand}>
                <Maximize />
              </ButtonIcon>
            )}
          </div>
        )}
        {!j && !isFrame && (
          <div className="screenfoot">
            <div>
              <small>FRAME / 0{scene + 1}</small>
              <h3>{scenes[scene].title}</h3>
            </div>
            <button onClick={() => template(scene)}>
              用作首帧
              <ArrowUpRight />
            </button>
          </div>
        )}
      </div>
      {j ? (
        <div className="monitor-status">
          {j.media ? (
            <div className="mono">
              {j.media.width} × {j.media.height}
              <i />
              {j.media.seconds}s<i />
              {j.media.fps} fps
              <i />
              {j.media.video.toUpperCase()} + {j.media.audio.toUpperCase()}
            </div>
          ) : (
            <Progress job={j} />
          )}
          <div className="mini-actions">
            {j.kind !== "probe" && (
              <button onClick={() => reuse(j)}>
                <RotateCcw />
                复用参数
              </button>
            )}
            {j.kind === "generation" && (
              <button onClick={() => saveRecipe(j)}>
                <Download />
                保存参数
              </button>
            )}
            {j.kind === "generation" && j.status === "done" && j.params.preset === "draft" && (
              <button
                onClick={() => {
                  reuse(j)
                  choose("standard")
                }}
              >
                <WandSparkles />
                同种子做标准版
              </button>
            )}
            {!closed(j) && (
              <button disabled={j.status === "canceling"} onClick={() => manage(j, "cancel")}>
                <Square />
                中止任务
              </button>
            )}
            {show && (
              <a className="smallmain" href={mediaUrl(j) + "?download=true"} download>
                <Download />
                下载 MP4
              </a>
            )}
            {show && <SilentDownload job={j} />}
          </div>
        </div>
      ) : (
        <p className="footnote">
          {isFrame
            ? "仅用作图像条件。生成后在这里播放影片。"
            : "示例图只作构图参考。文生视频仅使用文字描述。"}
        </p>
      )}
    </div>
  )
}

export function Creator() {
  const { p, status, mode, template, panelTo, editNative, busy, online } = useStudio()
  return (
    <main className="create">
      <section className="formcard card">
        <div className="between">
          <h2>创作设置</h2>
          <button className="link" onClick={() => panelTo("guide")}>
            <Focus />
            使用指南
          </button>
        </div>
        <Mode />
        <ImagePicker />
        <Prompt />
        <Fields />
        <Advanced />
        <Run />
        <div className="carry-graph">
          {status.registered && (
            <button className="link" disabled={busy || !online} onClick={() => editNative(true)}>
              带参数到 ComfyUI <ArrowUpRight />
            </button>
          )}
          <button className="link" disabled={busy || !online} onClick={() => editNative(false)}>
            <Download /> 下载画布 JSON
          </button>
        </div>
      </section>
      <section className="stage">
        <div className="card showcase">
          <Monitor />
        </div>
        <div className="inspiration">
          <div className="between">
            <h2>镜头灵感</h2>
            <small>选取首帧与提示词</small>
          </div>
          <div className="scenes">
            {scenes.map((s, i) => (
              <button
                className={"scene " + (mode === "image" && s.id + ".png" === p.image ? "chosen" : "")}
                key={s.id}
                onClick={() => template(i)}
              >
                <img alt="" src={"/" + s.id + ".png"} />
                <div>
                  <strong>{s.title}</strong>
                  <small>
                    {s.tag} · {s.aspect === "tall" ? "竖屏" : "横屏"}
                  </small>
                </div>
                <ArrowUpRight />
              </button>
            ))}
          </div>
        </div>
        <div className="workbar">
          <button onClick={() => panelTo("queue")}>
            <Clapperboard />
            <strong>任务队列</strong>
            <span>{status.active || 0}</span>
            <small>{status.active ? "查看详细进度" : "当前没有待处理任务"}</small>
            <ArrowUpRight />
          </button>
        </div>
        <div className="fineprint">
          社区版 · MAGI-2 Preview<span>音频解码 · Powered by Stability AI</span>
        </div>
      </section>
    </main>
  )
}
