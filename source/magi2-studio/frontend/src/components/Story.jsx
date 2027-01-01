import { useState } from "react"
import { AudioLines, Check, RotateCcw, Film, ListOrdered, WandSparkles, Undo2 } from "lucide-react"
import { api } from "../lib/api"
import { useStudio, scenes } from "../store"

const suggestions = [
  [
    "低机位侧拍，赤狐从雪松的阴影里走向亮处。",
    "镜头跟随赤狐，几片落雪擦过它的耳尖。",
    "赤狐放慢步子，抬头凝望镜头，呼气形成一缕白雾。",
    "脚踩新雪的细碎声随脚步停止，远处是持续的松涛。",
  ],
  [
    "侧逆光下，壶嘴倾斜，第一缕茶汤落入杯中。",
    "稳定微距拍摄，金色水流在杯中带出细小气泡，蒸汽上升。",
    "壶嘴轻轻收回，最后一滴茶汤落下，杯中涟漪缓缓消失。",
    "近距离的倒茶声渐轻，最后一滴水声清晰，室内安静。",
  ],
  [
    "低角度拍摄，红纸船随水波在原地摇动。",
    "镜头轻轻向前移，一辆车从虚焦的背景穿过，灯光倒映在水面。",
    "车辆离开，纸船沿水流缓缓向画面右方漂去。",
    "细雨持续，车轮经过路面的水声先靠近再远去。",
  ],
]
export function Story() {
  const { p, scene, patch, status, close, say } = useStudio()
  const seconds = status.edition !== "pro" ? +p.seconds : 10
  const [brief, setBrief] = useState(p.prompt)
  const [preview, setPreview] = useState(null)
  const [pending, setPending] = useState("")
  const [error, setError] = useState("")
  const template = p.image ? scenes.findIndex((s) => s.id + ".png" === p.image) : scene
  const [lines, setLines] = useState(() =>
    p.story
      ? [...p.story.beats, p.story.ambience]
      : p.prompt === scenes[scene].prompt && template >= 0
        ? suggestions[template]
        : ["", "", "", ""],
  )
  const update = (i, value) => setLines((v) => v.map((s, j) => (i === j ? value : s)))
  const t = [0, 0.3 * seconds, 0.7 * seconds, seconds].map((v) => Number(v.toFixed(2)))
  async function prepare(action) {
    if (pending || !brief.trim()) return
    setPending(action)
    setError("")
    try {
      const draft = await api("/api/director", {
        prompt: brief,
        seconds,
        image: Boolean(p.image),
        action,
      })
      setPreview({ previous: { brief, lines }, source: draft.source, warning: draft.warning })
      setBrief(draft.prompt)
      setLines([...draft.story.beats, draft.story.ambience])
    } catch (err) {
      setError(err.message)
    } finally {
      setPending("")
    }
  }
  return (
    <div className="story">
      <div className="director">
        <label>
          <span>
            <b>镜头描述</b>
            <small>{seconds} 秒 · {p.image ? "已有首帧" : "纯文字"}</small>
          </span>
          <textarea
            rows={4}
            value={brief}
            maxLength={5000}
            disabled={Boolean(pending)}
            placeholder="按顺序写下开场、动作和收尾，最后补充环境声。"
            onChange={(e) => setBrief(e.target.value)}
          />
        </label>
        <div className="mini-actions">
          <button disabled={Boolean(pending) || !brief.trim()} onClick={() => prepare("local")}>
            <ListOrdered />
            {pending === "local" ? "正在拆分…" : "规则拆分"}
          </button>
          {status.director_rewrite && (
            <button disabled={Boolean(pending) || !brief.trim()} onClick={() => prepare("rewrite")}>
              <WandSparkles />
              {pending === "rewrite" ? "正在改写…" : "本机模型改写"}
            </button>
          )}
          {preview && (
            <button
              disabled={Boolean(pending)}
              onClick={() => {
                setBrief(preview.previous.brief)
                setLines(preview.previous.lines)
                setPreview(null)
                setError("")
              }}
            >
              <Undo2 />
              撤销
            </button>
          )}
        </div>
        <p className="hint">
          规则拆分无需联网。{status.director_rewrite
            ? "点击改写才会发送描述。按模型配置，还会发送规则草稿或时间和首帧标记。只发给本机模型，不发图片。"
            : "可在 Studio 主机选配 Qwen 等语言模型协助改写。"}
          视频文本编码器保持不变。
        </p>
        <div role="status" aria-live="polite">
          {error ? <p className="hint wait">{error}</p> : preview && (
            <>
              <p className="hint yes">
                {preview.source === "llm" ? "模型改写草稿" : "规则拆分草稿"} · 可编辑，应用后才会写回创作台
              </p>
              {preview.warning && <p className="hint wait">{preview.warning}</p>}
            </>
          )}
        </div>
        {preview && preview.previous.brief !== brief && (
          <details>
            <summary>对照原描述</summary>
            <p>{preview.previous.brief}</p>
          </details>
        )}
      </div>
      <div className="filmstrip">
        {[0, 1, 2].map((i) => (
          <span key={i}>
            {t[i]}–{t[i + 1]} s
          </span>
        ))}
      </div>
      {["开场", "动作变化", "收尾"].map((name, i) => (
        <label key={name}>
          <span>
            <b>{name}</b>
            <small>
              {t[i]}–{t[i + 1]} 秒
            </small>
          </span>
          <textarea
            disabled={Boolean(pending)}
            rows={3}
            value={lines[i]}
            maxLength={320}
            placeholder={["交代主体、场景和机位", "写出一个清晰的动作", "描述动作结束时的画面"][i]}
            onChange={(e) => update(i, e.target.value)}
          />
        </label>
      ))}
      <label>
        <AudioLines /> 环境声与节奏
        <textarea
          disabled={Boolean(pending)}
          rows={2}
          value={lines[3]}
          maxLength={320}
          onChange={(e) => update(3, e.target.value)}
          placeholder="可选，例如逐渐靠近的脚步声"
        />
      </label>
      <div className="mini-actions">
        <button disabled={Boolean(pending)} onClick={() => {
          setLines(suggestions[template < 0 ? scene : template])
          setPreview(null)
          setError("")
        }}>
          <Film />
          {scenes[template < 0 ? scene : template].title}示例
        </button>
        <button
          onClick={() => {
            patch({ story: null })
            close()
            say("已使用纯文字描述")
          }}
        >
          <RotateCcw />
          关闭分镜
        </button>
      </div>
      <button
        className="primary wide"
        disabled={Boolean(pending) || !brief.trim() || lines.slice(0, 3).some((s) => !s.trim())}
        onClick={() => {
          patch({
            prompt: brief.trim(),
            story: { beats: lines.slice(0, 3).map((s) => s.trim()), ambience: lines[3].trim() },
          })
          close()
          say("三段分镜已应用")
        }}
      >
        <Check />
        应用分镜
      </button>
      <p className="hint">时间点只用于引导镜头节奏。应用后仍需在创作台单独提交生成。</p>
    </div>
  )
}
