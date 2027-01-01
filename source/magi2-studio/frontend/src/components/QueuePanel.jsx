import { useState } from "react"
import {
  Archive,
  ArrowUpRight,
  ChevronDown,
  Clock3,
  Download,
  FileJson,
  History,
  MonitorPlay,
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
export function ArchivePage() {
  const { jobs, status, go, say } = useStudio()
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
  return (
    <main className="history">
      <div className="between archivehead">
        <div>
          <h1>
            任务记录 <span>{status.total}</span>
          </h1>
          <p>记录存放在当前数据盘。释放实例前请下载成片与工作流。</p>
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
