"""Start isolated local application, submit two lots and assert the report DOM."""
import os,sys
from pathlib import Path
src=Path(__file__).resolve().parents[1]/'标审工作台'
os.chdir(src)
sys.path.insert(0,str(src))
import os,sys,tempfile,subprocess,time,socket,urllib.request,pathlib
from pathlib import Path
with tempfile.TemporaryDirectory(prefix="bid-review-") as tmp:
    env={k:v for k,v in os.environ.items() if not k.startswith("BID_")}
    env.update(BID_DATA=tmp,PYTHONDONTWRITEBYTECODE="1",NO_PROXY="127.0.0.1,localhost")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=str(sock.getsockname()[1])
    base="http://127.0.0.1:"+port
    srv=subprocess.Popen([sys.executable,"-B","-m","uvicorn","app:app","--port",port,"--no-access-log","--log-level","error"],env=env)
    try:
        for i in range(60):
            if srv.poll() is not None: raise RuntimeError("server failed")
            try:
                urllib.request.urlopen(base,timeout=1).close()
                break
            except OSError:time.sleep(.1)
        else:raise RuntimeError('startup')
        from test_regression import make_client,form
        import json,uuid,io,http.server,threading,socketserver
        from docx import Document
        call,wait_job=make_client(base)
        def submit(kind,body,**fields):
            fname='case.txt' if isinstance(body,str) else 'case.docx'
            _,j=call('/jobs',form({'type':kind,'title':'复核'+uuid.uuid4().hex[:6],**fields},[('files',fname,body.encode() if isinstance(body,str) else body)]))
            return wait_job(j['id'])
        j=submit('strategy','项目名称：照明养护\n第一包\n最高限价：95万元。预算金额：100万元。开标时间：2030年3月10日10:00。投标截止时间：2030年3月10日09:30。\n第三章 评标标准\n技术方案60分；报价40分。\n第二包\n预算金额：300万元。最高限价：287万元。投标截止时间：2030年3月20日10:00。开标时间：2030年3月20日10:30。\n第三章 评标标准\n技术方案70分；报价30分。')
        orig=Path('../预审-独立挑战-v4.1/browser.mjs').read_text()
        browser=orig.split('  async function run(')[0]+r'''
          socket.addEventListener("message",e=>{const x=JSON.parse(e.data);if(x.method==="Runtime.exceptionThrown")console.log("JS exception",x.params.exceptionDetails.exception?.description?.slice(0,200))});
          await cdp("Runtime.enable");
          async function run(expression) {
            const out=await cdp("Runtime.evaluate",{expression,awaitPromise:true,returnByValue:true})
            if(out.exceptionDetails)throw new Error(out.exceptionDetails.exception?.description);
            return out.result.value;
          }
          await cdp("Page.navigate",{url:process.argv[3]});
          await delay(550);
          await run('go("report/'+process.argv[4]+'")');
          await delay(440);
          const facts=await run("Object.fromEntries(Array.from(document.querySelectorAll('.document-facts>div'), d=>[d.children[0].innerText,d.children[1].innerText]))");
          console.log(JSON.stringify(facts));
        } finally {socket?.close();chrome.kill("SIGTERM");}
        '''
        script=Path(tmp)/'ui.mjs'
        script.write_text(browser)
        rep=subprocess.run(['node',str(script),tmp,base,j['id']],timeout=25,check=True,capture_output=True,text=True)
        print(rep.stdout[-650:]);print(rep.stderr[-200:]);facts=json.loads(rep.stdout.strip())
        for field,a,b in [('最高限价','95万元','287万元'),('预算','100万元','300万元'),('递交截止','2030-03-10 09:30','2030-03-20 10:00'),('开标时间','2030-03-10 10:00','2030-03-20 10:30')]:
            assert facts[field]==f'第一包：{a} / 第二包：{b}',facts[field]
        Path('../预审-v4.2验收/浏览器双包实测.json').write_text(json.dumps(facts,ensure_ascii=False,indent=2))
        time.sleep(.4)
    finally:
        srv.terminate()
        srv.wait(timeout=8)
