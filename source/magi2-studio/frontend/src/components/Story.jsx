import { useState } from "react"
import { AudioLines, Check, RotateCcw, Film } from "lucide-react"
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
  return (
    <div className="story">
      <p className="sub">
        保留主描述，为同一个镜头补充动作与声音。时间点随片长调整，用于引导节奏，模型不保证逐秒对齐。
      </p>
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
          rows={2}
          value={lines[3]}
          maxLength={320}
          onChange={(e) => update(3, e.target.value)}
          placeholder="可选，例如逐渐靠近的脚步声"
        />
      </label>
      <div className="mini-actions">
        <button onClick={() => setLines(suggestions[template < 0 ? scene : template])}>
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
        disabled={lines.slice(0, 3).some((s) => !s.trim())}
        onClick={() => {
          patch({ story: { beats: lines.slice(0, 3).map((s) => s.trim()), ambience: lines[3].trim() } })
          close()
          say("三段分镜已应用")
        }}
      >
        <Check />
        应用分镜
      </button>
    </div>
  )
}
