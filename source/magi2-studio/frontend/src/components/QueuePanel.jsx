import { SilentDownload } from "./SilentDownload"
import { useCallback, useEffect, useRef, useState } from "react"
import {
  Archive,
  ArrowUpRight,
  ChevronDown,
  Clock3,
  Download,
  FileJson,
  History,
  MonitorPlay,
  Play,
  Repeat2,
  Search,
  Square,
} from "lucide-react"
import { activeList, useStudio, presetName } from "../store"
import { api, closed, describe, duration, imgUrl, labels, mediaUrl, timeOf } from "../lib/api"
import { ButtonIcon, Progress } from "./Creator"

function JobCard({ job: j, compact = false, onArchived }) {
  const { selection, select, reuse, go, manage, exportGraph } = useStudio()
  const [ask, setAsk] = useState(false)
  const params = j.params,
    media = j.media
  function open() {
    select(j.id, j)
    go("create")
    window.scrollTo({ top: 0 })
    requestAnimationFrame(() => {
      if (window.innerWidth < 780)
        document.querySelector(".monitor")?.scrollIntoView({ behavior: "smooth" })
    })
  }
  return (
    <article className={"job card " + (selection === j.id ? "focus " : "") + (compact ? "short" : "")}>
      <div className="jobmain">
        {!compact && (
          <button className="jobposter" onClick={open} title="在创作台查看">
            {media ? (
              <video playsInline preload="metadata" muted src={mediaUrl(j) + "#t=0.08"} />
            ) : params.image ? (
              <img alt="" src={imgUrl(params.image)} />
            ) : (
              <MonitorPlay />
            )}
          </button>
        )}
        <div className="jobcontent">
          <div className="between">
            <button className="jobname" onClick={open}>
              {describe(j)}
            </button>
            <span className={"state " + j.status}>{labels[j.status]}</span>
          </div>
          <div className="jobmeta">
            {timeOf(j.created)} ·{" "}
            {j.kind === "probe"
              ? "自检"
              : (params.image ? "图生视频" : "文生视频") +
                " · " +
                presetName[params.preset] +
                " · " +
                params.steps +
                " 步"}
            {j.started && j.finished ? " · " + duration(j.finished - j.started) : ""}
          </div>
          {!closed(j) || j.error ? (
            <Progress job={j} />
          ) : (
            !compact && j.kind === "generation" && <p className="jobtext">{params.prompt}</p>
          )}
          <div className="mini-actions">
            <button onClick={open}>
              <ArrowUpRight />
              查看
            </button>
            {j.kind === "generation" && (
              <button onClick={() => reuse(j)}>
                <Repeat2 />
                复用
              </button>
            )}
            {media && (
              <a href={mediaUrl(j) + "?download=true"} download>
                <Download />
                下载
              </a>
            )}
            {media && <SilentDownload job={j} />}
            {!closed(j) ? (
              <button onClick={() => manage(j, "cancel")} disabled={j.status === "canceling"}>
                <Square />
                中止
              </button>
            ) : (
              <>
                {!compact && (
                  <button onClick={() => exportGraph(j)}>
                    <FileJson />
                    工作流
                  </button>
                )}
                <ButtonIcon label="归档此记录" onClick={() => setAsk(true)}>
                  <Archive />
                </ButtonIcon>
              </>
            )}
          </div>
        </div>
      </div>
      {ask && (
        <div className="ask">
          <span>从记录中移除，磁盘上的文件保留。</span>
          <button onClick={() => setAsk(false)}>取消</button>
          <button
            onClick={async () => {
              setAsk(false)
              if (await manage(j, "archive")) onArchived?.(j.id)
            }}
          >
            归档
          </button>
        </div>
      )}
    </article>
  )
}
export function QueuePanel() {
  const { jobs, live, go } = useStudio()
  const list = activeList({ jobs })
  const history = jobs.filter(closed).slice(0, 5)
  return (
    <div className="queueBody">
      <div className="between">
        <h3>进行中 · {list.length}</h3>
        <small>{live ? "实时更新" : "定时刷新"}</small>
      </div>
      {!list.length ? (
        <div className="empty">
          <Clock3 />
          当前没有排队或运行中的任务
        </div>
      ) : (
        list.map((j) => <JobCard key={j.id} job={j} compact />)
      )}
      <div className="between">
        <h3>最近完成与中止</h3>
        <button className="link" onClick={() => go("history")}>
          全部记录
          <ArrowUpRight />
        </button>
      </div>
      {!history.length ? (
        <div className="empty">
          <History />
          运行后的结果会保存在这里
        </div>
      ) : (
        history.map((j) => <JobCard key={j.id} job={j} compact />)
      )}
    </div>
  )
}
function NativePlayer({ id }) {
  const player = useRef(null)
  const [message, setMessage] = useState("")

  useEffect(() => {
    const video = player.current
    let active = true
    video.src = "/api/native-files/" + id + "?preview=true"
    video.play().catch((err) => {
      if (active && err.name === "NotAllowedError") setMessage("请点播放器内的播放键。")
    })
    return () => {
      active = false
      video.pause()
      video.removeAttribute("src")
      video.load()
    }
  }, [id])

  return (
    <>
      <video
        ref={player}
        aria-label={"原生影片 " + id.slice(0, 8)}
        controls
        playsInline
        preload="none"
        style={{ display: "block", width: "100%", maxHeight: "55vh", background: "#090b0d", marginTop: 12 }}
        onPlaying={() => setMessage("")}
        onError={() => setMessage("无法播放。请刷新列表、检查登录状态或下载 MP4 后查看。")}
      />
      {message && <p className="hint wait" role="status">{message}</p>}
    </>
  )
}

function NativeFiles({ back }) {
  const [page, setPage] = useState({ items: [], total: 0, offset: 0 })
  const [pending, setPending] = useState(true)
  const [error, setError] = useState("")
  const [selected, setSelected] = useState(null)
  const limit = 24

  const load = useCallback(async (offset) => {
    setSelected(null)
    setPending(true)
    setError("")
    try {
      const result = await api("/api/native-files?limit=" + limit + "&offset=" + offset)
      setPage({ ...result, offset })
    } catch (err) {
      setPage({ items: [], total: 0, offset: 0 })
      setError(err.message)
    } finally {
      setPending(false)
    }
  }, [])
  useEffect(() => { load(0) }, [load])

  return (
    <main className="history">
      <div className="archivehead">
        <h1>找回原生影片 <span>{page.total}</span></h1>
        <p>只列出本工作区内置原生模板目录中的 MP4，包括自检色条。按文件修改时间排序。</p>
        <p>点击播放只加载选中的影片，可暂停或拖动进度条。收起播放器会停止加载。</p>
        <p>重启或清空原生历史后，仍可查看磁盘上的影片。此处无法恢复工作流、提示词或任务记录。</p>
        <div className="mini-actions">
          <button onClick={back}>返回任务记录</button>
          <button disabled={pending} onClick={() => load(0)}>刷新列表</button>
        </div>
      </div>
      {pending || error || !page.items.length ? (
        <div className="empty" role="status">
          {pending ? "正在检查影片…" : error || "未找到可下载的影片。请确认原数据盘已挂载，文件已写完。"}
        </div>
      ) : (
        <div className="historygrid">
          {page.items.map((file) => (
            <article className="job card" key={file.id}>
              <h3>{new Date(file.modified * 1000).toLocaleString("zh-CN", { hour12: false })}</h3>
              <p className="hint">
                {file.group} · {(file.bytes / 1048576).toFixed(2)} MiB · {file.id.slice(0, 8)}
              </p>
              <div className="mini-actions">
                <button
                  aria-expanded={selected === file.id}
                  onClick={() => setSelected(selected === file.id ? null : file.id)}
                >
                  {selected === file.id ? <><Square /> 收起播放器</> : <><Play /> 播放</>}
                </button>
                <a href={"/api/native-files/" + file.id} download>
                  <Download /> 下载 MP4
                </a>
              </div>
              {selected === file.id && <NativePlayer id={file.id} />}
            </article>
          ))}
        </div>
      )}
      <div className="mini-actions">
        {page.offset > 0 && (
          <button disabled={pending} onClick={() => load(page.offset - limit)}>上一页</button>
        )}
        {page.total > page.offset + limit && (
          <button disabled={pending} onClick={() => load(page.offset + limit)}>下一页</button>
        )}
      </div>
    </main>
  )
}

export function ArchivePage() {
  const { jobs, status, go, say } = useStudio()
  const [recover, setRecover] = useState(false)
  const [filter, setFilter] = useState("all")
  const [find, setFind] = useState("")
  const [extra, setExtra] = useState([])
  const [loading, setLoading] = useState(false)
  const all = [...new Map([...extra, ...jobs].map((j) => [j.id, j])).values()].sort(
    (a, b) => b.created - a.created,
  )
  const show = all.filter(
    (j) =>
      (filter === "all" ||
        (filter === "running" && !closed(j)) ||
        (filter === "finished" && j.kind === "generation" && j.status === "done") ||
        (filter === "error" && ["error", "canceled"].includes(j.status)) ||
        (filter === "probe" && j.kind === "probe")) &&
      [j.params.name, j.params.seed, j.params.prompt, j.id]
        .join(" ")
        .toLowerCase()
        .includes(find.trim().toLowerCase()),
  )
  async function more() {
    setLoading(true)
    try {
      const next = await api("/api/tasks?limit=60&offset=" + all.length)
      setExtra((old) => [...old, ...next])
    } catch (e) {
      say(e.message)
    } finally {
      setLoading(false)
    }
  }
  if (recover) return <NativeFiles key={status.workspace} back={() => setRecover(false)} />
  return (
    <main className="history">
      <div className="between archivehead">
        <div>
          <h1>
            任务记录 <span>{status.total}</span>
          </h1>
          <p>记录存放在当前数据盘。释放实例前请下载成片与工作流。</p>
          <div className="mini-actions">
            <button onClick={() => setRecover(true)}><MonitorPlay /> 找回原生影片</button>
          </div>
        </div>
        <label className="search">
          <Search />
          <input
            value={find}
            onChange={(e) => setFind(e.target.value)}
            placeholder="搜索已加载的描述、名称或种子"
          />
        </label>
      </div>
      <div className="filters">
        {[
          ["all", "全部"],
          ["running", "进行中"],
          ["finished", "已成片"],
          ["error", "失败与中止"],
          ["probe", "环境自检"],
        ].map(([f, l]) => (
          <button key={f} aria-pressed={filter === f} onClick={() => setFilter(f)}>
            {l}
          </button>
        ))}
      </div>
      <div className="historygrid">
        {show.map((j) => (
          <JobCard
            job={j}
            key={j.id}
            onArchived={(id) => setExtra((old) => old.filter((entry) => entry.id !== id))}
          />
        ))}
      </div>
      {!show.length && (
        <div className="empty tall">
          <History />
          {jobs.length ? "没有匹配的任务" : "还没有生成记录"}
          <button className="quiet" onClick={() => go("create")}>
            返回创作台
          </button>
        </div>
      )}
      {all.length < status.total && (
        <button className="quiet load" onClick={more} disabled={loading}>
          加载更早的任务
          <ChevronDown />
        </button>
      )}
    </main>
  )
}
