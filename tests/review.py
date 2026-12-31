"""Independent, repeatable offline rounds. Each round runs in a fresh Python process."""
import json, os, subprocess, sys, time
from pathlib import Path
from datetime import datetime

root=Path(__file__).resolve().parents[1]
plugin=Path(os.environ.get("MG_VERIFY_PLUGIN") or root/"plugins/codex-model-guard")
sources={"q":(root/"tests/test_quality.py","Quality"),"p":(root/"tests/test_plugin.py","PluginTests"),
         "g":(plugin/"runtime/codex-model-guard/scripts/test_panel.py","PanelTests")}
rounds=[
("源码解析、清单与许可","q","sources checksums attribution"),
("指纹库校验、版本覆盖及篡改拒绝","q","bank"),
("双语题面、取值范围与抽样去重","q","prompts probe_limits"),
("一至三份回答的真实离线评分、截断样本","q","score_batches failed_fork_text_excluded"),
("库外概率、跨版本汇总及临界值","q","unknown_and_boundary invalid_inputs closest_model"),
("单家族 50% 规则和旧数据回放","g","fifty_percent_for_either_family historical_recalculation_never_creates_a_hold"),
("检测间隔、过期任务和手动操作优先级","q","cadence manual_race"),
("自动暂停、复查恢复和不同步的执行状态","g","schedule_and_automatic_recovery verdict_independent_from_gate"),
("旧任务回报、暂停确认与准确通知","q","gates"),
("等待超时、手动暂停与解除","g","expired_acknowledgement_is_not_paused manual_gate_release"),
("失败重试、退避与恢复原周期","g","scheduler_automatically_retries_and_resets paused_retry_and_manual_policy preflight_failure_and_probe_exception_schedule_retry"),
("全局设置、单独设置和重复保存","g","scoped_policy_and_rate unchanged_settings_do_not_create_log"),
("重复策略、参数类型和失效配置","q","duplicate_policy"),
("重测并发、避免重复扣费和轮次切换","g","manual_measurement_while_active changed_turn_cancels_manual_request stale_controls_and_inflight"),
("已停止对话的保留边界和单次重测","g","recent_one_shot_never_controls_original stopped_window_uses_only_finished_measurements latest_valid_measurement_wins_over_controls"),
("名称冲突、日志去重和状态缓存","g","named_groups_with_identical_prefix result_visible_before_final_batch_and_no_duplicate invalidate_status_after_rollout_changes"),
("历史容错、重试用词与看板重启恢复","q","log_integrity copy listener_restart"),
("看板本机接口、写入授权及输入校验","g","local_http"),
("插件清单、MCP 握手、参数与离线处理","p","metadata handshake bad_arguments unavailable"),
("只读总览、名称筛选及日志顺序","p","status_is_aggregate conversations recent_log")]
rows=[]
for i,(scope,source,tests) in enumerate(rounds,1):
    path,cls=sources[source]
    tick=time.perf_counter()
    res=subprocess.run([sys.executable,"-I","-B","-X","utf8",str(path)]+[cls+".test_"+t for t in tests.split()],
                       capture_output=True,encoding="utf-8",timeout=60)
    duration=round(time.perf_counter()-tick,3)
    ok=res.returncode==0 and "OK" in res.stderr and "skipped" not in res.stderr
    rows.append(dict(round=i,scope=scope,passed=ok,tests=tests.split(),time=datetime.now().astimezone().isoformat(timespec="seconds"),seconds=duration))
    print("%02d %s %s"%(i,"PASS" if ok else "FAIL",scope),flush=True)
    if not ok: print(res.stdout,res.stderr)
if len(sys.argv)>1:
    Path(sys.argv[1]).write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")
print("Passed",sum(r["passed"] for r in rows),"rounds,",sum(len(r["tests"]) for r in rows),"tests")
if not all(r["passed"] for r in rows):sys.exit(1)
