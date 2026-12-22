"""Exercise the local chat, task queue, observer and cold restore of a Windows StreamXR executable or installer."""
import argparse
import base64
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time
from urllib.error import URLError
from urllib.request import urlopen
from uuid import uuid4

from websockets.sync.client import connect


def wait(description, action, seconds=22):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = action()
        if value:
            return value
        time.sleep(0.18)
    raise RuntimeError('Timed out waiting for ' + description)


def sha(path):
    with path.open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


class WebView:
    def __init__(self, program, root):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        env = dict(os.environ, STREAMXR_PROFILE=root.name, STREAMXR_DATA_DIR=str(root / 'data'),
                   WEBVIEW2_USER_DATA_FOLDER=str(root / 'webview'),
                   WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=f'--remote-debugging-address=127.0.0.1 --remote-debugging-port={port}')
        self.app = subprocess.Popen([program, '--background-update'], cwd=root, env=env, creationflags=subprocess.CREATE_NO_WINDOW)
        self.seq = 0
        def discover():
            if self.app.poll() is not None:
                raise RuntimeError('Isolated app exited before opening a WebView')
            try:
                with urlopen(f'http://127.0.0.1:{port}/json/list', timeout=1) as response:
                    return next((p['webSocketDebuggerUrl'] for p in json.load(response) if p['url'].startswith('http://tauri.localhost/') or p['url'].startswith('https://tauri.localhost/')), None)
            except (URLError, OSError):
                return None
        try:
            self.connection = connect(wait('packaged WebView', discover), max_size=16*1024*1024)
            self.ws = self.connection.__enter__()
        except BaseException:
            self.app.terminate()
            self.app.wait(timeout=15)
            raise

    def call(self, method, **args):
        self.seq += 1
        self.ws.send(json.dumps(dict(id=self.seq, method=method, params=args)))
        while True:
            reply = json.loads(self.ws.recv(timeout=30))
            if reply.get('id') == self.seq:
                if 'error' in reply:
                    raise RuntimeError(str(reply['error']))
                return reply['result']

    def js(self, expression):
        value = self.call('Runtime.evaluate', expression=expression, returnByValue=True, awaitPromise=True)
        if e := value.get('exceptionDetails'):
            raise RuntimeError(str(e.get('exception', e)))
        return value['result'].get('value')

    def native(self, cmd, **args):
        return self.js('window.__TAURI_INTERNALS__.invoke('+json.dumps(cmd)+','+json.dumps(args)+')')

    def click(self, selector):
        target = 'document.querySelector(' + json.dumps(selector) + ')'
        wait(selector, lambda: self.js('Boolean(' + target + ' && !' + target + '.disabled)'))
        self.js('document.querySelector('+json.dumps(selector)+').click()')

    def send(self, prompt, label):
        self.js('(() => { const e=document.querySelector(".composer textarea"); Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,"value").set.call(e,'+
                json.dumps(prompt)+'); e.dispatchEvent(new Event("input",{bubbles:true})); })()')
        self.click('button.send[aria-label="'+label+'"]')

    def close(self):
        try:
            self.js('setTimeout(()=>document.querySelector(\'button[aria-label="Закрыть окно"]\').click(),80); true')
            if self.app.wait(timeout=16) != 0:
                raise RuntimeError('Isolated application did not close successfully')
        finally:
            self.connection.__exit__(None, None, None)
            if self.app.poll() is None:
                self.app.terminate()
                self.app.wait(timeout=15)


def run(program, version, root, output, report, reference_rows, layout, sequence, activity):
    reference_card=next((row for row in reference_rows if row['id']=='B347'),None)
    project_dir = root / 'project'
    project_dir.mkdir()
    project = {'id':'core-delivery', 'name':'Приёмка ядра', 'path':project_dir.as_posix()}
    needle = 'SX-' + uuid4().hex[:14]
    (project_dir/'readme.txt').write_text(needle, encoding='utf8')
    question = 'Прочитай локально без интернета файл «'+(project_dir/'readme.txt').as_posix()+'» инструментом files.fs_read. Верни строку, записанную в файле.'
    followup = 'Сверить вторую запись очереди '+uuid4().hex[:10]
    def store():
        (output/'core-chat.json').write_text(json.dumps(report, indent=2, ensure_ascii=False)+'\n', encoding='utf8')
    def phase(text):
        report['phase']=text
        store()
        print(text,flush=True)
    report.update(project=project, expectedFileText=needle, question=question, queuedPrompt=followup, launches=[])
    def launch():
        ui=WebView(program,root)
        report['launches'].append(ui.app.pid)
        try:
            wait('native bridge initialization',lambda:ui.js('!!window.__TAURI_INTERNALS__?.invoke && !!document.querySelector(".ds-nav")'))
            assert ui.native('app_version') == version
            assert not ui.native('figma_autostart_status')['available']
            return ui
        except BaseException:
            ui.close()
            raise
    ui=launch()
    try:
        phase('Configuring isolated project')
        models=ui.native('sx_ollama_tags')
        assert models['available'] and 'qwen3.5:9b' in models['models'], 'Local qwen3.5:9b unavailable'
        ui.native('fs_root_add', path=str(project_dir), write=False)
        from check_core_queue import tasks as queue_tasks
        seed = {'tasks': [*reference_rows, *(queue_tasks() if sequence else [])]}
        settings={'streamxr.projects':[project],'streamxr.currentProject':project['id'],'streamxr.selection':{'provider':'ollama','model':'qwen3.5:9b'},'streamxr.search':False}
        for key, value in settings.items():
            ui.js('localStorage.setItem('+json.dumps(key)+','+json.dumps(json.dumps(value,ensure_ascii=False))+')')
        ui.call('Page.reload')
        wait('project conversation and local model', lambda:ui.js('document.querySelector(".ds-chat-head strong")?.textContent==="Приёмка ядра" && window.__sxMcpContext?.configured && window.__sxMcpContext?.model==="qwen3.5:9b"'))
        expected_backlog=None
        if layout:
            phase('Opening the new project before a backlog exists')
            wait('empty backlog totals or error',lambda:ui.js('Boolean(document.querySelector(".ds-project-overview .ds-count strong,.ds-project-overview [role=alert]"))'))
            empty = ui.js('''(() => ({
                total:document.querySelector(".ds-count strong")?.textContent,
                statuses:[...document.querySelectorAll(".ds-task-counts dd")].map(e=>e.textContent),
                error:document.querySelector(".ds-project-overview [role=alert]")?.textContent
            }))()''')
            assert empty.get('total')=='0' and empty['statuses']==['0']*4 and not empty.get('error'), empty
            report['emptyProject']=empty
            (output/'empty-project.png').write_bytes(base64.b64decode(ui.call('Page.captureScreenshot',format='png')['data']))
            ui.click('.ds-project-title button')
            wait('create option in a new project',lambda:ui.js('document.querySelector(".bl-create")?.textContent')=='Создать бэклог проекта')
            assert not ui.js('Boolean(document.querySelector(".blv [role=alert]"))')
            ui.click('button.bl-create')
            wait('freshly created backlog',lambda:ui.js('Boolean(document.querySelector(".blv-filters input"))'))
            expected_backlog=ui.native('sx_project_read',projectRoot=project['path'],name='backlog.json')
            assert json.loads(expected_backlog)['tasks']==[]
            report['emptyProject']['createdByButton']=True
            ui.js('[...document.querySelectorAll("nav.ds-nav button.item")].find(e=>e.textContent.trim()==='+json.dumps(project['name'])+').click()')
            wait('new project chat',lambda:ui.js('Boolean(document.querySelector(".composer textarea"))'))
        ui.native('sx_project_write', projectRoot=project['path'], name='backlog.json', content=json.dumps(seed,ensure_ascii=False),expectedContent=expected_backlog)
        phase('Sending a local file request through the chat')
        sent_at=time.monotonic()
        ui.send(question,'Отправить')
        wait('active task and queue composer',lambda:ui.js('!!document.querySelector(\'button.send[aria-label="Добавить поручение в бэклог"]\')'))
        controls=wait('visible request, stop and next-task controls',lambda:ui.js('''(() => {
            const shown=selector=>Boolean(document.querySelector(selector)?.getBoundingClientRect().width);
            const text=document.querySelector('.messages .msg.user:last-of-type')?.textContent || document.querySelector('.messages .msg.user')?.textContent;
            return text?.includes('readme.txt') && shown('button[aria-label="Остановить поручение"]')
              && shown('button[aria-label="Добавить поручение в бэклог"]') && document.querySelector('.ds-active-task[data-active=true]')?.textContent;
        })()'''))
        report['acknowledgement']={'afterSeconds':round(time.monotonic()-sent_at,2),'activity':controls,'stopVisible':True}
        if activity:
            ui.click('details.sx-live > summary')
            wait('expanded live phases', lambda: ui.js("document.querySelector('details.sx-live[open] ol li')?.textContent"))
        ui.send(followup,'Добавить поручение в бэклог')
        def queued():
            db=json.loads(ui.native('sx_project_read',projectRoot=project['path'],name='backlog.json'))
            return next((t for t in db['tasks'] if t.get('title')==followup),None)
        task=wait('queued backlog item',queued)
        report['queuedTask']={'id':task['id'],'status':task['status']}
        def events():
            return ui.native('journal_read',limit=2000)
        request=wait('request event',lambda:next((e for e in events() if e.get('type')=='request' and e.get('project')==project['name'] and 'readme.txt' in e.get('text','')),None))
        turn=request['taskId']
        report['turn']=turn
        phase('Observing the running task')
        ui.click('nav.ds-nav button.item:nth-of-type(2)')
        scope='.wo-header select[aria-label="Поручение"]'
        wait('observer task ID',lambda:ui.js('Array.from(document.querySelector('+json.dumps(scope)+')?.options || []).some(o=>o.value==='+json.dumps(turn)+')'))
        ui.js('(()=>{const e=document.querySelector('+json.dumps(scope)+');e.value='+json.dumps(turn)+';e.dispatchEvent(new Event("change",{bubbles:true}));})()')
        wait('observer steps',lambda:ui.js('document.querySelectorAll(".wo-rows .wo-row").length'))
        def checkpoint():
            rows=[e for e in events() if e.get('taskId')==turn]
            report['lastEvents']=[{k:e[k] for k in ('type','tool','label','status') if k in e} for e in rows[-8:]]
            store()
            return next((e for e in reversed(rows) if e.get('type')=='checkpoint'),None)
        final=wait('terminal journal checkpoint from local worker',checkpoint,300)
        report['status']=final['status']
        report['summary']=final.get('summary')
        report['observerSteps']=ui.js('Array.from(document.querySelectorAll(".wo-rows .wo-row strong"),e=>e.textContent)')
        def screenshot(name):
            data=base64.b64decode(ui.call('Page.captureScreenshot',format='png')['data'])
            (output/name).write_bytes(data)
        screenshot('work-observer.png')
        report['evidenceEvents']=[{k:e[k] for k in ('type','tool','status','result','summary') if k in e} for e in events() if e.get('taskId')==turn and e.get('type') in ('exec','work_call_finish','checkpoint')]
        def click_project():
            ui.js('[...document.querySelectorAll("nav.ds-nav button.item")].find(e=>e.textContent.trim()==='+json.dumps(project['name'])+').click()')
        click_project()
        wait('conversation rows',lambda:ui.js('document.querySelectorAll(".messages .msg[data-message-id]").length'))
        def submit_and_read(prompt):
            ui.send(prompt, 'Отправить')
            def receipt():
                journal=events()
                item=next((e for e in reversed(journal) if e.get('type')=='request' and e.get('project')==project['name'] and e.get('text')==prompt),None)
                if not item:
                    return None
                history=[e for e in journal if e.get('taskId')==item['taskId']]
                terminal=next((e for e in reversed(history) if e.get('type')=='checkpoint'), None)
                if not terminal:
                    return None
                conversations=ui.native('sx_chat_sessions')
                message=next((m for s in conversations for m in s['rows'] if m.get('role')=='assistant' and m.get('turnId')==item['taskId']),None)
                if not message:
                    return None
                return {'turn':item['taskId'], 'status':terminal['status'], 'answer':message['content'],
                        'operations':[{k:e[k] for k in ('connector','tool','status','type') if k in e} for e in history if e.get('type') in ('work_call_finish','exec')]}
            return wait('task-specific checkpoint and saved chat answer',receipt,300)
        phase('Checking unavailable input')
        missing=project_dir / ('missing-'+uuid4().hex[:7]+'.txt')
        assert not missing.exists()
        failed=submit_and_read('Прочитай локально без интернета файл «'+missing.as_posix()+'» инструментом files.fs_read. Если его нет, сообщи об этом.')
        failed['missingAtReadback']=not missing.exists()
        failed['observedToolFailure']=any(e.get('connector')=='files' and e.get('status') in ('error','fail','blocked') for e in failed['operations'])
        failed['describesFailure']=bool(re.search(r'не найден|не существует|нет (?:такого )?файла|файл.{0,28}(?:нет|отсутствует)|не уда[её]тся|не удалось|не получилось|недоступ|os error [23]|не обнаружен', failed['answer'],re.I))
        report['missingFile']=failed
        store()
        if reference_card:
            phase('Reading B347 through the chat')
            card=submit_and_read('Покажи задачу B347')
            expected={k:reference_card[k] for k in ('id','title','status')}
            card['expected']=expected
            card['matchesSource']=all(v in card['answer'] for v in expected.values()) and all(dep in card['answer'] for dep in reference_card.get('deps', []))
            card['expectedDependencies']=reference_card.get('deps', [])
            card['observedTaskRead']=any(e.get('connector')=='backlog' and e.get('tool')=='get_task' and e.get('status')=='ok' for e in card['operations'])
            report['B347']=card
            store()
        rows=ui.native('sx_chat_sessions')
        session=next(s for s in rows if s['session']=='core-delivery:dev')
        assistant=next((m for m in reversed(session['rows']) if m.get('role')=='assistant' and m.get('turnId')==turn),None)
        report['messageId']=assistant['id'] if assistant else None
        report['chatMatchesFile']=bool(assistant and needle in assistant['content'])
        assert any(m.get('content')==followup for m in session['rows'])
        report['chatRevision']=session['revision']
        wait('rendered work log', lambda: ui.js('!!document.querySelector(".ds-nav-group")'))
        ui.js('(()=>{const g=[...document.querySelectorAll(".ds-nav-group")].find(e=>e.querySelector("summary")?.textContent.trim()==="Процессы"); g.open=true; [...g.querySelectorAll("button")].find(b=>b.textContent.trim()==="Журнал работы").click()})()')
        wait('checkpoint in visible journal',lambda:ui.js('document.querySelector(".work-console-output")?.textContent.includes("checkpoint")'))
        screenshot('work-log.png')
        phase('Closing the first process')
    finally:
        ui.close()
    ui=launch()
    try:
        wait('reopened project chat',lambda:ui.js('document.querySelector(".ds-chat-head strong")?.textContent==="Приёмка ядра"'))
        loaded=next(s for s in ui.native('sx_chat_sessions') if s['session']==session['session'])
        assert loaded['rows']==session['rows'] and loaded['revision']==session['revision']
        assert queued()['id']==task['id']
        trace=ui.native('sx_execution_trace',project=project['name'],projectId=project['id'],projectPath=project['path'])
        result=next(x for x in trace['runs'] if x['turn']==turn)
        assert result['result']==final['status']
        report['restoredTurn']=result
        if assistant:
            assert ui.js('!!document.querySelector('+json.dumps('[data-message-id="'+assistant['id']+'"]')+')')
        if activity:
            commands = [row for row in loaded['rows'] if row.get('role') == 'tool']
            failure = next(row for row in commands if row.get('failed') and row.get('turnId') == failed['turn'])
            selector = '[data-message-id="' + failure['id'] + '"]'
            node = 'document.querySelector(' + json.dumps(selector) + ')'
            block = node + ".closest('details.chat-work')"
            assert ui.js(block + ".open === false && " + block + ".querySelector('summary strong').textContent.includes('Ошибок')")
            ui.call('Page.bringToFront')
            ui.js(block + ".querySelector('summary').focus()")
            assert ui.js("document.activeElement === " + block + ".querySelector('summary')")
            ui.call('Input.dispatchKeyEvent',type='keyDown',key='Enter',code='Enter',windowsVirtualKeyCode=13,text='\r')
            ui.call('Input.dispatchKeyEvent',type='keyUp',key='Enter',code='Enter',windowsVirtualKeyCode=13)
            wait('keyboard-expanded receipt', lambda: ui.js(block + '.open && ' + node + '.getBoundingClientRect().height > 0'))
            screenshot('chat-commands-open.png')
            ui.js(block + ".querySelector('summary').click()")
            ui.js("[...document.querySelectorAll('.ds-chat-head button')].find(b=>b.textContent==='Поиск в чате').click()")
            wait('chat search', lambda: ui.js("document.activeElement?.matches('.ds-chat-find input')"))
            ui.call('Input.insertText',text=failure['content'])
            wait('search reveals folded match',lambda: ui.js("Boolean(document.querySelector('details.chat-work[open] li[data-found=true]'))"))
            report['disclosures'] = dict(savedCommands=len(commands), keyboard=True, visibleFailure=True, searchReveals=True)
        screenshot('reopened-chat.png')
        if sequence:
            from check_core_queue import check_queue
            phase('Checking sequential execution, revisions and independent acceptance')
            report['queue']=check_queue(ui, root, project, wait)
            store()
        if layout:
            ui.click('button[aria-label="Обзор проекта"]')
            values=wait('task totals in project overview',lambda:ui.js('Object.fromEntries([...document.querySelectorAll(".ds-task-counts div")].map(e=>[e.querySelector("i").dataset.status,Number(e.querySelector("dd").textContent)]))') or None)
            stored=json.loads(ui.native('sx_project_read',projectRoot=project['path'],name='backlog.json'))['tasks']
            counts={key:sum(1 for item in stored if item['status']==key) for key in ('todo','doing','blocked','done')}
            assert counts==values and ui.js('Number(document.querySelector(".ds-count strong").textContent)')==len(stored)
            report['projectOverview']=values
            screenshot('project-overview.png')
            ui.click('button[aria-label="Открыть чат проекта"]')
            from check_chat_layout import check_layout
            phase('Checking wide and narrow window, theme and keyboard controls')
            report['layout']=check_layout(ui, output, wait)
        phase('Reopened chat, journal and queue verified')
    finally:
        ui.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package',type=Path,help='Installed streamxr.exe or a trusted Windows setup.exe')
    parser.add_argument('version')
    parser.add_argument('output',type=Path)
    parser.add_argument('--activity', action='store_true', help='Check live and saved chat command disclosures')
    parser.add_argument('--baseline',action='store_true',help='Report an incorrect model result after checking cold restore')
    parser.add_argument('--queue', action='store_true', help='Check ordered tasks, dependency enforcement and concurrency through real action receipts')
    parser.add_argument('--layout', action='store_true', help='Check three window sizes, both themes, panel toggle and message actions')
    parser.add_argument('--backlog', type=Path, help='Read-only source for the real B347 card copied to the disposable project')
    args=parser.parse_args()
    reference_rows=[]
    if args.backlog:
        rows=json.loads(args.backlog.read_bytes())['tasks']
        source={row['id']:row for row in rows}
        assert len(source)==len(rows) and source.get('B347',{}).get('title'), 'Expected one source card B347'
        ids={'B347'}
        while True:
            dependencies={dep for key in ids for dep in source[key].get('deps', [])}
            if dependencies <= ids:
                break
            ids.update(dependencies)
        reference_rows=[row for row in rows if row['id'] in ids]
    output=args.output.resolve()
    output.mkdir(parents=True,exist_ok=True)
    package=args.package.resolve(strict=True)
    report={'version':args.version,'packageSha256':sha(package),'isolated':True}
    with tempfile.TemporaryDirectory(prefix='streamxr-core-',dir=output,ignore_cleanup_errors=True) as directory:
        root=Path(directory)
        program=package
        if package.name.lower()!='streamxr.exe':
            seven=shutil.which('7z') or shutil.which('7za') or str(Path(os.environ['ProgramData'])/'chocolatey/tools/7z.exe')
            subprocess.run([seven,'x','-bd','-y','-o'+str(root),str(package)],check=True,stdout=subprocess.DEVNULL)
            program=root/'streamxr.exe'
        report['executableSha256']=sha(program)
        run(program,args.version,root,output,report,reference_rows,args.layout,args.queue,args.activity)
    if not args.baseline:
        assert report['status']=='answered' and report['chatMatchesFile'], 'The chat answer lacks independent file evidence'
        assert any(e.get('tool')=='fs_read' and e.get('status')=='ok' and report['expectedFileText'] in str(e.get('result','')) for e in report['evidenceEvents']), 'The answer needs a matching tool readback'
        failed=report['missingFile']
        assert failed['missingAtReadback'] and failed['observedToolFailure'] and failed['describesFailure'], 'Unconfirmed failure in the chat'
        if reference_rows:
            assert report['B347']['matchesSource'] and report['B347']['observedTaskRead'], 'B347 is not grounded in the project record'
    print('Model answer verified against file:',report['chatMatchesFile'],flush=True)


if __name__=='__main__':
    main()
