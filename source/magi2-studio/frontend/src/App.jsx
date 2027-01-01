import Samples from "./components/Samples"
import { Story } from "./components/Story"
import { lazy, Suspense, useEffect, useRef, useState } from "react"
import {
  ArrowUpRight,
  ChevronDown,
  Clapperboard,
  History,
  KeyRound,
  Layers,
  LoaderCircle,
  LogOut,
  Workflow,
  X,
} from "lucide-react"
import { useStudio } from "./store"
import { api, editions } from "./lib/api"
import { useLive } from "./lib/live"
import { ButtonIcon, Creator } from "./components/Creator"
import { ArchivePage, QueuePanel } from "./components/QueuePanel"
import { Environment, Guide, BatchConfirm } from "./components/Environment"
const Canvas = lazy(() => import("./nodes"))

function Logo() {
  return (
    <div className="logo">
      <img alt="" src="/mark.svg" />
      <span>
        MAGI-2 <em>Studio</em>
      </span>
    </div>
  )
}

function Login() {
  const { refresh, auth, err } = useStudio()
  const [code, setCode] = useState(""),
    [error, setError] = useState("")
  async function login(e) {
    e.preventDefault()
    try {
      await api("/api/session", { key: code })
      setCode("")
      await refresh()
    } catch (e) {
      setError(e.message)
    }
  }
  return (
    <main className="lock">
      <form className="card" onSubmit={login}>
        <Logo />
        {auth === "loading" ? (
          <LoaderCircle className="spin" />
        ) : auth === "offline" ? (
          <>
            <p>{err}</p>
            <button type="button" className="primary" onClick={refresh}>
              重新连接
            </button>
          </>
        ) : (
          <>
            <h1>连接你的工作区</h1>
            <p>
              在当前实例终端运行 <code>./studio key</code> 获取访问码。请勿使用 SSH 密码。
            </p>
            <label>
              Studio 访问码
              <input
                value={code}
                autoComplete="off"
                onChange={(e) => setCode(e.target.value)}
                type="password"
                required
                placeholder="输入当前实例专属访问码"
              />
            </label>
            {error && <p className="error">{error}</p>}
            <button className="primary" type="submit">
              <KeyRound />
              进入创作台
            </button>
          </>
        )}
      </form>
    </main>
  )
}

function Drawer() {
  const { panel, close, toast } = useStudio()
  const ref = useRef(null)
  useEffect(() => {
    const d = ref.current
    if (panel && d && !d.open) d.showModal()
    if (panel && d) d.scrollTop = 0
    return () => {
      if (d?.open) d.close()
    }
  }, [panel])
  if (!panel) return null
  return (
    <dialog
      className="drawer"
      ref={ref}
      onCancel={(e) => {
        e.preventDefault()
        close()
      }}
      aria-labelledby="dialogname"
      onClick={(e) => {
        if (e.target === ref.current) close()
      }}
    >
      <div className="drawer-in">
        <div className="between dhead">
          <h2 id="dialogname">
            {
              {
                env: "运行环境",
                queue: "任务队列",
                guide: "使用指南",
                batch: "批量试镜",
                story: "三段分镜",
                samples: "实测样片",
              }[panel]
            }
          </h2>
          <ButtonIcon label="关闭面板" onClick={close}>
            <X />
          </ButtonIcon>
        </div>
        {panel === "samples" ? (
          <Samples />
        ) : panel === "story" ? (
          <Story />
        ) : panel === "batch" ? (
          <BatchConfirm />
        ) : panel === "queue" ? (
          <QueuePanel />
        ) : panel === "env" ? (
          <Environment />
        ) : (
          <Guide />
        )}
      </div>
      {toast && (
        <div className="toast" role="status">
          {toast}
        </div>
      )}
    </dialog>
  )
}
export default function App() {
  useLive()
  const { auth, status: s, go, tab, panel, panelTo, toast, online, refresh } = useStudio()
  useEffect(() => {
    function hotkey(e) {
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
        e.preventDefault()
        const st = useStudio.getState()
        if (st.auth === "ok" && !st.panel && st.tab !== "history" && st.online) st.submit()
      }
    }
    addEventListener("keydown", hotkey)
    return () => removeEventListener("keydown", hotkey)
  }, [])
  if (auth !== "ok" || !s) return <Login />
  return (
    <div className="app">
      <header className="top">
        <div className="identity">
          <Logo />
          <span className="stamp">PREVIEW</span>
        </div>
        <nav aria-label="工作区">
          {[
            ["create", "创作台", Clapperboard],
            ["canvas", "节点画布", Workflow],
            ["history", "任务记录", History],
          ].map(([id, t, I]) => (
            <button key={id} aria-current={tab === id ? "page" : undefined} onClick={() => go(id)}>
              <I />
              {t}
            </button>
          ))}
          {s.connected && online ? (
            <a
              rel="noopener"
              className="native-link"
              href="/comfy/"
              target="_blank"
              aria-label="打开原生 ComfyUI"
            >
              ComfyUI <ArrowUpRight />
            </a>
          ) : (
            <button className="native-link" title="查看 ComfyUI 启动状态" onClick={() => panelTo("env")}>
              ComfyUI <ArrowUpRight />
            </button>
          )}
        </nav>
        <div className="rightnav">
          <button className="device" onClick={() => panelTo("env")}>
            <i className={s.ready && online ? "green" : "amber"} />
            <span>
              {!online ? "连接中断" : s.models.downloading ? "下载中" : s.ready ? "就绪" : "待准备"}
            </span>
            <b>{s.expert_int4 ? "INT4 · G16" : editions[s.edition]}</b>
            <ChevronDown />
          </button>
          <ButtonIcon label="任务队列" onClick={() => panelTo("queue")}>
            <Layers />
            {s.active > 0 && <b className="count">{s.active}</b>}
          </ButtonIcon>
          {!s.local && (
            <ButtonIcon
              label="退出工作区"
              onClick={async () => {
                await api("/api/session", undefined, "DELETE")
                location.reload()
              }}
            >
              <LogOut />
            </ButtonIcon>
          )}
        </div>
      </header>
      {!online && (
        <div className="offline">
          服务连接中断，未完成的任务会在重连后同步。<button onClick={refresh}>重试</button>
        </div>
      )}
      {tab === "create" ? (
        <Creator />
      ) : tab === "history" ? (
        <ArchivePage />
      ) : (
        <Suspense fallback={<div className="empty">正在加载画布…</div>}>
          <Canvas />
        </Suspense>
      )}
      <Drawer />
      {!panel && toast && (
        <div className="toast" role="status">
          {toast}
        </div>
      )}
    </div>
  )
}
