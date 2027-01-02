/* SPDX-License-Identifier: MIT
 * Copyright 2027 820m-alt and h3-inspect contributors
 * Explicit single-job client of the local ComfyUI server. No queue on load.
 */
"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const say = s => { $("stage").textContent = s; };
  const input = id => $(id).value.trim();
  const regular = id => typeof id === "string" && /^[0-9a-f-]{36}$/i.test(id);
  const slot = "h3-desk/last/"+location.pathname;
  let ready = false, pending = false, running = false, last = null;
  let source, local = null, blobUrl, checkNo = 0, inspecting = false;
  const preset = $("prompt").value;
  const native = location.pathname.endsWith("/duaaaan-h3/quick.html");
  const opts = {mode:"same-origin",credentials:"same-origin",cache:"no-store",redirect:"error"};
  const ensure = (val, why) => { if (!val) throw new Error(why); };
  async function request(url, body, delay=18000) {
    const cfg = {...opts, signal:AbortSignal.timeout(delay)};
    if (body) {
      cfg.method = "POST";
      if (body instanceof FormData) cfg.body=body;
      else {
        cfg.headers = {"Content-Type":"application/json","X-H3-Desk":"1"};
        cfg.body = JSON.stringify(body);
      }
    }
    const res = await fetch(url,cfg);
    const value = await res.json().catch(()=>null);
    ensure(res.ok && value && !value.error,
      typeof value?.error==="string" ? value.error : "请求未通过（HTTP "+res.status+"）。请检查节点和终端日志。");
    return value;
  }
  function controls() {
    $("editor").disabled = pending;
    $("render").disabled = !ready || pending || running || inspecting;
    $("saveRecipe").disabled = !source || pending || inspecting;
    $("resume").disabled = pending || running;
  }
  function restorePicture() {
    ++checkNo; inspecting = false;
    if (blobUrl) URL.revokeObjectURL(blobUrl);
    blobUrl=null; local=null;
    $("picture").value="";
    $("still").src="boat.png";
    $("pictureTip").textContent="当前为示例纸船。可选自己的方形 PNG，建议主体居中。";
    controls();
  }
  async function selectPicture() {
    const file=$("picture").files[0];
    if (!file) return;
    const seq=++checkNo;
    inspecting=true;controls();
    try {
      ensure(file.size>24 && file.size<=16*1024*1024,"请选择 16 MiB 以内的 PNG。");
      const h=new DataView(await file.slice(0,24).arrayBuffer());
      ensure(h.getUint32(0)===0x89504e47 && h.getUint32(4)===0x0d0a1a0a &&
             h.getUint32(12)===0x49484452,"文件不是有效 PNG。");
      const w=h.getUint32(16), y=h.getUint32(20);
      ensure(w>0 && y>0 && w*y<=24000000 && w<=8192 && y<=8192,"图片尺寸过大或无效。");
      const image=await createImageBitmap(file);
      image.close();
      if (seq!==checkNo) return;
      const sum=await crypto.subtle.digest("SHA-256",await file.arrayBuffer());
      if (seq!==checkNo) return;
      const name="h3-"+Array.from(new Uint8Array(sum),n=>n.toString(16).padStart(2,"0")).join("").slice(0,32)+".png";
      if (blobUrl) URL.revokeObjectURL(blobUrl);
      local={file,name};
      $("still").src=blobUrl=URL.createObjectURL(file);
      $("pictureTip").textContent=w+" × "+y+(w===y?" · 将按方形生成。":" · 输出为方形，请留意裁切。")+" 请确认图片可分享，原文件可能含元数据。";
    } catch (err) {
      if (seq===checkNo) { restorePicture(); $("pictureTip").textContent="已恢复纸船示例。"+err.message; }
    } finally { if (seq===checkNo) { inspecting=false; controls(); } }
  }
  function recipe() {
    ensure(source,"尚未加载固定工作流。");
    const prompt=input("prompt"),seed=$("seed").valueAsNumber;
    ensure(prompt && prompt.length<=5000,"请先填写镜头描述。");
    ensure(Number.isSafeInteger(seed) && seed>=0,"请选择 0 至 9007199254740991 的整数种子。");
    const doc=JSON.parse(JSON.stringify(source)),p=doc.prompt;
    p["114"].inputs.image=local ? local.name : "h3-boat.png";
    p["105:15"].inputs.noise_seed=seed;
    for(const id of ["105:104","105:156"]) p[id].inputs.prompt=prompt;
    return doc;
  }
  async function compose(polish) {
    if(pending) return;
    const msg=s=>{ $("composeStatus").textContent=s; };
    try {
      const model=polish?input("model"):"";
      ensure(!polish||model,"请指定本机已加载的模型 ID。");
      const fields={subject:input("subject"),action_text:input("actionText"),camera:input("camera"),sound:input("sound")};
      ensure(fields.subject && fields.action_text,"请先填写主体和动作。");
      pending=true;controls();msg(polish?"正在润色…":"正在整理…");
      const out=await request("action",{action:"compose",...fields,model},52000);
      ensure(typeof out.prompt==="string"&&out.prompt.trim(),"未返回可用的文字。");
      $("prompt").value=out.prompt;
      msg(polish?"请核对动作、对白和声音。生成前请先卸载同卡文字服务。":"已整理为镜头描述，请核对文字。");
    }catch(e){msg(e.message+" 原稿已保留。");}
    finally{pending=false;controls();}
  }
  function save() {
    try {
      const doc=recipe();
      const link=document.createElement("a");
      link.href=URL.createObjectURL(new Blob([JSON.stringify(doc,null,2)],{type:"application/json"}));
      link.download="h3-24-"+$("seed").value+".api.json";
      document.body.append(link);link.click();link.remove();
      setTimeout(()=>URL.revokeObjectURL(link.href),15000);
      if(local) $("pictureTip").textContent="API 图不包含图片。运行前请把该 PNG 另存到 input/"+local.name;
    } catch(e){say(e.message);}
  }
  function present(value) {
    const pack=value.outputs?.["92"];
    const entries=[...(pack?.images||[]),...(pack?.gifs||[])];
    const item=entries[0],sub=item?.subfolder||"";
    ensure(entries.length===1 && item?.type==="output" && typeof item.filename==="string" &&
      !/[\/\\:\x00-\x1f]/.test(item.filename) && /\.mp4$/i.test(item.filename) &&
      typeof sub==="string" && (!sub || sub.split("/").every(t=>t && t!=="." && t!==".." && !/[\\:\x00-\x1f]/.test(t))),
      "未找到可预览的 MP4，请查看 ComfyUI 输出目录。");
    const src="/api/view?"+new URLSearchParams({type:"output",subfolder:sub,filename:item.filename});
    $("preview").src=src;$("preview").hidden=false;$("empty").hidden=true;
    $("download").href=src;$("download").download=item.filename;$("download").hidden=false;
    $("progress").value=100;
  }
  function elapsed() {
    const sec=Math.max(0,Math.floor((Date.now()-last.start)/1000));
    $("elapsed").textContent=String(Math.floor(sec/60)).padStart(2,"0")+":"+String(sec%60).padStart(2,"0");
  }
  function remember(data) {
    last=data;
    try {if (data) sessionStorage.setItem(slot,JSON.stringify(data)); else sessionStorage.removeItem(slot);}catch{}
  }
  async function follow() {
    if(!last||running) return;
    running=true;$("resume").hidden=true;controls();
    $("progress").removeAttribute("value");
    let misses=0;
    try {
      while(true) {
        elapsed();
        const history=await request("/api/history/"+last.id);
        const result=history[last.id];
        if (result) {
          if (result.status?.status_str!=="success") {
            remember(null);throw new Error("任务执行失败。请在 ComfyUI 历史中检查失败节点。");
          }
          const events=Object.fromEntries(result.status.messages||[]);
          const t=(events.execution_success?.timestamp-events.execution_start?.timestamp)/1000;
          if(Number.isFinite(t)&&t>=0) $("elapsed").textContent=t.toFixed(1)+" 秒";
          present(result);say("已完成 · 可播放或下载");break;
        }
        const q=await request("/api/queue");
        const active=q.queue_running?.some(x=>x[1]===last.id);
        const waiting=q.queue_pending?.some(x=>x[1]===last.id);
        if(!active&&!waiting) misses++; else misses=0;
        ensure(misses<3,"未在当前队列或历史中找到该任务，请核对输出目录。");
        say(active?"正在生成 · 请保持服务运行":waiting?"已排队":"正在读取结果…");
        await new Promise(resolve=>setTimeout(resolve,1700));
      }
    }catch(e){
      say(e.message+" 未自动重提。");$("progress").value=0;
      $("resume").hidden=!last;
    }finally{running=false;controls();}
  }
  async function submit() {
    if(pending||running||!ready||inspecting)return;
    let sent=false;
    try {
      const doc=recipe();
      pending=true;controls();
      say("正在核对队列…");
      const q=await request("/api/queue");
      ensure(q.queue_running?.length===0 && q.queue_pending?.length===0,"已有任务在执行，请稍后再试。");
      if(local){
        say("正在上传首帧…");
        const form=new FormData();
        form.append("image",local.file,local.name);form.append("type","input");
        const answer=await request("/api/upload/image",form,60000);
        ensure(answer.type==="input" && !answer.subfolder && /^h3-[a-f0-9]{32}( \(\d+\))?\.png$/.test(answer.name),
          "请检查上传返回的文件名。");
        doc.prompt["114"].inputs.image=answer.name;
        local.name=answer.name;
      }
      sent=true;
      const a=await request("/api/prompt",doc,60000);
      ensure(regular(a.prompt_id),"未收到有效的任务编号。");
      remember({id:a.prompt_id,start:Date.now()});
      $("preview").pause();$("preview").removeAttribute("src");$("preview").hidden=true;
      $("empty").hidden=false;$("download").hidden=true;
      $("resume").hidden=true;
      pending=false;await follow();
    }catch(e){
      say(e.message+(sent?" 请先核对原生队列，避免重复提交。":" 未提交任务。"));
    }finally{pending=false;controls();}
  }
  async function init() {
    try {
      const doc=await request("baseline.json"), p=doc.prompt;
      ensure(Object.keys(p).length===41 && p["105:126"].inputs.value===true &&
        p["105:125"].inputs.value===8 && p["105:111"].inputs.value===5 &&
        p["115"].inputs.megapixels===0.4 && p["105:15"].inputs.noise_seed===3021 &&
        p["105:104"].inputs.prompt===preset && p["105:156"].inputs.prompt===preset,"请核对示例图与程序版本。");
      source=doc;
      const data=await request("action",{action:"status",template:"i2v",backbone:"int8",encoder:"nvfp4"});
      $("polish").hidden=!data.llm;
      const num=data.models?.items?.filter(x=>["verified","size_only"].includes(x.status)).length||0;
      $("inventory").textContent="模型尺寸匹配 "+num+" / 6 · 42.72 GB";
      if(!native || !data.connected){
        $("hardware").textContent="编辑模式 · 可整理文案和保存 API 图";
        say("请用 h3 start24 启动本机显卡，再打开快捷页。");return;
      }
      const stats=await request("/api/system_stats");
      const devices=stats.devices||[],device=devices[0];
      $("hardware").textContent=device?.name||"未识别计算设备";
      const args=stats.system?.argv||[];
      ensure(devices.length===1 && device.type==="cuda","快捷页仅用于单卡 CUDA 工作区。");
      ensure(args.includes("--use-pytorch-cross-attention") && args.includes("--cache-none"),
        "请使用 h3 start24 的 PyTorch 注意力和独立工作区。");
      ensure(data.quick24===true,"当前工作区未开启快捷模式，请用 h3 start24。");
      ensure(num===6 && data.missing_nodes?.length===0,"模型或节点不全，请检查更多参数页。");
      ready=true;say("准备就绪 · 点击生成才使用算力");
      try {
        const old=JSON.parse(sessionStorage.getItem(slot));
        if(regular(old?.id) && Number.isSafeInteger(old.start)) {
          last=old;$("resume").hidden=false;say("此标签页有上次任务，可继续查看");
        }
      } catch{}
    } catch(e){say(e.message);}
    finally{controls();}
  }
  $("picture").onchange=selectPicture;
  $("resetPicture").onclick=restorePicture;
  $("preset").onclick=()=>{restorePicture();$("prompt").value=preset;$("seed").value="3021";};
  $("compose").onclick=()=>compose(false);
  $("polish").onclick=()=>compose(true);
  $("saveRecipe").onclick=save;
  $("render").onclick=submit;
  $("resume").onclick=follow;
  $("preview").onerror=()=>{if(!$("preview").hidden)say("浏览器无法预览，可下载 MP4 检查。");};
  controls();init();
})();
