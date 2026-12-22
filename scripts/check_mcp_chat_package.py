"""Run on Windows after installing the candidate. No cloud model is contacted."""
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path
from check_core_chat_package import WebView, wait

program = Path('frontend/src-tauri/target/release/streamxr.exe').resolve()
server = program.parent/'resources/mcp/streamxr_mcp_server.js'
summary = '.composer .chat-controls summary'


def mcp(root, name, args):
    request = dict(jsonrpc='2.0', id=1, method='tools/call', params=dict(name=name, arguments=args))
    result = subprocess.run(['node', str(server)], env=dict(os.environ, STREAMXR_DATA_DIR=str(root/'data')),
                            input=json.dumps(request)+'\n', capture_output=True, encoding='utf8', timeout=22,
                            creationflags=subprocess.CREATE_NO_WINDOW, check=True)
    return json.loads(result.stdout)['result']


def run(root):
    (root/'data/stream-core/mcp').mkdir(parents=True)
    app = WebView(program, root)
    try:
        wait('chat', lambda: app.js("!!document.querySelector('.composer .chat-controls')"))
        assert not app.js("!!document.querySelector('.topbar .ds-controls')")
        app.click(summary)
        app.js("""(()=>{const e=document.querySelector('.chat-controls select');e.value='mcp';e.dispatchEvent(new Event('change',{bubbles:true}))})()""")
        wait('profile', lambda: app.js("document.querySelectorAll('.chat-route select')[1]?.options?.length>=3"))
        print(app.js("document.querySelector('.chat-controls summary').innerText"),flush=True)
        assert app.js("""(()=>{const p=document.querySelector('.chat-controls .ds-controls-panel').getBoundingClientRect();
            return p.width>0 && p.left>=0 && p.right<=innerWidth && p.top>=0 && p.bottom<=innerHeight})()""")
        app.click(summary)
        app.send('MCP-QA-44', 'Отправить')
        time.sleep(2)
        print(app.js("document.querySelector('.ds-copy-status')?.innerText"), flush=True)
        def pending():
            for path in (root/'data/stream-core/chats').glob('*.json'):
                for row in json.loads(path.read_text(encoding='utf8'))['rows']:
                    if row.get('content')=='MCP-QA-44' and row.get('mcpChat'): return row
        row = wait('pending message',pending,8)
        print('request saved',flush=True)
        args=dict(id=row['id'],client='Qwen',model='Qwen3.8-Max')
        assert mcp(root,'sx_chat',dict(args,model='wrong')).get('isError')
        got=mcp(root,'sx_chat',args)
        assert json.loads(got['content'][0]['text'])['question']=='MCP-QA-44',got
        answer=dict(args,reply='MCP-OK-44')
        result=mcp(root,'sx_chat',answer)
        assert not result.get('isError'),result
        assert mcp(root,'sx_chat',answer).get('isError')
        wait('one answer',lambda:app.js("document.querySelectorAll('.msg.assistant').length===1 && document.body.innerText.includes('MCP-OK-44')"))
        print('read, reply, wrong model, duplicate OK',flush=True)
    except Exception:
        print(app.js("document.body.innerText.slice(-520)"))
        raise
    finally:
        app.close()
    app=WebView(program,root)
    try:
        wait('restored model and reply',lambda:app.js("document.querySelector('.chat-controls summary')?.innerText.includes('Qwen3.8-Max') && document.body.innerText.includes('MCP-OK-44')"))
        print('cold restore OK')
    finally:
        app.close()


if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='sxchat',ignore_cleanup_errors=True) as folder:
        run(Path(folder))
