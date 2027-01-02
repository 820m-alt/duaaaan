/* SPDX-License-Identifier: MIT */
"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const state = {template: "i2v", connected: false, llm: false, busy: false, statusId: 0};
  const drafts = new Map();
  const exampleBackup = new Map();
  const fields = ["image", "image2", "subject", "actionText", "camera", "sound", "prompt",
                  "backbone", "encoder", "aspect", "megapixels", "duration", "seed", "turbo", "windows", "contextLength", "contextOverlap"];
  const parts = ["subject", "actionText", "camera", "sound"];
  let undo = null;
  let pendingPrompt = false;
  let openingError = 0;

  function show(id, text, tone = "") {
    const box = $(id);
    box.textContent = text;
    box.dataset.tone = tone;
    box.hidden = !text;
  }
  function read(id) {
    return $(id).value.trim();
  }
  function setBusy(value) {
    state.busy = value;
    $("editor").disabled = value;
    $("refresh").disabled = value;
    $("desk").setAttribute("aria-busy", String(value));
  }
  async function api(payload, timeout = 18000) {
    const ctrl = new AbortController();
    const clock = setTimeout(() => ctrl.abort(), timeout);
    try {
      const res = await fetch("action", {
        method: "POST", mode: "same-origin", credentials: "same-origin",
        cache: "no-store", redirect: "error", signal: ctrl.signal,
        headers: {"X-H3-Desk": "1", "Content-Type": "application/json"},
        body: JSON.stringify(payload)
      });
      const data = await res.json().catch(() => null);
      if (res.status !== 200 || !data || typeof data !== "object") {
        throw new Error(data?.error || "服务返回异常，HTTP " + res.status);
      }
      if (data.error) throw new Error(data.error);
      return data;
    } catch (err) {
      if (err.name === "AbortError") throw new Error("请求超时，请确认本机服务状态后再试。");
      if (err instanceof TypeError) throw new Error("无法连接本机助手，请从启动工具提供的网址打开此页。");
      throw err;
    } finally {
      clearTimeout(clock);
    }
  }

  function qwenPanel(open) {
    $("qwen").hidden = !(state.llm && open);
    $("toggleQwen").hidden = !state.llm;
    $("toggleQwen").setAttribute("aria-expanded", String(!$("qwen").hidden));
    if (!state.llm) $("model").value = "";
  }
  function addItem(container, text, detail, tone) {
    const li = document.createElement("li");
    const span = document.createElement("span");
    span.textContent = text;
    li.append(span);
    if (detail) {
      const value = document.createElement("span");
      value.textContent = detail;
      value.dataset.tone = tone || "";
      li.append(value);
    }
    $(container).append(li);
  }
  function displayModels(models) {
    $("modelList").replaceChildren();
    $("modelTotal").textContent = "";
    const items = models?.items;
    if (!Array.isArray(items) || !items.length) {
      show("modelSummary", "未获取本机模型清单");
      addItem("modelList", "请在启动时指定模型目录，再核对模板所需文件。");
      return;
    }
    const matched = item => item.status === "verified" || item.status === "size_only";
    const n = items.filter(matched).length;
    show("modelSummary", "文件尺寸匹配 " + n + " / " + items.length +
         (n < items.length ? " · 需检查 " + (items.length - n) + " 项" : ""), n === items.length ? "good" : "warn");
    const labels = new Map([
      ["verified", "已校验"], ["size_only", "仅尺寸相符"], ["missing", "缺失"], ["not_found", "缺失"],
      ["wrong_size", "尺寸不符"], ["size_mismatch", "尺寸不符"], ["wrong_hash", "摘要不符"],
      ["hash_mismatch", "摘要不符"], ["unreadable", "无法读取"], ["not_regular", "非常规文件"],
      ["changed", "校验时变化"]
    ]);
    if (Number.isFinite(models.total_bytes) && models.total_bytes > 0) {
      $("modelTotal").textContent = "清单 " + (models.total_bytes / 2 ** 30).toFixed(2) + " GiB";
    }
    for (const item of items) {
      const size = Number.isFinite(item.bytes) ? " · " + (item.bytes / 2 ** 30).toFixed(2) + " GiB" : "";
      addItem("modelList", (item.path || "未命名文件") + size,
              labels.get(item.status) || "待核对", matched(item) ? "good" : "warn");
    }
  }
  function displayNodes(names) {
    $("nodeList").replaceChildren();
    if (!state.connected || !Array.isArray(names)) {
      show("nodeSummary", "节点注册情况未知");
      addItem("nodeList", "连接原生 ComfyUI 后再刷新检查。");
    } else if (names.length) {
      show("nodeSummary", "缺少 " + names.length + " 种节点", "warn");
      for (const name of names) addItem("nodeList", name, "缺少", "warn");
    } else {
      show("nodeSummary", "未发现缺少的节点", "good");
      addItem("nodeList", "仅检查节点名称，仍需核对节点版本、权重与实际连线。");
    }
  }
  function quant() {
    return {backbone: $("backbone").value, encoder: $("encoder").value};
  }
  async function status() {
    const serial = ++state.statusId;
    show("quantHint", "核对模型文件中…");
    state.connected = state.llm = false;
    $("open").hidden = true;
    $("gotoQuick").hidden = true;
    $("toggleQwen").hidden = $("qwen").hidden = true;
    $("refresh").disabled = true;
    show("engine", "正在检查引擎");
    show("checkError", "");
    show("modelSummary", "正在检查模型清单");
    show("nodeSummary", "正在检查节点");
    $("modelList").replaceChildren();
    $("nodeList").replaceChildren();
    $("modelTotal").textContent = "";
    try {
      const data = await api({action: "status", template: state.template, ...quant()});
      if (serial !== state.statusId) return;
      state.connected = data.connected === true;
      state.llm = data.llm === true;
      $("gotoQuick").hidden = !data.quick24;
      show("engine", state.connected ? "ComfyUI 已连接" : "ComfyUI 未连接", state.connected ? "good" : "");
      const size = (data.disk_bytes/1e9).toFixed(2);
      show("quantHint", (data.reference_pair ? (state.template==="i2v"?"24 / 32 GB 首帧实测组合":"32 GB 双参考实测组合") : "实验组合，未验证显存、效果或 LoRA 兼容性") +
          "。六件文件约 " + size + " GB，指磁盘用量。切换只改引用，不会下载或转换权重。",
          data.reference_pair ? "" : "warn");
      displayModels(data.models);
      displayNodes(data.missing_nodes);
      $("open").hidden = !(window.parent !== window && state.connected);
    } catch (err) {
      if (serial !== state.statusId) return;
      show("engine", "暂未获取状态", "warn");
      show("quantHint", "未获取组合信息，请手动核对文件。", "warn");
      show("checkError", err.message, "warn");
      displayModels(null);
      displayNodes(null);
    } finally {
      if (serial === state.statusId) {
        qwenPanel(false);
        $("refresh").disabled = state.busy;
      }
    }
  }

  function defaults() {
    $("backbone").value = "int8";
    $("encoder").value = "nvfp4";
    $("aspect").value = state.template === "i2v" ? "1:1" : "16:9";
    $("megapixels").value = "0.4";
    $("duration").value = "5";
    $("seed").value = "";
    $("turbo").checked = $("windows").checked = false;
    $("contextLength").value = "124";
    $("contextOverlap").value = "39";
    update();
  }
  function currentDraft() {
    return {
      data: fields.map(id => $(id).type === "checkbox" ? $(id).checked : $(id).value),
      undo, pendingPrompt, sample: !$("exampleHint").hidden
    };
  }
  function restore(draft) {
    defaults();
    if (draft) fields.forEach((id, i) => {
      if ($(id).type === "checkbox") $(id).checked = draft.data[i];
      else $(id).value = draft.data[i];
    });
    else for (const id of ["image", "image2", ...parts, "prompt"]) $(id).value = "";
    undo = draft?.undo ?? null;
    pendingPrompt = draft?.pendingPrompt ?? false;
    $("exampleHint").hidden = !draft?.sample;
    $("example").textContent = draft?.sample ? "撤销示例" : "填入示例";
    show("composeStatus", "");
    show("buildStatus", "");
    update();
  }
  function choose(template) {
    if (state.busy || template === state.template) return;
    drafts.set(state.template, currentDraft());
    state.template = template;
    const ref = template === "r2v";
    $("i2v").setAttribute("aria-pressed", String(!ref));
    $("r2v").setAttribute("aria-pressed", String(ref));
    $("imageLabel").textContent = ref ? "参考图 1 文件名" : "首帧文件名";
    $("image2Field").hidden = $("lake").hidden = $("saveLake").hidden = $("r2vTip").hidden = !ref;
    $("i2vTip").hidden = ref;
    $("profile24").hidden = ref;
    document.querySelector(".pictures").classList.toggle("double", ref);
    $("saveBoat").textContent = ref ? "保存参考图 1" : "保存示例图";
    $("sampleText").textContent = ref ? "用图 1 的纸船和图 2 的湖景组成一个镜头。" : "纸船缓缓漂过，镜头贴近水面跟随。";
    $("turboHelp").textContent = "启用专用 LoRA，将 20 步切换为 " + (ref ? 4 : 8) + " 步。";
    $("requirements").open = $("plugins").open = false;
    restore(drafts.get(template));
    status();
  }
  function update() {
    const [w, h] = $("aspect").value.split(":").map(Number);
    const mp = $("megapixels").valueAsNumber;
    const seconds = $("duration").valueAsNumber;
    const scale = Math.sqrt(mp * 1024 * 1024 / (w * h));
    $("dimensions").textContent = mp >= 0.1 && mp <= 1
      ? (Math.round(w * scale / 32) * 32) + " × " + (Math.round(h * scale / 32) * 32)
      : "检查目标像素";
    const frames = Math.ceil((Math.round(seconds * 24) - 5) / 17) * 17 + 5;
    $("timing").textContent = seconds >= 4 && seconds <= 15
      ? frames + " 帧 · 24 fps · 约 " + (frames / 24).toFixed(2) + " 秒" : "检查时长";
    $("contexts").hidden = !$("windows").checked;
    $("contextLength").disabled = $("contextOverlap").disabled = !$("windows").checked;
    $("undoPrompt").hidden = undo === null;
    $("count").textContent = $("prompt").value.length + " / 5000";
    $("copy").disabled = !read("prompt");
    $("promptHint").textContent = pendingPrompt ? "上方分项已改动，点击整理才会写入最终提示词。" : "只把这里的文字写入画布，可直接编辑。";
    $("promptHint").dataset.tone = pendingPrompt ? "warn" : "";
  }
  function need(id, message) {
    $(id).focus();
    throw new Error(message);
  }
  async function compose(localModel) {
    if (state.busy) return;
    try {
      if (!read("subject")) need("subject", "整理文案前请填写主体。");
      if (!read("actionText")) need("actionText", "请补充主体的动作。");
      const model = localModel ? read("model") : "";
      if (localModel && (!state.llm || !model)) need("model", "请输入本机已加载的模型 ID。");
      setBusy(true);
      show("composeStatus", model ? "正在请求本机文字模型…" : "正在离线整理…");
      const data = await api({action: "compose", subject: read("subject"), action_text: read("actionText"),
                              camera: read("camera"), sound: read("sound"), model}, model ? 52000 : 18000);
      if (typeof data.prompt !== "string" || !data.prompt.trim()) throw new Error("服务未返回有效文案，原稿已保留。");
      undo = $("prompt").value;
      $("prompt").value = data.prompt;
      pendingPrompt = false;
      show("composeStatus", "已保留整理前的原稿。请核对运动方向、机位、对白与参考图标签，确认后再导出。");
      show("buildStatus", "");
      update();
    } catch (err) {
      show("composeStatus", err.message + " 原稿已保留。", "warn");
    } finally {
      setBusy(false);
    }
  }
  function options() {
    if (!$("desk").reportValidity()) throw new Error("请检查带提示的字段。");
    const result = {
      aspect: $("aspect").value,
      megapixels: $("megapixels").valueAsNumber,
      duration: $("duration").valueAsNumber,
      turbo: $("turbo").checked,
      context_windows: $("windows").checked
    };
    if (!Number.isFinite(result.megapixels)) need("megapixels", "请输入目标像素，范围为 0.1 至 1.0 MP。");
    if (!Number.isFinite(result.duration)) need("duration", "请输入时长，范围为 4 至 15 秒。");
    if (read("seed")) {
      const seed = Number(read("seed"));
      if (!Number.isSafeInteger(seed) || seed < 0) need("seed", "种子须为 0 至 9007199254740991 的整数。");
      result.seed = seed;
    }
    if (result.context_windows) {
      result.context_length = $("contextLength").valueAsNumber;
      result.context_overlap = $("contextOverlap").valueAsNumber;
      if (!Number.isInteger(result.context_length)) need("contextLength", "请填写窗口长度。");
      if (!Number.isInteger(result.context_overlap) || result.context_overlap >= result.context_length)
        need("contextOverlap", "请填写小于窗口长度的重叠帧数。");
    }
    if (read("image")) result.image = read("image");
    if (state.template === "r2v" && read("image2")) result.image2 = read("image2");
    if (read("prompt")) result.prompt = read("prompt");
    if (!result.prompt && pendingPrompt) need("prompt", "分项还没有写入提示词。请先离线整理，或直接填写最终提示词。");
    return result;
  }
  function save(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  }
  async function build(open) {
    if (state.busy || (open && (!state.connected || window.parent === window))) return;
    const initial = openingError;
    try {
      const payload = {action: "build", template: state.template, ...quant(), options: options()};
      setBusy(true);
      show("buildStatus", "正在生成原生画布…");
      const {workflow} = await api(payload);
      if (!workflow || !Array.isArray(workflow.nodes) || !Array.isArray(workflow.links))
        throw new Error("服务未返回完整的原生画布。");
      if (open) {
        if (window.parent === window || !state.connected) throw new Error("请连接 ComfyUI 后重试。");
        window.parent.postMessage({type: "h3desk:open", workflow}, location.origin);
      } else {
        const data = JSON.stringify(workflow, null, 2) + "\n";
        save(new Blob([data], {type: "application/json;charset=utf-8"}), "MiniMax-H3-" + state.template.toUpperCase() + ".json");
      }
      const needsImage = !payload.options.image || (state.template === "r2v" && !payload.options.image2);
      if (initial === openingError) {
        show("buildStatus", (open ? "已发送至父画布，请到 ComfyUI 确认。" : "已生成 JSON，请确认浏览器下载。") +
          "未排队。" + (needsImage ? "有图片名留空，运行前请在原生节点换图。" : "") +
          (!payload.options.prompt ? "已保留模板示例提示词。" : ""));
      }
    } catch (err) {
      show("buildStatus", err.message, "warn");
    } finally {
      setBusy(false);
    }
  }
  window.addEventListener("message", event => {
    if (window.parent === window || event.origin !== location.origin || event.source !== window.parent) return;
    if (event.data?.type === "h3desk:error") {
      openingError++;
      show("buildStatus", "父画布未能打开。" + (typeof event.data.error === "string" ? event.data.error : "请下载 JSON 手动打开。"), "warn");
    }
  });
  // Local illustration only. A PNG is written only on an explicit download click.
  function illustrate(id, withBoat) {
    const c = $(id).getContext("2d");
    if (!c) return;
    const shape = (points, fill) => {
      c.beginPath();
      points.forEach(([x, y], i) => i ? c.lineTo(x, y) : c.moveTo(x, y));
      c.closePath();
      c.fillStyle = fill;
      c.fill();
    };
    const stroke = (x, y, w, color, thick = 3) => {
      c.beginPath();
      c.moveTo(x, y);
      c.lineTo(x + w, y);
      c.strokeStyle = color;
      c.lineWidth = thick;
      c.lineCap = "round";
      c.stroke();
    };
    let seed = 2718;
    const rnd = () => {
      seed = (seed * 16807) % 2147483647;
      return seed / 2147483647;
    };
    const sky = c.createLinearGradient(0, 0, 0, 570);
    sky.addColorStop(0, "#87bfc5");
    sky.addColorStop(.72, "#ffdbb2");
    sky.addColorStop(1, "#fff1cf");
    c.fillStyle = sky;
    c.fillRect(0, 0, 1024, 1024);
    c.fillStyle = "#fff2bd";
    c.beginPath();
    c.arc(720, 243, 104, 0, Math.PI * 2);
    c.fill();
    for (let j = 0; j < 25; j++) stroke(rnd() * 910, 48 + rnd() * 355, 20 + rnd() * 250, "#fff6d747", 2 + rnd() * 7);
    const mountain = (pts, color) => {
      const skyline = [];
      for (let j = 1; j < pts.length; j++) {
        const [a, b] = pts[j - 1], [x, y] = pts[j];
        for (let k = 0; k < 40; k++) {
          const t = k / 40;
          skyline.push([a + t * (x - a), b + t * (y - b) + rnd() * 5 + Math.sin(t * 12) * 5]);
        }
      }
      shape([...skyline, [1030, 615], [-10, 615]], color);
    };
    mountain([[-10, 266], [103, 308], [242, 242], [336, 292], [460, 195], [627, 373], [832, 293], [1040, 175]], "#96aa9d");
    mountain([[-10, 195], [120, 267], [260, 325], [374, 315], [577, 433], [720, 425], [841, 378], [1040, 320]], "#69969a");
    mountain([[-10, 340], [210, 412], [397, 442], [616, 536], [826, 430], [1040, 383]], "#337477");
    mountain([[-10, 416], [200, 460], [344, 545], [510, 582], [676, 555], [836, 516], [1040, 430]], "#18555a");
    const water = c.createLinearGradient(0, 560, 0, 1024);
    water.addColorStop(0, "#95c2b8");
    water.addColorStop(1, "#166771");
    c.fillStyle = water;
    c.fillRect(0, 560, 1024, 464);
    for (let i = 0; i < 330; i++) {
      const y = 565 + rnd() * 451;
      stroke(rnd() * 1060 - 85, y, 4 + rnd() * 110, i % 3 === 0 ? "#fdf6ca57" : "#0c586837", 1 + rnd() * 5);
      if (i % 3 === 0) stroke(700 + (rnd() - .5) * ((y - 500) * .58) - rnd() * 70, y, 10 + rnd() * 80, "#ffdda089", 1 + rnd() * 6);
    }
    if (!withBoat) return;
    c.fillStyle = "#0c4c55a1";
    c.beginPath();
    c.ellipse(486, 807, 246, 12, -.025, 0, Math.PI * 2);
    c.fill();
    shape([[148, 621], [412, 719], [811, 603], [652, 796], [321, 808]], "#c5451c");
    shape([[148, 621], [485, 691], [542, 751], [321, 808]], "#ed6a28");
    shape([[336, 713], [468, 487], [661, 712]], "#ffbc66");
    shape([[468, 487], [484, 766], [661, 712]], "#df551d");
    shape([[148, 621], [566, 777], [321, 808]], "#ff9b43");
    shape([[321, 808], [811, 603], [652, 796]], "#fa7128");
    shape([[321, 808], [811, 603], [750, 651]], "#ffbd65");
    for (let i = 0; i < 30; i++) stroke(295 + rnd() * 295, 823 + rnd() * 90, 5 + rnd() * 85, "#ff994761", 1 + rnd() * 5);
    stroke(203, 810, 95, "#d9ebc4c7");
    stroke(650, 801, 140, "#d9ebc4c7");
  }
  function saveSample(id) {
    $(id).toBlob(blob => {
      if (blob) {
        save(blob, "h3-" + id + ".png");
        show("composeStatus", "请将 h3-" + id + ".png 放入 ComfyUI 的 input 目录，或在 Load Image 节点选图。");
      } else show("composeStatus", "无法保存示例图，可改用自己的图片。", "warn");
    }, "image/png");
  }
  function example() {
    if (!$("exampleHint").hidden) {
      restore(exampleBackup.get(state.template));
      exampleBackup.delete(state.template);
      return;
    }
    const ref = state.template === "r2v";
    exampleBackup.set(state.template, currentDraft());
    $("image").value = "h3-boat.png";
    if (ref) $("image2").value = "h3-lake.png";
    $("subject").value = ref ? "<Picture 1> 中的橙色纸船漂在 <Picture 2> 的晨雾湖面上" : "清晨，湖面上的橙色纸船";
    $("actionText").value = "从画面左侧缓缓向右漂，船尾留下两道细小的涟漪";
    $("camera").value = "镜头贴近水面平稳向右跟随，远山保持在背景里";
    $("sound").value = "只听见水波轻轻拍打船身，没有人声或配乐";
    $("prompt").value = $("subject").value + "，" + $("actionText").value + "。" + $("camera").value + "。" + $("sound").value + "。";
    $("exampleHint").hidden = false;
    $("example").textContent = "撤销示例";
    pendingPrompt = false;
    undo = null;
    show("composeStatus", "");
    show("buildStatus", "");
    update();
  }
  async function copyPrompt() {
    const text = $("prompt").value;
    if (!text.trim()) return;
    try {
      await navigator.clipboard.writeText(text);
      show("composeStatus", "已复制最终提示词。");
    } catch {
      $("prompt").focus();
      $("prompt").select();
      show("composeStatus", "已选中最终提示词，请手动复制。");
    }
  }
  $("desk").addEventListener("submit", e => e.preventDefault());
  $("desk").addEventListener("input", e => {
    if (parts.includes(e.target.id)) pendingPrompt = parts.some(key => !!read(key));
    if (e.target.id === "prompt") pendingPrompt = false;
    show("buildStatus", "");
    show("composeStatus", "");
    update();
  });
  ["backbone", "encoder"].forEach(name => $(name).addEventListener("change", status));
  $("refresh").addEventListener("click", status);
  $("i2v").addEventListener("click", () => choose("i2v"));
  $("r2v").addEventListener("click", () => choose("r2v"));
  $("toggleQwen").addEventListener("click", () => qwenPanel($("qwen").hidden));
  $("compose").addEventListener("click", () => compose(false));
  $("polish").addEventListener("click", () => compose(true));
  $("undoPrompt").addEventListener("click", () => {
    if (undo === null) return;
    $("prompt").value = undo;
    undo = null;
    pendingPrompt = !read("prompt") && parts.some(key => !!read(key));
    show("composeStatus", "已恢复整理前的提示词。");
    show("buildStatus", "");
    update();
  });
  $("copy").addEventListener("click", copyPrompt);
  $("example").addEventListener("click", () => {example(); status();});
  $("saveBoat").addEventListener("click", () => saveSample("boat"));
  $("saveLake").addEventListener("click", () => saveSample("lake"));
  $("profile24").addEventListener("click", () => {
    if (state.busy || state.template!=="i2v") return;
    if (!read("image") && !read("prompt") && !parts.some(id=>read(id))) example();
    defaults();
    $("seed").value="3021";$("turbo").checked=true;
    update();status();
    show("buildStatus","已套用首帧配方，保留当前图文。方形，0.4 MP，5 秒，Turbo 8 步。没有提交任务。");
  });
  $("defaults").addEventListener("click", () => {defaults(); status(); show("buildStatus", "")});
  $("download").addEventListener("click", () => build(false));
  $("open").addEventListener("click", () => build(true));
  restore();
  status();
  illustrate("boat", true);
  illustrate("lake", false);
})();
