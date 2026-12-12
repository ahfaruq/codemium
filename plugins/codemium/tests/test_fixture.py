#!/usr/bin/env python3
from __future__ import annotations
import json, subprocess, sys, tempfile
from pathlib import Path

PLUGIN=Path(__file__).resolve().parents[1]
ENGINE=PLUGIN/'engine'

def run(*args,cwd=None,ok=(0,)):
    p=subprocess.run([str(x) for x in args],cwd=cwd,capture_output=True,text=True)
    if p.returncode not in ok:
        print(p.stdout); print(p.stderr,file=sys.stderr); raise AssertionError(f'command failed {p.returncode}: {args}')
    return p.stdout

def main():
    with tempfile.TemporaryDirectory() as td:
        r=Path(td)
        (r/'src/auth').mkdir(parents=True); (r/'tests').mkdir()
        (r/'src/auth/session.py').write_text('def refresh_session(token):\n    return {"token": token}\n')
        (r/'src/notifications.py').write_text('def send_email(order_id):\n    return order_id\n')
        (r/'tests/test_session.py').write_text('from src.auth.session import refresh_session\n\ndef test_refresh_session():\n    assert refresh_session("x")["token"] == "x"\n')
        run('git','init','-q',cwd=r); run('git','config','user.email','fixture@example.com',cwd=r); run('git','config','user.name','Fixture',cwd=r); run('git','add','.',cwd=r); run('git','commit','-qm','initial',cwd=r)
        run(sys.executable,ENGINE/'project_brain.py','--root',r,'init')
        model_profile=json.loads((r/'.codemium/model-profile.json').read_text())
        assert model_profile['schema_version']==3
        assert model_profile['generic_reasoning']['FAST']['preferred_class']=='economy'
        assert model_profile['generic_reasoning']['CRITICAL']['preferred_class']=='frontier'
        assert model_profile['host_profiles']['codex']['effort_by_depth']['FAST']['preferred_effort']=='low'
        assert model_profile['host_profiles']['codex']['effort_by_depth']['CRITICAL']['preferred_effort']=='xhigh'
        for host in ['claude-code','gemini-cli','cursor','opencode']:
            assert model_profile['host_profiles'][host]['control']=='host_owned_unless_documented_per_task_control'

        # Project Brain initialization must migrate transient ignore rules without
        # destroying user-owned .codemium/.gitignore entries.
        state_ignore=r/'.codemium/.gitignore'
        state_ignore.write_text('custom-local-rule/\n')
        run(sys.executable,ENGINE/'project_brain.py','--root',r,'init')
        ignored=set(x.strip() for x in state_ignore.read_text().splitlines() if x.strip())
        assert 'custom-local-rule/' in ignored
        for entry in ['runtime/','repository/','tasks/active.json','tasks/completed/']:
            assert entry in ignored, entry

        out=json.loads(run(sys.executable,ENGINE/'project_brain.py','--root',r,'add-decision','--text','Auth sessions rotate in the auth module','--source','src/auth/session.py'))
        assert out['id']=='D0001'
        run(sys.executable,ENGINE/'repo_graph.py','build','--root',r)
        graph=json.loads((r/'.codemium/repository/graph.json').read_text())
        assert graph['file_count']==3
        assert any('refresh_session' in f['symbols'] for f in graph['files'])
        run(sys.executable,ENGINE/'test_map.py','build','--root',r)

        # Generic/core contract does not assume a vendor effort label.
        task=json.loads(run(sys.executable,ENGINE/'task_compiler.py','--root',r,'--request','Fix auth refresh bug that logs users out'))
        assert task['type']=='FIX' and task['risk']=='high' and task['depth']=='CRITICAL'
        assert task['reasoning']['host']=='generic'
        assert task['reasoning']['reasoning_class']=='frontier'
        assert task['reasoning']['preferred_effort'] is None

        for request, expected in [('Build fixture','BUILD'),('Add suffix support','BUILD'),('Add tests for fixtures','TEST'),('Fix failing tests','FIX')]:
            classified=json.loads(run(sys.executable,ENGINE/'task_compiler.py','--root',r,'--no-write','--request',request))
            assert classified['type']==expected, classified

        # Codex adapter mapping is inferred from a GPT model.
        forced_fast=json.loads(run(sys.executable,ENGINE/'task_compiler.py','--root',r,'--no-write','--depth','fast','--model','gpt-5.6-sol','--host-effort','low','--request','Fix auth refresh bug that logs users out'))
        assert forced_fast['requested_depth']=='fast' and forced_fast['depth']=='CRITICAL' and 'escalated' in forced_fast['depth_reason']
        assert forced_fast['reasoning']['host']=='codex'
        assert forced_fast['reasoning']['preferred_effort']=='xhigh'
        assert forced_fast['reasoning']['alignment']=='host_below_minimum'

        trivial=json.loads(run(sys.executable,ENGINE/'task_compiler.py','--root',r,'--no-write','--depth','fast','--model','gpt-5.6-sol','--host-effort','xhigh','--request','Change css spacing on card'))
        assert trivial['depth']=='FAST', trivial
        assert not trivial.get('structural_risk',{}).get('escalated'), trivial
        assert trivial['reasoning']['reasoning_class']=='economy'
        assert trivial['reasoning']['preferred_effort']=='low'
        assert trivial['reasoning']['alignment']=='host_above_preferred'

        normal=json.loads(run(sys.executable,ENGINE/'task_compiler.py','--root',r,'--no-write','--model','gpt-5.6-sol','--request','Build profile preferences page'))
        assert normal['depth']=='NORMAL' and normal['reasoning']['preferred_effort']=='medium'

        deep=json.loads(run(sys.executable,ENGINE/'task_compiler.py','--root',r,'--no-write','--model','gpt-5.6-sol','--request','Investigate intermittent queue race bug'))
        assert deep['depth']=='DEEP' and deep['reasoning']['preferred_effort']=='high'

        # Non-Codex hosts retain portable depth without inventing vendor effort changes.
        for host in ['claude-code','gemini-cli','cursor','opencode']:
            portable=json.loads(run(sys.executable,ENGINE/'task_compiler.py','--root',r,'--no-write','--host',host,'--depth','deep','--request','Build profile preferences page'))
            assert portable['depth']=='DEEP' and portable['reasoning']['host']==host
            assert portable['reasoning']['reasoning_class']=='strong'
            assert portable['reasoning']['preferred_effort'] is None
            assert portable['reasoning']['alignment']=='host_owned'

        standalone=json.loads(run(sys.executable,ENGINE/'reasoning_profile.py','--depth','fast','--host','codex','--model','gpt-5.6-sol','--host-effort','xhigh'))
        assert standalone['preferred_effort']=='low' and standalone['alignment']=='host_above_preferred'
        for host in ['claude-code','gemini-cli','cursor','opencode']:
            portable=json.loads(run(sys.executable,ENGINE/'reasoning_profile.py','--depth','critical','--host',host))
            assert portable['host']==host and portable['reasoning_class']=='frontier'
            assert portable['preferred_effort'] is None and portable['alignment']=='host_owned'

        ws=json.loads(run(sys.executable,ENGINE/'working_set.py','--root',r,'--query','auth refresh session','--top','5'))
        assert any(x['path']=='src/auth/session.py' for x in ws['files'])
        (r/'src/auth/session.py').write_text('def refresh_session(token):\n    if not token:\n        raise ValueError("token required")\n    return {"token": token}\n')
        impact=json.loads(run(sys.executable,ENGINE/'impact.py','--root',r,'--git-diff'))
        assert 'src/auth/session.py' in impact['changed_files'] and impact['blast_radius']=='high'
        scope=json.loads(run(sys.executable,ENGINE/'scope_guard.py','--root',r,'--strict'))
        assert scope['status']=='pass'
        miss=json.loads(run(sys.executable,ENGINE/'cache.py','--root',r,'check','--kind','search','--key','refresh_session callers'))
        assert miss['hit'] is False
        run(sys.executable,ENGINE/'cache.py','--root',r,'record','--kind','search','--key','refresh_session callers','--result-ref','E0001')
        hit=json.loads(run(sys.executable,ENGINE/'cache.py','--root',r,'check','--kind','search','--key','refresh_session callers'))
        assert hit['hit'] is True
        health=json.loads(run(sys.executable,ENGINE/'health.py','--root',r)); assert health['initialized'] is True
        tel=json.loads(run(sys.executable,ENGINE/'telemetry.py','--root',r)); assert 'approx_text_tokens_if_all_loaded' in tel
    print('PASS: Codemium fixture + Project Brain privacy + portable host/depth/reasoning policy')
if __name__=='__main__': main()
