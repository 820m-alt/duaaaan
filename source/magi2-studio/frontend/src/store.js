import snowStart from "../../examples/stream/06-snow-five.studio.json"
import { create } from "zustand"
import { api, closed, saveJSON } from "./lib/api"
export const scenes = [
  {
    id: "snowline",
    title: "雪林寻踪",
    tag: "自然纪录",
    aspect: "wide",
    prompt:
      "清晨的雪松林，低机位平稳跟拍一只赤狐向右缓步前行。阳光穿过树梢，照亮它背上的绒毛。它停下，耳朵轻轻转动，回头看向镜头。近处有脚掌踩雪的细碎声，远处传来轻柔松涛，无配乐，无旁白。",
  },
  {
    id: "tea",
    title: "一盏新茶",
    tag: "商品特写",
    aspect: "tall",
    prompt:
      "竖屏微距，深色茶壶向青瓷杯缓慢注入清亮的琥珀色茶汤。镜头轻轻推近，逆光勾勒杯口升起的水汽，倒茶声渐弱，最后一滴落下，涟漪慢慢消失。安静的室内环境声，无配乐，无文字。",
  },
  {
    id: "boat",
    title: "雨夜纸舟",
    tag: "城市短片",
    aspect: "wide",
    prompt:
      "深夜街角，镜头贴近路面积水，一只红色纸船顺着细流轻轻漂向右侧。背景一辆黄色出租车缓缓驶过，倒影在雨滴荡开的波纹里拉长。收录雨点敲击水面的声音和轮胎压过湿地的沙沙声，无配乐。",
  },
]
export const defaults = {
  prompt: scenes[0].prompt,
  preset: "draft",
  aspect: "wide",
  image: null,
  steps: 8,
  seed: "",
  negative: "",
  encoder: "gpu",
  guidance_audio: 7,
  guidance_video: 5,
  seconds: 10,
  name: "",
}
export const dimensions = (p) => {
  const n = { draft: [480, 272], standard: [896, 512], refine: [1920, 1088] }[p.preset] || [896, 512]
  return (p.aspect === "wide" ? n : n.reverse()).join(" × ")
}
export function modeReady(status, p) {
  if (!status?.ready) return false
  if (status.edition === "int8") {
    const missing = status.models[p.preset === "refine" ? "full" : "base"].missing
    return !missing.some((x) => p.image || x !== "vae/magi2_wan2.2_vae_fp32.safetensors")
  }
  return p.preset !== "refine" || !status?.models?.full?.missing?.length
}
export const presetName = { draft: "试跑", standard: "标准", refine: "精修" }
export const presets = Object.keys(presetName)
function workspaceKey(status) {
  return status?.workspace ? "magi2-studio:" + status.workspace + ":" + status.edition : ""
}
function load(key) {
  try {
    return key ? JSON.parse(localStorage.getItem(key)) || {} : {}
  } catch {
    return {}
  }
}
const paths = { prompt: ["render", "prompt"], image: ["render", "image"], render: ["monitor", "video"] }
const edgesFor = (items) =>
  items.map((id) => ({
    id,
    source: id,
    target: paths[id][0],
    sourceHandle: "out",
    targetHandle: paths[id][1],
    type: "default",
    deletable: true,
  }))
const layout = {
  prompt: { x: 0, y: 0 },
  image: { x: 0, y: 326 },
  render: { x: 405, y: 53 },
  monitor: { x: 818, y: 100 },
}
export const channels = Object.keys(paths)
function workspaceState(status) {
  const saved = load(workspaceKey(status))
  const firstStream = !saved.p && status?.edition === "stream"
  const p = { ...defaults, ...(saved.p || {}) }
  if (!saved.p && status?.edition !== "pro") p.seconds = 2
  if (firstStream) Object.assign(p, snowStart.request)
  if (status?.edition === "stream") {
    p.steps = 8
    p.guidance_audio = 1
    p.guidance_video = 1
  }
  const wires = Array.isArray(saved.wires) ? saved.wires.filter((id) => channels.includes(id)) : channels
  return {
    p,
    mode: firstStream || saved.mode === "image" ? "image" : "text",
    scene: Number.isInteger(saved.scene) && scenes[saved.scene] ? saved.scene : 0,
    nodes: Object.entries(layout).map(([id, defaults]) => {
      const pos = saved.layout?.[id]
      const position = Number.isFinite(pos?.x) && Number.isFinite(pos?.y) ? pos : defaults
      return { id, type: id, position, data: {}, deletable: false, dragHandle: ".drag" }
    }),
    edges: edgesFor(wires),
  }
}
let toastTimer
export const useStudio = create((set, get) => ({
  ...workspaceState(null),
  tab: "create",
  panel: "",
  selection: null,
  toast: "",
  busy: false,
  status: null,
  copies: 1,
  auth: "loading",
  jobs: [],
  live: false,
  online: true,
  confirm: null,
  err: "",
  expanded: false,
  wires: (arr) => set({ edges: edgesFor([...new Set(arr)]) }),
  resetLayout: () =>
    set((s) => ({
      nodes: s.nodes.map((n) => ({ ...n, position: layout[n.id] })),
      edges: edgesFor(channels),
    })),
  connect: (e) => {
    if (paths[e.source]?.[0] === e.target && paths[e.source]?.[1] === e.targetHandle)
      get().wires([...get().edges.map((x) => x.id), e.source])
    else get().say("请连接同名端口")
  },
  say: (toast) => {
    set({ toast })
    clearTimeout(toastTimer)
    toastTimer = setTimeout(() => set({ toast: "" }), 4200)
  },
  go: (tab) => set({ tab, panel: "", confirm: null }),
  panelTo: (panel) => set({ panel, confirm: null }),
  close: () => set({ panel: "", confirm: null }),
  select: (selection, selectedRecord = null) => set({ selection, selectedRecord }),
  patch: (x) => set((s) => ({ p: { ...s.p, ...x } })),
  setMode: (mode) =>
    set((s) => ({ mode, selection: null, p: { ...s.p, image: mode === "text" ? null : s.p.image } })),
  template: (i) =>
    set((s) => ({
      scene: i,
      mode: "image",
      selection: null,
      p: {
        ...s.p,
        prompt: scenes[i].prompt,
        story: null,
        aspect: scenes[i].aspect,
        image: scenes[i].id + ".png",
        name: "",
        seed: "",
      },
      edges: edgesFor(channels),
    })),
  choose: (preset) =>
    set((s) => ({
      p: { ...s.p, preset, steps: s.status?.edition === "stream" || preset === "draft" ? 8 : 100 },
    })),
  async upload(file) {
    if (!file) return
    if (file.size > 16 * 1024 * 1024) return get().say("图片不能超过 16 MB")
    set({ busy: true })
    try {
      const fd = new FormData()
      fd.append("image", file)
      const r = await api("/api/upload/image", fd)
      set((s) => ({
        mode: "image",
        selection: null,
        p: { ...s.p, image: r.name, aspect: r.width >= r.height ? "wide" : "tall" },
      }))
    } catch (e) {
      get().say(e.message)
    } finally {
      set({ busy: false })
    }
  },
  edited() {
    const { p, mode, edges, status } = get()
    const wires = edges.map((e) => e.id)
    if (
      !wires.includes("prompt") ||
      !wires.includes("render") ||
      (mode === "image" && !wires.includes("image"))
    )
      throw new Error("画布连线未完成，请检查输入与输出端口或恢复布局")
    if (!p.prompt.trim()) throw new Error("先填写镜头描述")
    if (mode === "image" && !p.image) throw new Error("请上传首帧，或从下方灵感中选择一张")
    if (!Number.isInteger(+p.steps) || p.steps < 1 || p.steps > 120)
      throw new Error("采样步数应为 1 到 120 的整数")
    if (p.seed !== "" && (!/^\d+$/.test(String(p.seed)) || !Number.isSafeInteger(Number(p.seed))))
      throw new Error("种子应为 0 到 9007199254740991 的整数")
    return {
      ...p,
      image: mode === "image" ? p.image : null,
      prompt: p.prompt.trim(),
      seed: p.seed === "" ? null : Number(p.seed),
      steps: status?.edition === "stream" ? 8 : +p.steps,
      seconds: status?.edition !== "pro" ? +p.seconds : 10,
      guidance_video: status?.edition === "stream" ? 1 : +p.guidance_video,
      guidance_audio: status?.edition === "stream" ? 1 : +p.guidance_audio,
    }
  },
  async refresh() {
    try {
      const status = await api("/api/status")
      const previous = get().status
      const switched = previous && workspaceKey(previous) !== workspaceKey(status)
      const drafts = !previous || switched ? workspaceState(status) : {}
      const history = switched
        ? {
            jobs: [],
            selection: null,
            selectedRecord: null,
            tab: "create",
            panel: "",
            copies: 1,
            confirm: null,
          }
        : {}
      set({ ...drafts, ...history, status, online: true, auth: "ok", err: "" })
    } catch (e) {
      if (e.status === 401) set({ auth: "login" })
      else set({ err: e.message, online: false, auth: get().auth === "ok" ? "ok" : "offline" })
    }
  },
  async sync() {
    try {
      const jobs = await api("/api/tasks")
      set({ jobs })
    } catch (e) {
      if (e.status === 401) set({ auth: "login" })
    }
  },
  async submit(check = false, approved = false) {
    if (get().busy) return
    set({ busy: true })
    try {
      const copies = get().copies
      const body = check ? {} : { request: get().edited(), copies }
      if (!check && !modeReady(get().status, get().p)) return get().panelTo("env")
      if (!check && copies > 1 && !approved) return get().panelTo("batch")
      const j = await api(check ? "/api/probe" : "/api/tasks", body)
      set({ selection: j.task_id, panel: check || j.count > 1 ? "queue" : "", confirm: null, copies: 1 })
      await Promise.all([get().sync(), get().refresh()])
      get().say(check ? "已提交无权重自检" : (j.count || 1) + " 个任务已加入队列")
    } catch (e) {
      get().say(e.message)
    } finally {
      set({ busy: false })
    }
  },
  async importRecipe(file) {
    if (!file) return
    try {
      if (file.size > 65000) throw new Error("请选择小于 65KB 的 .studio.json")
      const body = JSON.parse(await file.text())
      if (!body?.request)
        throw new Error("请导入 .studio.json 参数文件。ComfyUI 画布文件请在原生界面打开。")
      try {
        const data = await api("/api/recipe", body)
        get().reuse({ params: data.request })
      } catch (err) {
        // Uploaded frame names belong to an individual workspace. A different
        // instance may validate the remaining settings but still needs the image.
        if (
          err.status !== 422 ||
          !err.message.includes("找不到首帧") ||
          !/^[a-f0-9]{32}\.png$/.test(body.request.image || "")
        )
          throw err
        const data = await api("/api/recipe", {
          ...body,
          request: { ...body.request, image: null },
        })
        get().reuse({ params: data.request })
        get().setMode("image")
        get().say("已恢复参数和种子，原首帧不在当前实例。请重新上传图片")
      }
    } catch (e) {
      get().say(e.message)
    }
  },
  async saveRecipe(j) {
    try {
      const data = j ? { request: j.params } : await api("/api/recipe", { request: get().edited() })
      saveJSON("magi2-" + (j?.id?.slice(0, 8) || "parameters") + ".studio", data)
    } catch (e) {
      get().say(e.message)
    }
  },
  async exportGraph(j) {
    try {
      const graph = j
        ? await api("/api/tasks/" + j.id + "/workflow")
        : await api("/api/workflow", { request: get().edited() })
      saveJSON("magi2-" + (j?.id?.slice(0, 8) || "workflow") + "-api", graph)
    } catch (e) {
      get().say(e.message)
    }
  },
  async editNative(open = true) {
    let target = null
    try {
      const before = get().p.seed
      const body = { request: get().edited() }
      if (open) {
        target = window.open("about:blank", "_blank")
        if (target) target.opener = null
      }
      const data = await api("/api/editor", body)
      if (before === "" && get().p.seed === "") get().patch({ seed: data.seed })
      if (target && !target.closed) {
        target.location.replace(data.url)
        get().say("已交给原生画布。请在 ComfyUI 中保存或运行")
      } else {
        saveJSON("MAGI-2-" + get().status.edition + "-" + String(data.seed) + ".ui", data.workflow)
        get().say(open ? "新窗口被拦截，已下载工作流，可拖进 ComfyUI" : "已下载可编辑的 ComfyUI 画布")
      }
    } catch (e) {
      if (target && !target.closed) target.close()
      get().say(e.message)
    }
  },
  async manage(j, action) {
    try {
      await api(
        "/api/tasks/" + j.id + (action === "cancel" ? "/cancel" : ""),
        action === "cancel" ? {} : undefined,
        action === "cancel" ? "POST" : "DELETE",
      )
      if (j.id === get().selection && action !== "cancel") set({ selection: null })
      await Promise.all([get().sync(), get().refresh()])
      set({ confirm: null })
      get().say(action === "cancel" ? "已请求中止该任务" : "记录已归档，文件仍保留")
      return true
    } catch (e) {
      get().say(e.message)
    }
  },
  reuse(j) {
    set({
      copies: 1,
      mode: j.params.image ? "image" : "text",
      selection: null,
      p: { ...defaults, ...j.params, seed: j.params.seed ?? "" },
      tab: "create",
      panel: "",
      edges: edgesFor(channels),
    })
    get().say("已恢复参数与种子，可以修改后再生成")
  },
  async modelAction(data) {
    if (get().busy) return
    set({ busy: true })
    try {
      await api("/api/models" + (data ? "" : "/stop"), data || {})
      set({ confirm: null })
      get().say(data ? "已启动模型任务" : "下载已暂停，已完成的分段保留")
      await get().refresh()
    } catch (e) {
      get().say(e.message)
    } finally {
      set({ busy: false })
    }
  },
}))
let stamp = ""
useStudio.subscribe((s) => {
  const key = workspaceKey(s.status)
  if (!key || s.auth !== "ok") return
  const str = JSON.stringify({
    p: s.p,
    mode: s.mode,
    scene: s.scene,
    wires: s.edges.map((e) => e.id),
    layout: Object.fromEntries(s.nodes.map((n) => [n.id, n.position])),
  })
  if (key + str !== stamp) {
    stamp = key + str
    try {
      localStorage.setItem(key, str)
    } catch {}
  }
})
export function activeList(s) {
  return s.jobs.filter((j) => !closed(j)).sort((a, b) => a.created - b.created)
}
export function selected(s) {
  return (
    s.jobs.find((j) => j.id === s.selection) ??
    (s.selectedRecord?.id === s.selection ? s.selectedRecord : undefined)
  )
}
