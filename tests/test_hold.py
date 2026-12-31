"""Exercise the actual hook executable and locks against an isolated runtime, without inference."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import uuid

S = Path(__file__).resolve().parents[1]/"plugins/codex-model-guard/runtime/codex-model-guard/scripts"
sys.path.insert(0,str(S))
import guard as g
import dashboard_server as panel


class HoldTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix="guard test ")
        self.addCleanup(tmp.cleanup)
        home=Path(tmp.name).resolve()
        root=home/"model-guard"
        self.job=dict(id=str(uuid.uuid4()),turn=str(uuid.uuid4()),model="gpt-6.3-astra",
                      provider="local",name="独立对话")
        self.env=dict(os.environ,CODEX_HOME=str(home),NERFED_PROBE_PROCESS="")
        self.gen=uuid.uuid4().hex
        original=patch.multiple(g,HOME=home,ROOT=root,NOTICES=root/"notices",PREFS=root/"settings.json",
                                HOOKS=home/"hooks.json",discover=lambda *_:{self.job["id"]:self.job})
        original.start()
        self.addCleanup(original.stop)
        g.save(root/"enabled.json",{"generation":self.gen})
        self.path=g.statefile(self.job["id"])
        self.event=dict(hook_event_name="PreToolUse",turn_id=self.job["turn"],session_id=self.job["id"],
                        model=self.job["model"])

    def decision(self,outcome):
        before=g.current(self.job,self.gen)
        row=g.transition(before,self.job,{"action":outcome},start=time.time())
        g.save(self.path,dict(row,generation=self.gen,started=time.time()))
        return row

    def control(self,op):
        rev=g.current(self.job,self.gen).get("revision")
        g.apply_control(dict(self.job,op=op,revision=rev,generation=self.gen,version=0))

    def spawn(self,event):
        proc=subprocess.Popen([sys.executable,"-I","-B","-X","utf8",str(g.HERE),"hook"],env=self.env,
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        def finish():
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=5)
            proc.stdout.close()
            proc.stderr.close()
        self.addCleanup(finish)
        proc.stdin.write(json.dumps(event).encode())
        proc.stdin.close()
        deadline=time.monotonic()+6
        while not g.has_heartbeat(self.job) and time.monotonic()<deadline and proc.poll() is None:
            time.sleep(.025)
        self.assertIsNone(proc.poll())
        self.assertEqual(panel.execution(self.job,g.current(self.job,self.gen),self.gen),"paused")
        return proc

    def released(self,proc):
        self.assertFalse(g.has_heartbeat(self.job))
        self.assertEqual(proc.wait(timeout=6),0)
        self.assertEqual(proc.stdout.read().strip(),b"")
        self.assertEqual(proc.stderr.read(),b"")

    def test_auto_retry_then_normal(self):
        self.assertEqual(self.decision("OUTSIDE")["change"],"PAUSE")
        self.assertEqual(panel.execution(self.job,g.current(self.job,self.gen),self.gen),"requested")
        proc=self.spawn(dict(self.event,hook_event_name="PreModelRequest"))
        for action in ("UNKNOWN","OUTSIDE"):
            self.assertEqual(self.decision(action)["change"],"WAIT")
            self.assertIsNone(proc.poll())
        self.assertEqual(self.decision("IN_FAMILY")["change"],"RESUME")
        self.released(proc)

    def test_manual_requires_manual_resume(self):
        self.control("pause")
        proc=self.spawn({k:v for k,v in self.event.items() if k!="model"})
        for outcome in ("IN_FAMILY","UNKNOWN","OUTSIDE","IN_FAMILY"):
            self.assertTrue(self.decision(outcome)["manual"])
        # Go past one actual wait cycle. A normal sample cannot release a manual hold.
        with self.assertRaises(subprocess.TimeoutExpired):
            proc.wait(timeout=2.2)
        self.control("resume")
        self.released(proc)

    def test_disable_and_new_generation(self):
        self.decision("OUTSIDE")
        proc=self.spawn(self.event)
        for action in ("disable","enable"):
            subprocess.run([sys.executable,"-I","-B","-X","utf8",str(g.HERE),action],
                           capture_output=True,env=self.env,check=True,timeout=10)
        self.assertNotEqual(g.generation_id(),self.gen)
        self.assertFalse(g.has_heartbeat(self.job))
        self.released(proc)

    def test_different_turn_or_agent_is_never_held(self):
        self.decision("OUTSIDE")
        with patch.dict(os.environ,NERFED_PROBE_PROCESS=""),patch.object(g,"WAIT_LIMIT",0):
            for changes in (dict(turn_id=str(uuid.uuid4())),dict(session_id=str(uuid.uuid4())),
                            dict(agent_id="child"),dict(thread_id="wrong"),dict(model="gpt-6-sol"),
                            dict(hook_event_name="PreModelRequest",model=None)):
                self.assertEqual(g.gate(dict(self.event,**changes)),{})
            with patch.dict(os.environ,NERFED_PROBE_PROCESS="1"):
                self.assertEqual(g.gate(self.event),{})
        self.assertFalse(g.waiting(self.job["id"]).exists())

    def test_stale_transcript_requires_current_hold(self):
        tid=self.job["id"]
        path=g.HOME/(tid+".jsonl")
        path.touch()
        old=time.time()-3*g.INTERVAL
        os.utime(path,(old,old))
        row=dict(self.job,thread_source="user",archived=False,rollout_path=str(path),
                 updated_at=old,model_provider=self.job["provider"])
        self.control("pause")
        self.assertTrue(g.confirm_wait(tid,self.event,self.gen))
        with patch.object(g,"lifecycle",return_value=[("task_started",self.event)]):
            self.assertIsNotNone(g.active(row,time.time()))
            self.assertIsNone(g.active(dict(row,model_provider="other"),time.time()))
            self.control("resume")
            self.assertIsNone(g.active(row,time.time()))
            self.assertFalse(g.has_heartbeat(self.job))

    def test_timeout_remains_distinct(self):
        held=self.decision("OUTSIDE")
        with patch.dict(os.environ,NERFED_PROBE_PROCESS=""),patch.object(g,"WAIT_LIMIT",0):
            msg=g.gate(self.event)
            self.assertEqual(msg["hookSpecificOutput"]["permissionDecision"],"deny")
            diagnostic=g.gate(dict(self.event,hook_event_name="PreModelRequest"))
            self.assertEqual(set(diagnostic),{"systemMessage"})
        self.assertFalse(g.has_heartbeat(self.job))
        self.assertEqual(panel.execution(self.job,held,self.gen),"timeout")
        self.control("resume")
        self.assertFalse(g.current(self.job,self.gen)["held"])

    def test_controls_during_inference_win(self):
        for manual in (True,False):
            if not manual:
                self.control("pause")
            def probe(job):
                self.control("pause" if manual else "resume")
                return dict(action="IN_FAMILY" if manual else "OUTSIDE")
            with patch.object(g,"probe",probe),patch.object(g,"deadline",return_value=0):
                result=g.check(self.job,self.gen)
            self.assertTrue(result["superseded"])
            self.assertEqual(result["held"],manual)
            if manual:
                self.control("resume")

    def test_single_scheduler(self):
        with g.lock() as held:
            self.assertTrue(held)
            proc=subprocess.run([sys.executable,"-I","-B","-X","utf8","-c",
                                 f"import sys; sys.path.insert(0,{str(S)!r}); import guard as g\n"
                                 "with g.lock() as locked: print(locked)"],
                                capture_output=True,env=self.env,check=True,timeout=10)
            self.assertEqual(proc.stdout.strip(),b"False")
        with g.lock() as held:
            self.assertTrue(held)

    def test_exact_hook_merge_and_remove(self):
        other={"hooks":{"PreToolUse":[{"hooks":[{"type":"command","command":"unrelated"}]}]}}
        g.save(g.HOOKS,other)
        self.assertEqual(g.configure(),"updated")
        self.assertEqual(g.configure(),"unchanged")
        self.assertEqual(g.configure(remove=True),"updated")
        self.assertEqual(g.read(g.HOOKS),other)


if __name__=="__main__":
    unittest.main()
