"""Headless Edge regression checks. Simulated responses only, including control writes."""
import argparse
import json
from pathlib import Path
import time
import os
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
file = Path(os.environ.get("MG_VERIFY_PLUGIN") or root/"plugins/codex-model-guard")/"runtime/codex-model-guard/scripts/panel.html"
parser = argparse.ArgumentParser()
parser.add_argument("--widths",default="320,360,375,390,401,457,458,470,560,561,600,601,714,715,740,780,781,812,813,855,896,920,921,1050,1280")
parser.add_argument("--screens")
parser.add_argument("--mode",default="both")
args = parser.parse_args()
widths=list(map(int,args.widths.split(",")))
errors=[]
checks=0


def verify(ok, msg):
    global checks
    checks+=1
    if not ok: errors.append(msg)


def sample():
    now=time.time()
    job=dict(id="a",name="分析月度销售趋势",model="gpt-6.3-astra",turn="t",provider="x",checked="2026-12-31T14:50:00+08:00",
        policy="default",auto=True,phase="running",verdict="match",held=False,sol=0.00001,astra=.9821,unknown=.011,scanning=False,
        due=now+1200,top="gpt-6.3-astra",p=.9821,bank="2026-12-23")
    return dict(panel_version="1.2.0",updated=now,last=time.strftime("%Y-%m-%dT%H:%M:%S%z",time.localtime(now-10)),health="OK",generation="abc",
        settings=dict(normal=30,paused=10,auto=True,version=0),choices=[5,10,15,20,30,45,60,90,120],active=[job],recent=[],
        events=[dict(job,timestamp=int((now-i*11)*1000),kind="PASS",id=str(i%4),name=["年度总结","研发进度","用户体验","报表核对"][i%4]) for i in range(35)])


def route_request(route):
    req=route.request
    if req.url=="http://panel.test/":
        return route.fulfill(content_type="text/html; charset=utf-8",body=file.read_text(encoding="utf-8"))
    if req.url.endswith("/api/status"):
        if outcome[0]=="offline":
            return route.fulfill(status=503,json={"error":"暂不可用"})
        return route.fulfill(json=data)
    if req.url.endswith("/api/control"):
        body=req.post_data_json
        if outcome[0]=="conflict":
            return route.fulfill(status=409,json=dict(error="守护状态已变化，请刷新后重试"))
        if body["op"]=="settings":
            for k in ("normal","paused","auto"):data["settings"][k]=body[k]
            data["settings"]["version"]+=1
        return route.fulfill(json={"ok":True})
    route.abort()


measure="""()=>{let box=s=>document.querySelector(s).getBoundingClientRect();
 return ['.prefs','#apply','.conversations','#listSlot','#rows','.logpanel','#feed','.bar'].map(s=>[box(s).y,box(s).height])
}"""
stress="""()=>{
const states=[],capture=()=>{
 const items=['.prefs','#apply','.conversations','#listSlot','#rows','.logpanel','#feed','.bar'].map(s=>{const r=document.querySelector(s).getBoundingClientRect();return [r.x,r.y,r.width,r.height]});
 const overflow=[...document.querySelectorAll('body,.prefs,#prefsToggle,#policySummary,.seg,.seg button,#settings,#hint,#feedback,#rows,.filterbar,.run,.manualButtons,.bar,.cardhead,#listSlot,.logpanel,#feed,.stateCell,.measure,#follow,.tag,.bankNote')].filter(e=>e.clientWidth&&(e.scrollWidth-e.clientWidth>1||(['hint','feedback'].includes(e.id)&&e.scrollHeight-e.clientHeight>1))).map(e=>[e.id||e.className||e.tagName,e.scrollWidth-e.clientWidth,e.scrollHeight-e.clientHeight]);
 const table=document.querySelector('.columnHead');
 if(table&&table.clientWidth){
   const b=table.getBoundingClientRect(), outer=document.querySelector('.conversations').getBoundingClientRect();
   const left=b.left-outer.left,right=outer.right-b.right;
   if(left<8||Math.abs(left-right)>1)overflow.push(['uneven header',left,right]);
   if($('rows').scrollTop&&Math.abs(b.top-$('rows').getBoundingClientRect().top)>1)overflow.push(['sticky header',b.top]);
 }
 const row=document.querySelector('.run');
 if(row){
   const buttons=[...row.querySelectorAll('.manualButtons button')].map(e=>e.getBoundingClientRect());
   if(scope==='recent'&&buttons.length!==1)overflow.push(['stopped buttons',buttons.length]);
   if(buttons.length===2){
    const [top,lower]=buttons;
    if(Math.abs(top.width-lower.width)>1||Math.abs(top.left-lower.left)>1||lower.top<=top.bottom)overflow.push(['actions not stacked']);
   }
   const state=row.querySelector('.stateCell').getBoundingClientRect(), result=row.querySelector('.measure').getBoundingClientRect();
   if(state.right>result.left+1)overflow.push(['state columns overlap']);
 }
 states.push([items,overflow])
};
capture();$('paused').value=5;$('settings').onchange();capture();
for(const [mode,msg] of [['busy','正在写入本机设置…'],['ok','设置已保存 · 15:03:35，新间隔从上次检测开始计算。'],['same','当前设置已生效，无需重复保存。'],['error','守护状态已变化，请刷新后重试。请核对后重试。']]){saveDisplay(mode,msg);capture()}
notify('已请求暂停，将在下次模型请求或工具调用前生效。');capture();
notify('对话已有更新，请核对后再测',true);capture();notify('');
follow(false);$('latest').textContent='300 条新日志 ↑';capture();follow(true);
let r=data.active[0],base={...r};
for(const patch of [{top:'gpt-5.6-luna',p:.8,sol:.1,astra:.1,unknown:0,verdict:'mismatch'},
  {top:'claude-haiku-4-5-20251001',p:.09,unknown:.9,sol:.01,astra:0,verdict:'mismatch'},
  {top:null,p:null,unknown:null,legacy:true},
  {top:null,p:null,unknown:1,sol:0,astra:0,verdict:'mismatch'},
  {scanning:true,measuring:true},{phase:'requested',held:true,verdict:'mismatch'},{phase:'paused',manual:true,held:true,verdict:'retry',reason:'NO_HISTORY',sol:null,astra:null},{phase:'timeout',held:true,verdict:'retry',reason:'SCORER_ERROR',sol:null,astra:null},{phase:'unconfirmed',held:true,verdict:'mismatch'},{phase:'paused',held:true,verdict:'match',manual:true}]){
 data.active[0]={...base,...patch};drawRows();countdown();capture();
 const winner=document.querySelector('.measure .closestModels')?.innerText||'';
 if(patch.top==='gpt-5.6-luna'&&(!winner.includes('最像')||!winner.includes('GPT-5.6 Luna')||!winner.includes('80.00%')))throw Error('missing winner');
 if(patch.top?.startsWith('claude')&&(!winner.includes('库外概率')||!winner.includes('Haiku 4.5')||!winner.includes('9.00%')))throw Error('missing unknown warning');
 if(patch.unknown===1&&(!winner.includes('库外概率')||winner.includes('最像')))throw Error('outside-only result');
 if((patch.legacy||patch.scanning||patch.verdict==='retry')&&winner)throw Error('stale winner');
}
const savedEvents=data.events,originalSettings=data.settings;
data.active=[];data.events=[];drawRows();countdown();drawLog(true);capture();
data.active=Array.from({length:44},(_,i)=>({...base,held:i%2===0,phase:i%2===0?'paused':'running',id:'active'+i,name:'超长对话标题'.repeat(12)}));
data.recent=Array.from({length:11},(_,i)=>({...base,recent:true,id:'done'+i,phase:'ended',detected_at:data.updated-100,expires_at:data.updated+3500}));
data.events=Array.from({length:300},(_,i)=>({...base,kind:'PASS',id:'entry'+(i%8),name:'日志标题'.repeat(15),timestamp:Date.now()-i*5000}));
drawRows();countdown();drawLog(true);capture();
$('feed').querySelector('summary').click();capture();
$('feed').querySelector('.entry summary').click();capture();
$('feed').scrollTop=180;$('rows').scrollTop=220;capture();
 for(const [which,number] of [['live',44],['attention',22],['recent',11],['all',55]]){
  document.querySelector('[data-scope="'+which+'"]').click();capture();
  if(document.querySelectorAll('.run').length!==number)throw Error('wrong filter '+which);
 }
$('search').value='没有结果的筛选';drawLog(true);capture();$('search').value='';
data.active=[base];data.recent=[];data.events=savedEvents;drawRows();countdown();drawLog(true);saveDisplay();capture();return states;
}"""
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel="msedge",headless=True,args=["--no-first-run","--disable-background-networking"])
    for theme in (["dark","light"] if args.mode=="both" else [args.mode]):
        page=browser.new_page(color_scheme=theme,viewport={"width":1000,"height":1080})
        page.route("**/*",route_request)
        page.on("pageerror",lambda e: errors.append(str(e)))
        data=sample()
        outcome=["offline"]
        page.goto("http://panel.test/")
        page.evaluate("()=>{for(let i=1;i<30;i++)clearInterval(i)}")
        page.wait_for_selector('#offline',timeout=5000)
        verify(page.is_disabled('#apply') and '无法读取' in page.inner_text('#rows'), 'first load failure')
        outcome[0]='ok'
        page.click('#retry')
        page.wait_for_selector("#rows .run",timeout=5000)
        verify(page.is_hidden('#offline') and page.is_hidden('#settings'), 'connected with settings collapsed')
        verify('常规 30 分钟' in page.inner_text('#policySummary'), 'saved policy summary')
        page.focus('#prefsToggle')
        page.keyboard.press('Enter')
        verify(page.is_visible('#settings') and page.get_attribute('#prefsToggle','aria-expanded')=='true','expand settings')
        verify("GPT-6.3 Astra" in page.inner_text('.measure .closestModels'),"top model missing")
        for width in widths:
            page.set_viewport_size({"width":width,"height":1080 if width in (320,375,390,781,1050) else (740 if width%2 else 1230)})
            states=page.evaluate(stress)
            key=f"{theme}-{width}"
            for idx,(dims,over) in enumerate(states):
                verify(not over,(key,idx,"overflow",over))
                verify(dims==states[0][0],(key,idx,"shift",[(i,old,new) for i,(old,new) in enumerate(zip(states[0][0],dims)) if old!=new]))
            if args.screens and width in [320,375,390,781,1050]:
                page.screenshot(path=str(Path(args.screens)/f"preview-{key}.png"))
        page.set_viewport_size({"width":905,"height":980})
        before=page.evaluate(measure)
        page.select_option("#paused","15")
        verify("尚未生效" in page.inner_text("#hint"),"dirty")
        page.click('#prefsToggle')
        verify('未保存' in page.inner_text('#prefsLabel') and '复查 10 分钟' in page.inner_text('#policySummary'), 'pending vs effective settings')
        page.click('#prefsToggle')
        page.click("#apply")
        verify(page.get_attribute("#apply","aria-busy")=="true","busy")
        page.wait_for_selector('#apply[data-mode="ok"]',timeout=2500)
        verify(page.input_value("#paused")=="15" and "已保存" in page.inner_text("#hint"),"save")
        verify('复查 15 分钟' in page.inner_text('#policySummary'),'updated summary')
        verify(page.evaluate(measure)==before,"save moved layout")
        page.click("#apply")
        verify("已是最新" in page.inner_text("#apply"),"same")
        outcome[0]="conflict"
        page.select_option("#normal","45")
        page.click("#apply")
        page.wait_for_selector('#apply[data-mode="error"]',timeout=2500)
        verify(page.evaluate(measure)==before and page.input_value("#normal")=="45","conflict")
        page.click("#timeline")
        page.evaluate("()=>{$('feed').scrollTop=220}")
        page.wait_for_selector('#follow[aria-pressed=false]')
        verify(page.evaluate("()=>!following"),"scroll read")
        page.evaluate("()=>{data.events.unshift({...data.events[0],timestamp:Date.now()+10000});drawLog()}")
        verify("1 条新日志" in page.inner_text("#latest"),"new indicator")
        page.click("#latest")
        verify(page.evaluate("()=>following&&$('feed').scrollTop===0"),"back")
        page.select_option("#thread","1")
        verify(page.locator("#feed .entry").count()==9,"filter")
        page.click("#groups")
        verify(page.locator("#feed .bundle").count()==4,"groups")
        page.select_option('#thread','1')
        page.select_option('#filter','mismatch')
        page.fill('#search','不存在的记录')
        verify(page.is_visible('#feed .empty') and page.is_visible('#clearFilters'),'no matches')
        page.click('#clearFilters')
        verify(page.is_hidden('#clearFilters') and page.locator('#feed .bundle').count()==4 and page.input_value('#search')=='','clear filters')
        for query in ('GPT-6.3 Astra','gpt-6.3-astra'):
            page.fill('#search',query)
            verify(int(page.inner_text('#matches'))==len(data['events'])+1, 'search '+query)  # Includes live insertion above.
        page.fill('#search','年度总结')
        verify(page.locator('#feed .bundle').count()==1,'narrow search')
        page.click('#clearFilters')
        page.locator('#feed summary').first.focus()
        page.keyboard.press('Enter')
        page.evaluate('data.events[0].name="新标题";drawLog()')
        verify(page.evaluate("document.activeElement.matches('#feed .bundle[open] > summary')"),'log focus on refresh')
        page.focus('.run .title')
        page.evaluate('data.active[0].due+=60;drawRows();countdown()')
        verify(page.evaluate("document.activeElement.matches('.run .title')"),'conversation focus on refresh')
        outcome[0]='offline'
        page.evaluate('refresh()')
        verify(page.is_disabled('#apply') and page.is_disabled('.recheck') and page.is_visible('#offline'),'offline')
        verify('上次同步' in page.inner_text('#offlineNote') and page.locator('#feed .bundle').count()==4,'offline history')
        outcome[0]='ok'
        page.click('#retry')
        page.wait_for_selector('#offline',state='hidden',timeout=5000)
        verify(not page.is_disabled('#apply') and not page.is_disabled('.recheck'),'reconnect')
        page.evaluate("()=>{data.active[0].name='很长的对话名'.repeat(12);drawRows();countdown()}")
        verify(page.locator('.run .title').get_attribute('title').startswith('很长的对话名'),"long title")
        verify(page.evaluate("()=>document.documentElement.scrollWidth<=innerWidth"),"page width")
        page.click("#fold")
        verify(page.is_hidden('#rows'),"fold")
        page.click('[data-scope="recent"]')
        verify(page.is_visible('#rows .empty') and page.is_visible('#rows'),"empty filter and reopen")
        page.click('[data-scope="all"]')
        verify(page.locator('.run').count()==1,"reset filter")
        page.click('#prefsToggle')
        page.set_viewport_size({'width':1100,'height':880})
        page.evaluate('''()=>{
          const job=data.active[0];job.name='对话 1';
          data.active.push({...job,id:'paused',name:'对话 2',held:true,phase:'paused',manual:true});
          drawRows();countdown();
        }''')
        verify(page.evaluate("$('rows').scrollHeight===$('rows').clientHeight"),'two conversations fully visible')
        page.evaluate('''()=>{
          const job=data.active[0];
          for(const [id,change] of Object.entries({mismatch:{verdict:'mismatch'},retry:{verdict:'retry'},
            requested:{held:true,phase:'requested',verdict:'mismatch'},checking:{verdict:'mismatch',scanning:true}}))
            data.active.push({...job,id,...change});
          data.recent=[{...job,id:'done',recent:true,phase:'ended',verdict:'mismatch',expires_at:data.updated+90}];
          drawRows();countdown();
        }''')
        page.click('[data-scope="attention"]')
        verify(page.inner_text('#attentionN')=='4' and page.locator('.run').evaluate_all('(rows)=>rows.map(r=>r.dataset.id)')==['paused','mismatch','retry','requested'], 'attention scope')
        page.evaluate('data.active.length=1;drawRows();countdown()')
        verify(page.inner_text('#attentionN')=='0' and page.is_visible('#rows .empty'),'attention resolved')
        page.close()
    browser.close()
print(json.dumps({"checks":checks,"errors":len(errors),"examples":errors[:8]},ensure_ascii=False))
if errors: raise SystemExit(1)
