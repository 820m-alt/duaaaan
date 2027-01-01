export async function api(url, data, method) {
  const opt = { method: method || (data !== undefined ? "POST" : "GET"), cache: "no-store", headers: {} }
  if (data instanceof FormData) opt.body = data
  else if (data !== undefined) {
    opt.headers["Content-Type"] = "application/json"
    opt.body = JSON.stringify(data)
    if (url === "/api/tasks")
      opt.headers["Idempotency-Key"] = window.crypto?.randomUUID?.() || String(Date.now())
  }
  const ctrl = new AbortController()
  const timer = setTimeout(() => ctrl.abort(), 30000)
  try {
    const res = await fetch(url, { ...opt, signal: ctrl.signal })
    const body = await res.json().catch(() => ({}))
    if (!res.ok) {
      let msg = body.detail || "服务返回 " + res.status
      if (Array.isArray(msg)) msg = msg.map((e) => e.loc.at(-1) + " · " + e.msg).join("，")
      const err = new Error(String(msg))
      err.status = res.status
      throw err
    }
    return body
  } catch (e) {
    if (e.name === "AbortError") throw new Error("请求超时，请先检查任务记录再重试")
    if (e instanceof TypeError) throw new Error("暂时无法连接，请检查服务或 SSH 隧道")
    throw e
  } finally {
    clearTimeout(timer)
  }
}

export function saveJSON(name, data) {
  const uri = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }))
  const a = document.createElement("a")
  a.href = uri
  a.download = name + ".json"
  a.click()
  setTimeout(() => URL.revokeObjectURL(uri), 2500)
}
export const mediaUrl = (j) => "/api/tasks/" + j.id + "/output"
export const imgUrl = (name) =>
  ["snowline.png", "boat.png", "tea.png"].includes(name) ? "/" + name : "/api/inputs/" + name
export const closed = (j) => ["done", "error", "canceled"].includes(j?.status)
export const labels = {
  queued: "排队中",
  running: "生成中",
  dispatching: "提交中",
  finalizing: "核验中",
  canceling: "中止中",
  canceled: "已中止",
  error: "失败",
  done: "已完成",
}
export const timeOf = (v) =>
  new Date(v * 1000).toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  })
export const sizeGB = (b) => (b / 1e9).toFixed(1) + " GB"
export const duration = (s) =>
  s < 60 ? Math.round(s) + " 秒" : Math.floor(s / 60) + " 分 " + Math.floor(s % 60) + " 秒"
export const describe = (j) => j?.params.name || j?.params.prompt?.slice(0, 32) || "未命名任务"
export const editions = {
  pro: "96GB · PRO",
  lite: "32GB · LITE",
  stream: "8-NFE · STREAM",
  int8: "INT8 · CONVROT",
  fitq: "FITQ · COMPACT",
}
