"""Check the packaged client without changing the user's session or calling a model."""
import json
import tempfile
import time
from pathlib import Path
from uuid import uuid4

from check_mcp_chat_package import program, WebView, wait, run, mcp


def check(root):
    run(root)
    path = next(p for p in (root/'data/stream-core/chats').glob('*.json')
                if 'MCP-OK-44' in p.read_text(encoding='utf8'))
    data = json.loads(path.read_text(encoding='utf8'))
    rows = data['rows']
    for i in range(45):
        rows.append(dict(id=str(uuid4()), role='assistant', content='History row '+str(i)))
    rows.extend([
        dict(id=str(uuid4()), role='user', content='Timing test', time=5000),
        dict(id=str(uuid4()), role='system', content='СТРИМ: задача «тест» · агенты: stream', turnId='t'),
        dict(id=str(uuid4()), role='system', content='СТРИМ: опыт найден локально (QA49)', turnId='t'),
        dict(id=str(uuid4()), role='assistant', content='Timed answer', meta='GigaChat', phases=['Думаю'], turnId='t', time=7100)])
    tickets = []
    for i in range(2):
        now = int(time.time()*1000)
        ticket = dict(id=str(uuid4()), client='Qwen', model='Qwen3.8-Max')
        tickets.append(ticket)
        rows.append(dict(id=ticket['id'], role='user', content='Question '+str(i), time=now,
                         mcpChat=dict(client=ticket['client'], model=ticket['model'], status='pending', expires=now+900000)))
    path.write_text(json.dumps(data), encoding='utf8')
    app = WebView(program, root)
    try:
        wait('fixture', lambda: app.js("document.body.innerText.includes('Timed answer')"))
        assert app.js("document.querySelectorAll('.chat-progress details:not([open])').length===4 && !document.body.innerText.includes('QA49')")
        assert app.js("document.querySelectorAll('.chat-progress summary')[1].innerText.includes('2,1 с')")
        app.js("document.querySelectorAll('.chat-progress summary')[1].click()")
        wait('notes', lambda: app.js("document.body.innerText.includes('QA49')"))
        app.js("document.querySelector('.messages').scrollTop=150")
        time.sleep(.5)
        before = app.js("document.querySelector('.messages').scrollTop")
        assert before > 0
        for i, ticket in enumerate(tickets):
            if i:
                app.js("(()=>{const e=document.querySelector('.messages');e.scrollTop=e.scrollHeight})()")
                time.sleep(.4)
            args = dict(ticket, reply='Receipt '+str(i))
            assert not mcp(root, 'sx_chat', args).get('isError')
            wait('delivery', lambda: app.js(f"document.body.innerText.includes('Receipt {i}')"))
            time.sleep(.3)
            if i:
                assert app.js("(()=>{const e=document.querySelector('.messages');return e.scrollHeight-e.scrollTop-e.clientHeight<3})()")
            else:
                after = app.js("document.querySelector('.messages').scrollTop")
                print('scroll', before, after, flush=True)
                assert abs(after-before)<2
        print('follow tail OK')
    finally:
        app.close()


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='scrollcheck', ignore_cleanup_errors=True) as folder:
        check(Path(folder))
