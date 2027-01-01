import { VolumeX } from "lucide-react"
import { mediaUrl } from "../lib/api"

export function SilentDownload({ job }) {
  if (
    job.kind !== "generation" ||
    job.status !== "done" ||
    job.media?.video !== "h264" ||
    job.media.bytes > 256 * 1024 * 1024
  ) return null
  return (
    <a href={mediaUrl(job) + "/silent"} download title="只保留原始 H.264 画面，原片和声音保持不变">
      <VolumeX />
      下载无声 MP4
    </a>
  )
}
