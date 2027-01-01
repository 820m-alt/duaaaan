import { useEffect } from "react"
import { useStudio } from "../store"
import { api } from "./api"
export function useLive() {
  const auth = useStudio((s) => s.auth)
  useEffect(() => {
    const key = new URLSearchParams(location.hash.slice(1)).get("key")
    if (key) {
      history.replaceState(null, "", location.pathname)
      api("/api/session", { key })
        .then(() => useStudio.getState().refresh())
        .catch(() => useStudio.setState({ auth: "login" }))
    } else useStudio.getState().refresh()
  }, [])
  useEffect(() => {
    if (auth !== "ok") return
    let ws,
      dead = false,
      retry,
      tick
    const timer = setInterval(() => {
      const state = useStudio.getState()
      if (!state.live) state.sync()
      if (!document.hidden) state.refresh()
    }, 5500)
    const connect = () => {
      if (dead) return
      ws = new WebSocket(
        (location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws/progress",
      )
      ws.onopen = () => {
        if (!dead) useStudio.setState({ live: true })
      }
      ws.onclose = () => {
        if (dead) return
        useStudio.setState({ live: false })
        retry = setTimeout(connect, 3700)
      }
      ws.onmessage = (e) => {
        if (dead) return
        const msg = JSON.parse(e.data)
        if (msg.tasks)
          useStudio.setState((s) => ({
            jobs: msg.tasks,
            status: { ...s.status, total: msg.total, active: msg.active },
          }))
      }
    }
    const focus = () => {
      if (!document.hidden) {
        useStudio.getState().refresh()
        useStudio.getState().sync()
      }
    }
    document.addEventListener("visibilitychange", focus)
    useStudio.getState().sync()
    tick = setTimeout(connect, 100)
    return () => {
      dead = true
      clearTimeout(retry)
      clearTimeout(tick)
      clearInterval(timer)
      ws?.close()
      document.removeEventListener("visibilitychange", focus)
    }
  }, [auth])
}
