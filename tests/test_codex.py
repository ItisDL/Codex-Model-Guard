"""Real Codex CLI, local Responses fixture, temporary hook definitions and no account."""
from __future__ import annotations
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PLUGIN = Path(__file__).resolve().parents[1]/"plugins/codex-model-guard"
SCRIPTS = PLUGIN/"runtime/codex-model-guard/scripts"
sys.path.insert(0,str(SCRIPTS))
sys.path.insert(0,str(PLUGIN/"runtime/codex-nerfed-win"))


def fixture_hook():
    # The fixture arms the guard for the real, previously unknown session + turn.
    import guard as g
    event = json.load(sys.stdin)
    tid, turn, name = event["session_id"],event["turn_id"],event["hook_event_name"]
    assert g.valid_id(tid) and g.valid_id(turn) and name in g.EVENTS
    assert (g.HOME/"fixture").is_file()
    marker = g.ROOT/name
    if marker.exists():
        return
    job = dict(id=tid,turn=turn,model="gpt-5.6-sol",provider="loopback",name="fixture")
    state = g.transition({},job,dict(action="OUTSIDE"))
    g.save(g.statefile(tid),dict(state,generation="fixture"))
    g.save(marker,{"model":event.get("model"),"has_agent":bool(event.get("agent_id"))})
    g.WAIT_LIMIT = 12
    g.gate(event)
    g.save(g.ROOT/(name+".done"),{"done":True})


class Fixture(BaseHTTPRequestHandler):
    def log_message(self,*_):
        pass

    def do_POST(self):
        if not self.path.endswith("/responses"):
            self.send_error(404)
            return
        self.rfile.read(int(self.headers.get("Content-Length",0)))
        self.server.arrivals.append(time.monotonic())
        i=len(self.server.arrivals)
        if i>2:
            self.send_error(400)
            return
        item = (dict(id="fc_1",type="function_call",name="exec_command",call_id="call_fixture",
                     arguments=json.dumps({"cmd":"echo guard-fixture"})) if i==1 else
                dict(id="msg_2",type="message",role="assistant",content=[dict(type="output_text",text="OK")]))
        events=[dict(type="response.created",response={"id":f"resp_{i}"}),
                dict(type="response.output_item.done",output_index=0,item=item),
                dict(type="response.completed",response={"id":f"resp_{i}","status":"completed","output":[item]})]
        body="".join("event: "+e["type"]+"\ndata: "+json.dumps(e)+"\n\n" for e in events).encode()
        self.send_response(200)
        self.send_header("Content-Type","text/event-stream")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run(home, server):
    import codex_appserver
    exe = shutil.which("codex")
    assert exe, "Install the Codex CLI first"
    # No account, project config, real provider credentials or parent proxy settings.
    env={k:v for k,v in os.environ.items() if k.upper() in
         ("PATH","SYSTEMROOT","TEMP","TMP","TMPDIR","COMSPEC","PATHEXT","WINDIR","SYSTEMDRIVE","LOCALAPPDATA","APPDATA","LANG")}
    env.update(CODEX_HOME=str(home),HOME=str(home),USERPROFILE=str(home),NO_PROXY="127.0.0.1,localhost",
               GIT_ALLOW_PROTOCOL="file",PYTHONUTF8="1",TERM="dumb")
    (home/"fixture").touch()
    (home/"model-guard").mkdir()
    root=home/"model-guard"
    (root/"enabled.json").write_text('{"generation":"fixture"}')
    work=home/"work"
    work.mkdir()
    args=[sys.executable,"-I","-B","-X","utf8",str(Path(__file__).resolve()),"fixture-hook"]
    command=subprocess.list2cmdline(args) if os.name=="nt" else shlex.join(args)
    names=("PreModelRequest","PreToolUse")
    (home/"hooks.json").write_text(json.dumps({"hooks":{n:[{"hooks":[{"type":"command","command":command,
        "timeout":20}]}] for n in names}}),encoding="utf-8")
    config=home/"config.toml"
    config.write_text(f'''model_provider = "loopback"
model = "gpt-5.6-sol"
approval_policy = "never"
sandbox_mode = "read-only"
[features]
hooks = true
plugins = false
incremental_tools = false
unified_exec = true
[model_providers.loopback]
name = "Loopback test only"
base_url = "http://127.0.0.1:{server.server_port}/v1"
wire_api = "responses"
request_max_retries = 0
stream_max_retries = 0
''',encoding="utf-8")
    # Approve only the exact two test commands under the disposable, empty test home.
    app=codex_appserver.AppServer(exe,env=env,hooks_enabled=True)
    try:
        app.initialize()
        groups=app.request("hooks/list",{},20)["data"]
        selected=[h for group in groups for h in group.get("hooks",[])
                  if h.get("command")==command and h.get("source")=="user" and
                  Path(h["sourcePath"]).resolve()==(home/"hooks.json").resolve()]
        assert len(selected)==2 and len({h["eventName"] for h in selected})==2
        with config.open("a",encoding="utf-8") as file:
            for h in selected:
                file.write('\n[hooks.state.'+json.dumps(h["key"])+']\nenabled = true\ntrusted_hash = '+json.dumps(h["currentHash"])+'\n')
    finally:
        app.close()
    argv=[exe,"exec","--skip-git-repo-check","--ephemeral","--json","Return OK."]
    if os.name=="nt" and exe.lower().endswith(".cmd"):
        argv=["cmd.exe","/c",*argv]
    proc=subprocess.Popen(argv,cwd=work,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding="utf-8",errors="replace")
    try:
        for index,name in enumerate(names):
            end=time.monotonic()+25
            while time.monotonic()<end and proc.poll() is None:
                stamps=list((root/"waiting").glob("*.json"))
                if stamps and json.loads(stamps[0].read_bytes()).get("hook")==name:
                    break
                time.sleep(.05)
            else:
                status={p.name:json.loads(p.read_bytes()) for p in root.glob("Pre*")}
                raise AssertionError((name,"no acknowledgement",status,len(server.arrivals)))
            time.sleep(.35)
            assert proc.poll() is None and not (root/(name+".done")).exists()
            assert len(server.arrivals)==index,(name,"advanced while held",len(server.arrivals))
            state=root/"threads"/stamps[0].name
            result=json.loads(state.read_bytes())
            assert result["held"]
            import guard as g
            job={k:result[k] for k in ("id","turn","name","model","provider")}
            good=g.transition(result,job,dict(action="IN_FAMILY"),cfg=dict(auto=True,overrides={},normal=30,paused=10))
            assert good["change"]=="RESUME" and not good["held"]
            g.save(state,dict(good,generation="fixture"))
            print(name,"acknowledged, waited and released")
        output,err=proc.communicate(timeout=25)
        assert all((root/(name+".done")).is_file() for name in names)
        assert proc.returncode==0 and len(server.arrivals)==2 and "OK" in output,(proc.returncode,len(server.arrivals),err[-600:],output[-600:])
    finally:
        if proc.poll() is None:
            proc.kill()
        out,err=proc.communicate(timeout=25)
        if proc.returncode or not (root/"PreToolUse.done").exists():
            print(err[-700:],out[-800:])


if __name__=="__main__":
    if sys.argv[1:]==["fixture-hook"]:
        fixture_hook()
    else:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder,ThreadingHTTPServer(("127.0.0.1",0),Fixture) as server:
            server.arrivals=[]
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                run(Path(folder).resolve(),server)
            finally:
                server.shutdown()
                thread.join(3)
