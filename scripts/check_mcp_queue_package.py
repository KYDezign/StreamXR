import sys,json,time,tempfile,uuid
from pathlib import Path
sys.path.insert(0,'scripts')
import check_mcp_chat_package as qa
with tempfile.TemporaryDirectory() as temp:
 root=Path(temp)
 d=root/'data/stream-core/mcp'
 for sub in ('active','inbox','results'):(d/sub).mkdir(parents=True)
 i='a'*32
 (d/'active'/(i+'.json')).write_text('{}')
 def query(tool='sx_result'):
  return qa.mcp(root,tool,dict(id=i) if tool=='sx_result' else {})['content'][0]['text']
 for age,ids,live in [(0,[i],True),(22,[i],False),(0,[],False),(0,[i],True)]:
  (d/'desktop.json').write_text(json.dumps(dict(seen=time.time()-age,interface=dict(activeJobIds=ids))))
  assert ('принято приложением, выполняется' in query())==live
  assert ('выполняется: 1' in query('sx_jobs'))==live
 (d/'results'/(i+'.json')).write_text(json.dumps(dict(id=i,status='answered')))
 assert json.loads(query())['status']=='answered'
 assert 'без подтверждения: 0' in query('sx_jobs')
 print('heartbeat, loss, mismatch, recovery, receipt OK',flush=True)

 # Simulate the desktop receipt without launching any real command.
 from concurrent.futures import ThreadPoolExecutor
 for state in ('answered','error'):
  with ThreadPoolExecutor(max_workers=1) as pool:
   f=pool.submit(qa.mcp,root,'sx_action',dict(action='shell.shell_run',arguments=dict(command='python -V')))
   for _ in range(100):
    job=next((d/'inbox').glob('*.json'),None)
    if job:break
    time.sleep(.03)
   assert job
   item=json.loads(job.read_text(encoding='utf8'))
   assert item['action']=='shell.shell_run' and item['arguments']=={'command':'python -V'}
   target=d/'results'/job.name
   job.rename(d/'active'/job.name)
   target.write_text(json.dumps(dict(id=item['id'],status=state,summary='fixture')))
   result=json.loads(f.result()['content'][0]['text'])
   assert result['id']==item['id'] and result['status']==state
 print('inline action receipts OK')
