import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { readFile } from "node:fs/promises";
import { setTimeout as delay } from "node:timers/promises";
import { join } from "node:path";

const profile = join(process.argv[2],"chrome-logo-profile");
const chrome = spawn("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", [
  "--headless", "--disable-gpu", "--disable-background-networking", "--no-first-run",
  "--no-default-browser-check", "--disable-extensions", "--remote-debugging-port=0",
  "--window-size=1280,720", "--user-data-dir="+profile, "about:blank"
], {stdio:"ignore"});

let socket;
try {
  let port;
  for (let i=0; i<24 && !port; i++) {
    try { port = Number((await readFile(join(profile,"DevToolsActivePort"),"utf8")).split("\n")[0]); }
    catch { await delay(220); }
  }
  assert.ok(port,"本地浏览器未启动");
  const pages = await (await fetch("http://127.0.0.1:"+port+"/json/list")).json();
  socket = new WebSocket(pages.find(p=>p.type==="page").webSocketDebuggerUrl);
  await new Promise((resolve,reject)=>{
    socket.addEventListener("open",resolve,{once:true});
    socket.addEventListener("error",reject,{once:true});
  });
  let seq=0;
  function cdp(method,params={}) {
    return new Promise((resolve,reject)=>{
      const id=++seq;
      const listener=event=>{
        const message=JSON.parse(event.data);
        if (message.id!==id)return;
        clearTimeout(timeout);
        socket.removeEventListener("message",listener);
        if(message.error)reject(Error(message.error.message));
        else resolve(message.result);
      };
      const timeout=setTimeout(()=>{socket.removeEventListener("message",listener);reject(Error(method+" 超时"));},4500);
      socket.addEventListener("message",listener);
      socket.send(JSON.stringify({id,method,params}));
    });
  }
  async function run(expression) {
    const out=await cdp("Runtime.evaluate",{expression,awaitPromise:true,returnByValue:true});
    if(out.exceptionDetails) throw Error(out.exceptionDetails.exception?.description);
    return out.result.value;
  }
  const results={};
  await cdp("Page.navigate",{url:process.argv[3]});await delay(680);
  const nav="Array.from(document.querySelectorAll('nav a'),a=>a.innerText.trim()).join('|')";
  const labels=[];
  for(const [langCode,label] of [['en','English'],['ja','日本語'],['ko','한국어'],['zh','中文']]){
    await run('go("settings")'); await delay(220);
    await run("[...document.querySelectorAll('.language-options button')].find(b=>b.textContent.includes("+JSON.stringify(label)+")).click()");
    await delay(230);
    const before=await run(nav);
    await cdp('Page.reload',{});await delay(480);
    const after=await run(nav);
    const code=await run('localStorage.getItem("locale")');
    results[label]={expect:'刷新前后导航相同，语言保留',actual:[code,before,after],ok:before.length>10&&before===after&&code===langCode};
    labels.push(after);
  }
  results['导航差异']={expect:4,actual:new Set(labels).size,ok:new Set(labels).size===4};
  const modes=[];
  for(const mode of ['tender','bid']){
    await run('swap("'+mode+'")');await delay(250);
    modes.push(await run("[localStorage.getItem('locale'),document.querySelectorAll('nav a').length]"));
  }
  results['切换两端']={expect:'保持中文，导航切换',actual:modes,ok:modes.every(x=>x[0]==='zh'&&x[1]>0)&&modes[0][1]!==modes[1][1]};
  await run('go("skills")');await delay(280);
  await run("[...document.querySelectorAll('button')].find(b=>b.textContent.includes('新建智能体')).click()");await delay(250);
  const ids=await run("(()=>{let a=document.querySelector('#wf-add');a.click();a.click();a.click();document.querySelectorAll('[data-wf-del]')[1].click();a.click();document.querySelector('[data-wf-move=\"2:-1\"]').click();return Array.from(document.querySelectorAll('.wf-step strong'),el=>el.textContent.match(/\\(([^)]+)\\)/)[1])})()");
  results['删中间节点后新增再上移']={expect:'3个唯一编号且原第三节点位于最后',actual:ids,ok:ids.length===3&&new Set(ids).size===3&&ids.at(-1)==='s3'};
  console.log(JSON.stringify(results));
} finally {socket?.close();chrome.kill('SIGTERM');}

