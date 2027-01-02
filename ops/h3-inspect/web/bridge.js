// SPDX-License-Identifier: MIT
// Copyright 2027 820m-alt and h3-inspect contributors
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const CHANNEL = "duaaaan.h3.desk";
let dialog, frame, badge, busy = false;
function close() { if (dialog?.open) dialog.close(); }
async function savePrompt() {
  try {
    const { output } = await app.graphToPrompt();
    const kinds = Object.values(output).map(n => n.class_type);
    const task = kinds.includes("MiniMaxH3ImageToVideo") ? "i2v" :
      kinds.includes("MiniMaxH3ReferenceToVideo") ? "r2v" : "";
    if (!task || !kinds.includes("SaveVideo")) throw new Error("请先打开含 H3 和 SaveVideo 的原生画布。");
    const link = document.createElement("a");
    link.download = "h3-" + task + ".api.json";
    link.href = URL.createObjectURL(new Blob([JSON.stringify({prompt:output},null,2)],{type:"application/json"}));
    link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),30000);
    notify("已导出 · 未提交");
    close();
  } catch (err) {
    window.alert("无法导出 H3 API 图。" + String(err.message || "请检查依赖与输入").slice(0,140));
  }
}
function display() {
  if (!dialog) {
    dialog = document.createElement("dialog");
    dialog.setAttribute("aria-label", "MiniMax H3 创作台");
    dialog.style.cssText = "padding:0;background:#f5f6f3;color:#142925;min-width:0;width:min(1200px,95vw);height:min(92vh,1040px);max-width:96vw;max-height:95vh;border:0;border-radius:15px;box-shadow:0 24px 90px #0009";
    const top = document.createElement("div");
    top.style.cssText = "display:flex;align-items:center;justify-content:space-between;padding:6px 16px;font:13px/1.7 system-ui;background:#152832;color:white";
    const caption = document.createElement("span");
    caption.textContent = "MiniMax H3　/　原生 ComfyUI 画布";
    const x = document.createElement("button");
    x.textContent = "返回画布 ×";
    x.style.cssText = "cursor:pointer;border:none;border-radius:6px;background:#364951;padding:4px 12px;color:white";
    x.onclick = close;
    const save = x.cloneNode(false);
    save.textContent = "导出当前 H3 API";
    save.title = "保存当前原生画布的提示、选项和文件名，不含编辑器内尚未打开的草稿";
    save.onclick = savePrompt;
    top.append(caption, save, x);
    frame = document.createElement("iframe");
    frame.title = "H3 参数编辑";
    frame.style.cssText = "width:100%;height:calc(100% - 44px);border:none;background:white";
    frame.src = api.apiURL("/duaaaan-h3/index.html");
    dialog.append(top, frame);
    document.body.append(dialog);
  }
  if (!dialog.open) dialog.showModal();
}

function notify(label) {
  badge.textContent = label;
  setTimeout(() => {if (badge.textContent === label) badge.textContent = "H3 创作台";}, 6500);
}

async function receive(event) {
  if (!dialog?.open || !frame || event.origin !== location.origin ||
      event.source !== frame.contentWindow || event.data?.type !== "h3desk:open" || busy) return;
  busy = true;
  try {
    const graph = event.data.workflow;
    if (!Array.isArray(graph?.nodes) || ![8,41].includes(graph.nodes.length) ||
        !graph.nodes.some(n=> n.id===92 && n.type==="SaveVideo")) throw new Error("请重新载入本版工作流。");
    // Never clear a user's open document or run the graph. Use an empty tab.
    const current = () => app.rootGraph || app.graph;
    const empty = () => Array.isArray(current()?._nodes) && !current()._nodes.length &&
        !current()._groups?.length && !current()._links?.size &&
        !current().subgraphs?.size;
    if (!empty()) {
      const commands = app.extensionManager?.command;
      if (typeof commands?.execute === "function") await commands.execute("Comfy.NewBlankWorkflow");
      if (!empty()) throw new Error("请先保存工作，再新建空白画布。创作台会保留这次输入。");
    }
    // Let ComfyUI expand promoted subgraph ports and handle model checks.
    await app.loadGraphData(graph, true, true, "H3-" + (graph.nodes.length === 8 ? "首帧" : "双参考"));
    // Runtime LiteGraph node IDs may be strings. Check the native API representation,
    // including the H3 node inside the promoted I2V subgraph.
    const result = await app.graphToPrompt();
    const kinds = new Set(Object.values(result.output).map(n => n.class_type));
    const wanted = graph.nodes.length === 8 ? "MiniMaxH3ImageToVideo" : "MiniMaxH3ReferenceToVideo";
    if (!kinds.has("SaveVideo") || !kinds.has(wanted))
      throw new Error("原生执行图缺少 H3 或 SaveVideo 节点。请核对画布和节点版本。");
    close();
    notify("已打开 H3 画布 · 未提交");
  } catch (error) {
    frame.contentWindow.postMessage({type:"h3desk:error", error:String(error.message || "画布载入失败").slice(0,160)}, location.origin);
  } finally {
    busy = false;
  }
}

app.registerExtension({
  name: CHANNEL,
  commands: [{id:CHANNEL+".open",label:"MiniMax H3 创作台",function:display}],
  menuCommands: [{path:["Extensions"], commands:[CHANNEL+".open"]}],
  setup() {
    if (document.getElementById(CHANNEL)) return;
    badge = document.createElement("button");
    badge.id = CHANNEL;
    badge.type = "button";
    badge.textContent = "H3 创作台";
    badge.title = "打开 MiniMax H3 创作台";
    badge.style.cssText = "position:fixed;right:18px;bottom:68px;z-index:150;cursor:pointer;border:1px solid #255650;background:#113d38;border-radius:9px;padding:9px 13px;color:#fff;font:600 14px/1.35 system-ui;box-shadow:0 2px 12px #0004";
    badge.onclick = display;
    document.body.append(badge);
    window.addEventListener("message", receive);
  }
});
