"""Render the documentation from the real panel using only synthetic rows."""
from datetime import datetime
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
html = (root/"plugins/codex-model-guard/runtime/codex-model-guard/scripts/panel.html").read_bytes()
now = int(datetime.fromisoformat("2026-12-31T14:09:40+08:00").timestamp())
first = dict(id="sample-a", name="梳理季度研究报告", model="gpt-6.3-astra", turn="a", provider="example",
             checked="2026-12-31T13:59:40+08:00", policy="default", auto=True, phase="running", verdict="match",
             held=False, sol=.002, astra=.9907, unknown=.005, scanning=False, top="gpt-6.3-astra",
             p=.9742, due=now+1200, samples=3)
second = dict(first, id="sample-b", name="生成月度销售图表", turn="b", model="gpt-6.2-sol", phase="paused",
              held=True, verdict="mismatch", sol=.012, astra=.0083, top="gpt-5.6-luna", p=.9615,
              unknown=.018, due=now+300, checked="2026-12-31T14:04:40+08:00")
status = dict(updated=now, last="2026-12-31T14:09:20+08:00", health="OK", generation="sample", active=[first,second],
              choices=[5,10,15,20,30,45,60,90,120], settings=dict(normal=30,paused=10,auto=True,version=0),
              recent=[],events=[dict(second,kind="PAUSE",timestamp=(now-300)*1000),
                                dict(first,kind="PASS",timestamp=(now-600)*1000)])

def serve(route):
    if route.request.url=="http://panel.test/":
        return route.fulfill(content_type="text/html; charset=utf-8",body=html)
    if route.request.url=="http://panel.test/api/status":
        return route.fulfill(json=status)
    return route.abort()

with sync_playwright() as pw:
    browser=pw.chromium.launch(channel="msedge" if sys.platform=="win32" else "chrome",headless=True,args=["--disable-background-networking"])
    for theme in ("light","dark"):
        page=browser.new_page(color_scheme=theme,timezone_id="Asia/Shanghai",viewport={"width":1100,"height":1600},device_scale_factor=1.25)
        page.clock.set_fixed_time(datetime.fromtimestamp(now).astimezone())
        page.route("**/*",serve)
        page.goto("http://panel.test/")
        page.wait_for_selector(".measure .closest")
        end=page.locator(".conversations").bounding_box()
        page.screenshot(path=root/f"docs/dashboard-{theme}.png",clip=dict(x=0,y=0,width=1100,height=end["y"]+end["height"]+14))
        page.close()
    browser.close()
