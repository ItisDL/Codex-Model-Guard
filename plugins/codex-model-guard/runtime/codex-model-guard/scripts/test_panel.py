"""Offline integration checks. Test files and loopback port are isolated from the working guard."""
import http.client
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dashboard_server as panel
import guard as g


real_recent_jobs = g.recent_jobs


class PanelTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.job = dict(id=str(uuid.uuid4()), turn=str(uuid.uuid4()), model="gpt-6.3-astra",
                        provider="test", name="仿真对话")
        self.gen = uuid.uuid4().hex
        self.doctor = unittest.mock.Mock(return_value=SimpleNamespace(returncode=0, stdout="ok"))
        self.sample = unittest.mock.Mock(return_value={"action":"IN_FAMILY"})
        for obj, change in (
                (g,dict(ROOT=root, PREFS=root/"settings.json", NOTICES=root/"notices",
                        discover=lambda *_:{self.job["id"]:self.job}, recent_jobs=lambda *_:{}, probe=self.sample, run_child=self.doctor,
                        detector=unittest.mock.Mock(side_effect=AssertionError("unexpected detector call")),
                        WAIT_LIMIT=4)),
                (panel,dict(CACHE={},EXPIRY=0,lookup_threads=lambda _:{}))):
            context = patch.multiple(obj, **change)
            context.start()
            self.addCleanup(context.stop)
        g.save(root/"enabled.json", {"generation":self.gen})

    def body(self, op, **extra):
        state = g.current(self.job,self.gen)
        return {**self.job,"op":op,"generation":self.gen,"version":g.settings()["version"],
                "revision":state.get("revision"),**extra}

    def trigger(self, outcome):
        f = g.statefile(self.job["id"])
        if f.exists():
            g.save(f,{**g.read(f),"started":0,"at":0})
        self.sample.return_value = {"action":outcome,"p":0.95,"top":"gpt-6-astra" if outcome=="IN_FAMILY" else "other"}
        report = g.tick()
        self.assertEqual(report["status"],"OK",report)
        return report["results"][0]

    def test_schedule_and_automatic_recovery(self):
        first = self.trigger("OUTSIDE")
        self.assertEqual(first["change"],"PAUSE")
        self.assertEqual(panel.snapshot()["active"][0]["due"],first["started"]+600)
        self.assertEqual(g.tick()["due"],0)
        self.assertEqual(self.doctor.call_count,1)
        self.assertEqual(self.sample.call_count,1)
        self.assertEqual(self.trigger("UNKNOWN")["change"],"WAIT")
        ok = self.trigger("IN_FAMILY")
        self.assertEqual(ok["change"],"RESUME")
        self.assertEqual(panel.snapshot()["active"][0]["due"],ok["started"]+1800)
        self.assertEqual([x["kind"] for x in panel.collect_events()],["RESUME","WAIT","PAUSE"])

    def test_result_visible_before_final_batch_and_no_duplicate(self):
        decision = g.check(self.job,self.gen)
        events = panel.snapshot()["events"]
        self.assertEqual(len(events),1)
        self.assertEqual(events[0]["action"],"IN_FAMILY")
        with (g.ROOT/"events.jsonl").open("a",encoding="utf-8") as log:
            log.write(json.dumps({"results":[decision]})+"\n")
        self.assertEqual(panel.snapshot()["events"],events)

    def test_invalidate_status_after_rollout_changes(self):
        path=g.ROOT/(self.job["id"]+".jsonl")
        ctx={"type":"event_msg","payload":{"type":"task_started","turn_id":self.job["turn"]}}
        path.write_text(json.dumps(ctx)+"\n",encoding="utf8")
        row={**self.job,"thread_source":"user","archived":0,"updated_at":time.time(),
             "rollout_path":str(path),"model_provider":"test"}
        self.assertEqual(g.active(row,time.time()),self.job)
        with path.open("a",encoding="utf8") as log:
            log.write(json.dumps({"type":"event_msg","payload":{"type":"task_complete"}})+"\n")
        self.assertIsNone(g.active(row,time.time()))

    def test_scoped_policy_and_rate(self):
        g.apply_control(self.body("settings",normal=15,paused=5,auto=False))
        self.assertFalse(self.trigger("OUTSIDE")["held"])
        g.apply_control(self.body("policy",policy="on"))
        pause = self.trigger("OUTSIDE")
        self.assertTrue(pause["held"])
        self.assertEqual(panel.snapshot()["active"][0]["due"],pause["started"]+300)
        g.apply_control(self.body("policy",policy="off"))
        self.assertTrue(self.trigger("UNKNOWN")["held"])
        ok = self.trigger("IN_FAMILY")
        self.assertEqual(panel.snapshot()["active"][0]["due"],ok["started"]+900)
        self.assertFalse(self.trigger("OUTSIDE")["held"])
        g.apply_control(self.body("policy",policy="default"))
        self.assertEqual(g.settings()["overrides"],{})

    def test_manual_gate_release(self):
        self.trigger("IN_FAMILY")
        g.apply_control(self.body("pause"))
        self.assertTrue(self.trigger("IN_FAMILY")["manual"])
        job = self.job
        evt = dict(hook_event_name="PreToolUse",turn_id=job["turn"],session_id=job["id"],model=job["model"])
        result=[]
        with patch.dict(os.environ,NERFED_PROBE_PROCESS=""):
            worker=threading.Thread(target=lambda:result.append(g.gate(evt)))
            worker.start()
            try:
                end=time.monotonic()+1.5
                while time.monotonic()<end and not g.has_heartbeat(job):
                    time.sleep(.025)
                self.assertTrue(panel.snapshot()["active"][0]["waiting"])
                self.assertTrue(worker.is_alive())
            finally:
                g.apply_control(self.body("resume"))
                worker.join(5)
        self.assertEqual(result,[{}])
        self.assertFalse(panel.snapshot()["active"][0]["held"])
        self.assertTrue(self.trigger("OUTSIDE")["held"])

    def test_stale_controls_and_inflight(self):
        old = self.body("pause")
        self.trigger("IN_FAMILY")
        for payload in [old,self.body("pause",turn=str(uuid.uuid4())), self.body("pause",model="gpt-6-sol"),
                        self.body("pause",generation="old"),self.body("pause",version=-1)]:
            with self.assertRaises(ValueError):
                g.apply_control(payload)
        g.apply_control(self.body("pause"))
        def while_probing(job):
            self.assertTrue(panel.snapshot()["active"][0]["scanning"])
            g.apply_control(self.body("resume"))
            return {"action":"OUTSIDE"}
        self.sample.side_effect=while_probing
        self.assertFalse(self.trigger("OUTSIDE")["held"])
        self.assertFalse(panel.snapshot()["active"][0]["scanning"])
        self.job["turn"]=str(uuid.uuid4())
        self.assertEqual(g.current(self.job,self.gen),{})
        self.assertEqual(g.tick()["due"],0)

    def test_named_groups_with_identical_prefix(self):
        a,b = "aabbccdd-a","aabbccdd-b"
        old = [{"id":a,"name":a[:8]},{"id":b,"name":None},{"id":a,"name":None}]
        live = [{"id":b,"name":None}]
        with patch.object(panel,"lookup_threads",return_value={
                a:(None,"标题甲",1700000000),b:("标题乙","隐藏",1700000001)}):
            panel.name_conversations(live,old)
        self.assertEqual([x["name"] for x in old],["标题甲","标题乙","标题甲"])
        self.assertEqual(live[0]["name"],"标题乙")
        self.assertNotEqual(old[0]["id"],old[1]["id"])

    def test_verdict_independent_from_gate(self):
        for action,reason,code in (("UNKNOWN","TIMEOUT","retry"),("UNKNOWN","SMALL_MARGIN","retry"),
                                   ("UNKNOWN","NO_HISTORY","retry"),("OUTSIDE",None,"mismatch"),
                                   ("IN_FAMILY",None,"match"),("STALE",None,"skipped")):
            self.assertEqual(panel.fingerprint(dict(action=action,reason=reason)),code)
        self.trigger("OUTSIDE")
        self.assertEqual(panel.snapshot()["active"][0]["phase"],"requested")
        evt={"turn_id":self.job["turn"],"session_id":self.job["id"],"model":self.job["model"]}
        self.assertTrue(g.confirm_wait(self.job["id"],evt,self.gen))
        self.assertTrue(g.confirm_wait(self.job["id"],evt,self.gen))
        self.assertEqual(panel.snapshot()["active"][0]["phase"],"paused")
        self.assertEqual([e["kind"] for e in panel.collect_events()].count("PAUSED"),1)
        self.assertTrue(self.trigger("UNKNOWN")["held"])
        self.assertEqual(panel.snapshot()["active"][0]["verdict"],"retry")
        self.assertTrue(self.trigger("IN_FAMILY")["was_waiting"])
        self.assertEqual(panel.snapshot()["active"][0]["phase"],"running")
        g.apply_control(self.body("pause"))
        self.assertEqual(panel.snapshot()["active"][0]["phase"],"requested")

    def test_unchanged_settings_do_not_create_log(self):
        g.apply_control(self.body("settings",normal=30,paused=10,auto=True))
        self.assertEqual(g.settings()["version"],0)
        self.assertEqual(panel.collect_events(),[])

    def test_fifty_percent_for_either_family(self):
        def verdict(sol,astra,count=1):
            rows=[dict(model=m,probability=p) for m,p in
                  (("gpt-6-sol",sol),("gpt-6-astra",astra),("gpt-5.4",1-(sol+astra)))]
            rows.sort(key=lambda r:r["probability"],reverse=True)
            record={"assess":{"verdict":"UNLISTED","top":rows[0]["model"],"p_top":rows[0]["probability"]},
                    "record":{"thread":self.job},"analysis":{"used_outputs":count,"results":rows}}
            return g.classify(record,self.job["id"],self.job["model"])
        for a,b in [(0,.5),(.5,0),(.5,.5),(.01,.9),(.6,.05)]:
            v=verdict(a,b)
            self.assertEqual((v["sol"],v["astra"],v["action"]),(a,b,"IN_FAMILY"))
        for a,b in [(.499999,.499999),(.01,.386),(.32,.44),(0,0)]:
            self.assertEqual(verdict(a,b)["action"],"OUTSIDE")
        self.assertEqual(verdict(.51,.2,0)["action"],"UNKNOWN")
        self.assertEqual(verdict(float("nan"),.2)["action"],"UNKNOWN")
        self.assertEqual(g.family_scores({"results":[{"model":"gpt-6-sol","probability":1}],"used_outputs":1}),{})

    def test_scheduler_automatically_retries_and_resets(self):
        self.sample.side_effect=[{"action":"UNKNOWN","reason":r} for r in
                                  ("NO_HISTORY","PROBE_ERROR","TIMEOUT","NO_SAMPLE")]+[{"action":"IN_FAMILY"}]
        now=1700000000
        with patch.object(g.time,"time",side_effect=lambda:now):
            for count,interval in enumerate((2,5,10,10),1):
                row=g.tick()["results"][0]
                view=panel.snapshot()["active"][0]
                self.assertEqual((row["retries"],view["verdict"],view["due"]),(count,"retry",now+interval*60))
                now+=interval*60-10
                self.assertEqual(g.tick()["due"],0)
                now+=10
            self.assertEqual(g.tick()["results"][0]["retries"],0)
            self.assertEqual(panel.snapshot()["active"][0]["due"],now+1800)
        self.assertEqual(self.sample.call_count,5)

    def test_paused_retry_and_manual_policy(self):
        g.apply_control(self.body("settings",normal=15,paused=5,auto=False))
        g.apply_control(self.body("policy",policy="on"))
        g.apply_control(self.body("pause"))
        for _ in range(3):
            r=self.trigger("UNKNOWN")
            self.assertTrue(r["manual"] and r["held"])
        self.assertEqual(r["retry_minutes"],5)
        self.assertTrue(self.trigger("IN_FAMILY")["held"])
        self.assertEqual(panel.snapshot()["active"][0]["policy"],"on")
        g.apply_control(self.body("resume"))
        self.assertTrue(self.trigger("OUTSIDE")["held"])
        self.assertTrue(self.trigger("UNKNOWN")["held"])
        self.assertFalse(self.trigger("IN_FAMILY")["held"])

    def test_preflight_failure_and_probe_exception_schedule_retry(self):
        self.doctor.return_value=SimpleNamespace(returncode=1,stdout="[FAIL]")
        self.assertEqual(g.tick()["results"][0]["retry_minutes"],2)
        self.sample.assert_not_called()
        self.assertEqual(g.tick()["due"],0)
        self.doctor.return_value=SimpleNamespace(returncode=0,stdout="ok")
        self.sample.side_effect=TimeoutError()
        self.assertEqual(self.trigger("UNKNOWN")["retry_minutes"],5)

    def test_historical_recalculation_never_creates_a_hold(self):
        old={**self.job,"action":"UNKNOWN","reason":"SMALL_MARGIN","held":False,"kind":"PASS"}
        with patch.object(panel,"previous_scores",return_value=dict(sol=.25,astra=.3,samples=1)):
            view=panel.project(old)
        self.assertEqual(view["verdict"],"mismatch")
        self.assertTrue(view["legacy"])
        self.assertFalse(view["held"])
        self.assertEqual(old["action"],"UNKNOWN")
        self.assertFalse(g.statefile(self.job["id"]).exists())

    def test_expired_acknowledgement_is_not_paused(self):
        self.trigger("OUTSIDE")
        beat={"turn":self.job["turn"],"time":time.time(),"generation":self.gen}
        g.save(g.waiting(self.job["id"]),beat)
        with patch.object(g.time,"time",return_value=time.time()+91):
            self.assertEqual(panel.snapshot()["active"][0]["phase"],"unconfirmed")
        g.save(g.waiting(self.job["id"]),{**beat,"timed_out":True})
        self.assertEqual(panel.snapshot()["active"][0]["phase"],"timeout")

    def test_manual_measurement_while_active(self):
        self.trigger("IN_FAMILY")
        self.assertEqual(g.tick()["due"],0)
        body=self.body("measure")
        request=g.apply_control(body)
        self.assertTrue(panel.snapshot()["active"][0]["measuring"])
        with self.assertRaises(ValueError):
            g.apply_control(body)
        self.sample.return_value={"action":"OUTSIDE","sol":.21,"astra":.01}
        answer = g.manual_measurement(request)
        self.assertTrue(answer["held"])
        self.assertTrue(panel.snapshot()["events"][0]["by_user"])
        self.assertFalse(g.inflight(self.job).exists())
        with self.assertRaises(ValueError):
            g.apply_control(body)
        self.sample.return_value={"action":"IN_FAMILY","sol":.6,"astra":.01}
        self.assertFalse(g.manual_measurement(g.apply_control(self.body("measure")))["held"])

    def test_recent_one_shot_never_controls_original(self):
        old={**self.job,"id":str(uuid.uuid4()),"recent":True,"ended":True,"last_active":time.time()-800}
        g.save(g.ROOT/"measurements"/(old["id"]+".json"),{**old,"action":"IN_FAMILY","checked":g.stamp(),"at":time.time()-30})
        with patch.object(g,"recent_jobs",lambda *_:{old["id"]:old}):
            row=panel.snapshot()["recent"][0]
            self.assertEqual(row["phase"],"ended")
            self.assertIsNone(row["due"])
            self.sample.return_value={"action":"OUTSIDE","sol":.1,"astra":.3}
            body=self.body("measure",**old)
            request=g.apply_control(body)
            answer=g.manual_measurement(request)
            self.assertEqual(answer["change"],"MEASURE")
            self.assertFalse(g.statefile(old["id"]).exists())
            self.assertEqual(panel.snapshot()["recent"][0]["verdict"],"mismatch")
            self.assertTrue(panel.snapshot()["events"][0]["by_user"])
            with self.assertRaises(ValueError):
                g.apply_control(body)
            with self.assertRaises(ValueError):
                g.apply_control(self.body("pause",**old))
            self.assertEqual(g.tick()["active"],1)

    def test_stopped_window_uses_only_finished_measurements(self):
        now=1800000000
        path=g.ROOT/"threads.db"
        db=g.sqlite3.connect(path)
        db.execute("""CREATE TABLE threads(id TEXT,model TEXT,model_provider TEXT,name TEXT,
                   rollout_path TEXT,updated_at INTEGER,thread_source TEXT,archived INTEGER)""")
        def add(kind,age,age_of_chat=60,manual=False):
            tid=str(uuid.uuid4())
            job={**self.job,"id":tid}
            rollout=g.ROOT/(tid+".jsonl")
            rollout.write_text(json.dumps({"type":"event_msg","payload":{"type":kind,"turn_id":job["turn"]}})+"\n",encoding="utf-8")
            db.execute("INSERT INTO threads VALUES(?,?,?,?,?,?,?,?)",(tid,job["model"],job["provider"],job["name"],
                       str(rollout),now-age_of_chat,"user",0))
            if age is not None:
                state={**job,"action":"IN_FAMILY","checked":g.stamp(),"at":now-age,"rule":g.FAMILY_RULE}
                g.save(g.ROOT/"measurements"/(tid+".json") if manual else g.statefile(tid),state)
            return tid
        old_chat=add("task_complete",200,age_of_chat=90000,manual=True)
        aborted=add("turn_aborted",3599)
        cancelled=add("turn_cancelled",20)
        stale=add("task_complete",3600)
        add("task_complete",None)
        add("task_complete",4000)
        add("task_started",10,age_of_chat=8000)
        db.commit()
        db.close()
        with patch.object(g,"detector",return_value=SimpleNamespace(state_db=lambda:path)), \
             patch.object(g,"recent_jobs",real_recent_jobs),patch.object(g.time,"time",return_value=now) as clock:
            view=panel.snapshot()
            self.assertEqual(len(view["active"]),1)
            self.assertEqual([r["id"] for r in view["recent"]],[cancelled,old_chat,aborted])
            self.assertEqual(view["recent"][0]["expires_at"],now+3580)
            self.assertTrue(all(r["phase"]=="ended" and r["due"] is None for r in view["recent"]))
            self.assertFalse(g.recent_jobs(stale))
            old=view["recent"][-1]
            request=g.apply_control(self.body("measure",**{k:old[k] for k in ("id","turn","recent","last_active","revision")}))
            clock.return_value=now+2
            self.assertNotIn(aborted,g.recent_jobs())
            self.assertEqual(g.manual_measurement(request)["change"],"MEASURE")
            self.assertEqual(panel.snapshot()["recent"][0]["id"],aborted)
            clock.return_value=now+3602
            self.assertFalse(panel.snapshot()["recent"])
            self.assertEqual(len(panel.snapshot()["events"]),1)

    def test_latest_valid_measurement_wins_over_controls(self):
        now=time.time()
        tid=self.job["id"]
        g.save(g.statefile(tid),{**self.job,"change":"MANUAL_PAUSE","controlled":now})
        g.save(g.ROOT/"measurements"/(tid+".json"),{**self.job,"action":"UNKNOWN","checked":g.stamp(),"at":now-70})
        with (g.ROOT/"events.jsonl").open("a",encoding="utf-8") as log:
            log.write(json.dumps({"results":[{**self.job,"action":"IN_FAMILY","checked":g.stamp(),"at":now-20},
                      {**self.job,"action":"STALE","checked":g.stamp(),"at":now-5}]})+"\n")
        self.assertEqual(g.measured_at(g.recent_state(self.job)),now-20)

    def test_changed_turn_cancels_manual_request(self):
        request=g.apply_control(self.body("measure"))
        self.job["turn"]=str(uuid.uuid4())
        self.assertEqual(g.manual_measurement(request)["action"],"STALE")
        self.sample.assert_not_called()
        self.assertFalse(g.inflight(self.job).exists())

    def test_local_http(self):
        with panel.LocalServer(("127.0.0.1",0),panel.Handler) as server:
            url="http://127.0.0.1:%s/"%server.server_port
            with patch.object(panel,"LOCATION",urlsplit(url)), patch.object(g,"DASHBOARD_URL",url):
                thread=threading.Thread(target=server.serve_forever,args=(.05,),daemon=True)
                thread.start()
                def request(method,path,body=None,origin=url[:-1],key=panel.TOKEN):
                    c=http.client.HTTPConnection(*server.server_address,timeout=4)
                    try:
                        c.request(method,path,body=json.dumps(body) if body else None,headers={
                            "Origin":origin,"X-Panel-Key":key,"Content-Type":"application/json"})
                        resp=c.getresponse()
                        return resp.status,resp.read()
                    finally:
                        c.close()
                def post(payload,**kw):
                    return request("POST","/api/control",payload,**kw)[0]
                try:
                    code,page=request("GET","/")
                    self.assertEqual(code,200)
                    self.assertIn(panel.TOKEN.encode(),page)
                    self.assertNotIn(b"__LOCAL_KEY__",page)
                    self.assertEqual(request("GET","/api/control")[0],404)
                    payload=self.body("settings",normal=15,paused=5,auto=False)
                    self.assertEqual(post(payload,key=""),403)
                    self.assertEqual(post(payload,origin="https://invalid.invalid"),403)
                    self.assertEqual(post({**payload,"paused":0}),409)
                    self.assertFalse(g.PREFS.exists())
                    self.assertEqual(post(payload),200)
                    self.assertEqual(post(payload),409)
                    self.assertEqual(post(self.body("pause")),200)
                    data=json.loads(request("GET","/api/status")[1])
                    self.assertTrue(data["active"][0]["held"])
                    self.assertEqual(data["settings"]["normal"],15)
                    self.assertEqual(post(self.body("resume")),200)
                    self.assertFalse(json.loads(request("GET","/api/status")[1])["active"][0]["held"])
                    # Even within the one-second cache window, external stop/start wins.
                    with patch.object(panel,"EXPIRY",float("inf")):
                        (g.ROOT/"enabled.json").unlink()
                        self.assertIsNone(json.loads(request("GET","/api/status")[1])["generation"])
                        g.save(g.ROOT/"enabled.json",{"generation":"restarted"})
                        self.assertEqual(json.loads(request("GET","/api/status")[1])["generation"],"restarted")
                    self.sample.assert_not_called()
                    self.doctor.assert_not_called()
                finally:
                    server.shutdown()
                    thread.join(2)


if __name__=="__main__":
    unittest.main()
