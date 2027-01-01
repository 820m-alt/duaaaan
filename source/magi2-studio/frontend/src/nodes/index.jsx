import { useCallback } from "react"
import {
  ReactFlow,
  ReactFlowProvider,
  Background,
  Controls,
  MiniMap,
  Handle,
  Position,
  applyNodeChanges,
  applyEdgeChanges,
  useReactFlow,
} from "@xyflow/react"
import "@xyflow/react/dist/style.css"
import {
  GripHorizontal,
  Image as ImageIcon,
  MonitorPlay,
  SlidersHorizontal,
  TextCursorInput,
  RotateCcw,
} from "lucide-react"
import { useStudio } from "../store"
import { Mode, Prompt, ImagePicker, Fields, Run, Monitor } from "../components/Creator"

function Port({ id = "out", at = "50%", input = false, color }) {
  return (
    <Handle
      id={id}
      type={input ? "target" : "source"}
      position={input ? Position.Left : Position.Right}
      style={{ top: at, background: color }}
    />
  )
}
function Shell({ Icon, title, no, children }) {
  return (
    <section className={"nodebody node-" + no}>
      <div className="drag">
        <Icon />
        <b>{title}</b>
        <small>{no}</small>
        <GripHorizontal />
      </div>
      <div className="nodeinside nodrag nopan">{children}</div>
    </section>
  )
}
function ScriptNode() {
  return (
    <Shell title="镜头与声音" no="01" Icon={TextCursorInput}>
      <Prompt small />
      <Port color="#9ce8cd" />
    </Shell>
  )
}
function ImageNode() {
  return (
    <Shell title="首帧条件" no="02" Icon={ImageIcon}>
      <Mode />
      <ImagePicker small />
      <Port color="#ffbc7e" />
    </Shell>
  )
}
function RenderNode() {
  return (
    <Shell title="MAGI-2 Preview" no="03" Icon={SlidersHorizontal}>
      <div className="portitem">
        <Port input id="prompt" at="14%" color="#9ce8cd" />
        镜头描述
      </div>
      <div className="portitem">
        <Port input id="image" at="21%" color="#ffbc7e" />
        首帧图像 · 可选
      </div>
      <Fields />
      <Port color="#c7f981" />
    </Shell>
  )
}
function VideoNode() {
  return (
    <Shell title="输出监看" no="04" Icon={MonitorPlay}>
      <Port input id="video" color="#c7f981" />
      <Monitor node />
    </Shell>
  )
}
const types = { prompt: ScriptNode, image: ImageNode, render: RenderNode, monitor: VideoNode }
function Graph() {
  const { nodes, edges, connect, mode, resetLayout } = useStudio()
  const flow = useReactFlow()
  const change = useCallback(
    (changes) => useStudio.setState((s) => ({ nodes: applyNodeChanges(changes, s.nodes) })),
    [],
  )
  const edgeChange = useCallback(
    (changes) => useStudio.setState((s) => ({ edges: applyEdgeChanges(changes, s.edges) })),
    [],
  )
  const reset = () => {
    resetLayout()
    requestAnimationFrame(() => flow.fitView({ padding: 0.07, duration: 300 }))
  }
  const ed = edges.map((e) => ({
    ...e,
    animated: e.id !== "image" || mode === "image",
    style: {
      strokeWidth: 2,
      stroke:
        e.id === "image"
          ? mode === "image"
            ? "#e4a061"
            : "#454951"
          : e.id === "prompt"
            ? "#91d6bd"
            : "#b5da7c",
    },
  }))
  return (
    <main className="graph">
      <div className="graphtop">
        <div>
          <button className="quiet" onClick={reset}>
            <RotateCcw />
            恢复布局
          </button>
          <span>选中连线按 Delete 断开，拖动端口连接。灰线表示输入未启用。</span>
        </div>
        <Run compact />
      </div>
      <div className="flow">
        <ReactFlow
          colorMode="dark"
          nodes={nodes}
          edges={ed}
          onNodesChange={change}
          onEdgesChange={edgeChange}
          onConnect={connect}
          nodeTypes={types}
          fitView
          fitViewOptions={{ padding: 0.07, maxZoom: 1.2 }}
          minZoom={0.25}
          maxZoom={1.65}
          deleteKeyCode={["Delete", "Backspace"]}
          nodesConnectable
        >
          <Background color="#42434b" gap={22} size={1.1} />
          <Controls showInteractive={false} />
          <MiniMap
            pannable
            zoomable
            nodeColor="#545966"
            maskColor="#0e1015b0"
            style={{ height: 96, width: 150 }}
          />
        </ReactFlow>
      </div>
    </main>
  )
}
export default function Canvas() {
  return (
    <ReactFlowProvider>
      <Graph />
    </ReactFlowProvider>
  )
}
