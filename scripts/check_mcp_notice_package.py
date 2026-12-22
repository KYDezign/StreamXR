"""Run only against a completed local release. Uses a disposable profile."""
import json
import tempfile
import uuid
from pathlib import Path
from check_mcp_chat_package import WebView, program, wait, summary, mcp

def check(root):
    app=WebView(program,root)
    try:
        wait('chat', lambda:app.js('!!document.querySelector(".composer")'))
        project=dict(id='test-mcp',name='MCP QA',path=str(root))
        for k,v in {'streamxr.projects':[project],'streamxr.currentProject':project['id']}.items():
            app.js('localStorage.setItem('+json.dumps(k)+','+json.dumps(json.dumps(v))+')')
        app.call('Page.reload')
        wait('project',lambda:app.js('document.querySelector(".ds-chat-head strong")?.textContent==="MCP QA"'))
        app.click(summary)
        def select(label,value):
            app.js(f"""(()=>{{const el=document.querySelector('select[aria-label="{label}"]'); el.value={json.dumps(value)};el.dispatchEvent(new Event('change',{{bubbles:true}}))}})()""")
        select('Канал общения','mcp')
        wait('Codex',lambda:app.js("""!!document.querySelector('select[aria-label="Клиент MCP"] option[value="Codex"]') || document.querySelector('select[aria-label="Клиент MCP"]')?.innerText.includes("Codex")"""))
        select('Клиент MCP','Codex')
        models=app.native('sx_codex_models')
        if models:
            wait('model list',lambda:app.js("""document.querySelector('select[aria-label="Модель MCP"]').options.length""")>=len(models)+1)
            select('Модель MCP',models[0])
            assert models[0] in app.js("document.querySelector('.chat-controls summary').innerText")
        print('catalog',len(models),flush=True)
        app.click(summary)
        def ready():
            path=root/'data/stream-core/mcp/desktop.json'
            return path.exists() and json.loads(path.read_text(encoding='utf8'))['interface'].get('projectId')==project['id']
        wait('server',ready)
        args=dict(id=str(uuid.uuid4()),projectId=project['id'],client='Codex',text='MCP-Delivery-QA')
        for dup in (False, True):
            reply=mcp(root,'sx_message',args)
            assert not reply.get('isError'),reply
            out=json.loads(reply['content'][0]['text'])
            print(out,flush=True)
            assert out['data']['rendered'] and out['data']['duplicate']==dup
        assert mcp(root,'sx_message',dict(args,text='conflict')).get('isError')
        assert mcp(root,'sx_message',dict(args,projectId='wrong')).get('isError')
        assert app.js("document.body.innerText.split('MCP-Delivery-QA').length===2")
        print('direct message and duplicate protection OK')
    finally:
        app.close()
if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='sxnotice',ignore_cleanup_errors=True) as folder:
        check(Path(folder))

