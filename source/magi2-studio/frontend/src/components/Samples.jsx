import { Clapperboard, Download, Repeat2 } from "lucide-react"
import { useStudio } from "../store"
import { duration } from "../lib/api"

export default function Samples() {
  const { status, reuse, saveRecipe } = useStudio()
  return (
    <div className="samplelist">
      <p className="sub">
        以下是这个版本的实际推理结果，保留原始音轨。计时包括任务开始到成片核验，受磁盘、驱动和缓存影响。
      </p>
      {status.samples.map((item) => (
        <section key={item.slug}>
          <video src={"/api/samples/" + item.slug} playsInline controls preload="metadata" />
          <h3>
            <Clapperboard />
            {item.params.name || (item.params.image ? "图生视频" : "文生视频")}
          </h3>
          <p className="sub">{item.params.prompt}</p>
          <div className="mono">
            {item.media.width} × {item.media.height}
            <i />
            {item.media.video_s} 秒<i />
            {item.params.steps} 步{item.params.preset === "refine" ? " + 5" : ""}
            <i />
            种子 {item.params.seed}
          </div>
          <p className="hint">
            {item.gpu} · {duration(item.duration_s)} · 采样显存峰值{" "}
            {(item.peak_device_used_mib / 1024).toFixed(1)} GiB
          </p>
          <div className="mini-actions">
            <button onClick={() => saveRecipe(item)}>
              <Download />
              参数
            </button>
            <a href={"/api/samples/" + item.slug + "?download=true"} download>
              <Download />
              视频
            </a>
            <button className="smallmain" onClick={() => reuse(item)}>
              <Repeat2 />
              复用镜头
            </button>
          </div>
        </section>
      ))}
    </div>
  )
}
