"""Check native file reads and cold replay of controlled journal events in an isolated installation profile."""
from pathlib import Path
import argparse
from tempfile import TemporaryDirectory
from check_core_chat_package import WebView, wait

def launch(program, root, version):
    ui=WebView(str(program),root)
    try:
        wait('sidebar ready', lambda: ui.js("!!document.querySelector('.ds-nav')"))
        assert ui.native('app_version') == version
    except BaseException:
        ui.close()
        raise
    return ui

def check(program, version):
    with TemporaryDirectory(prefix='streamxr-step-',ignore_cleanup_errors=True) as directory:
        root=Path(directory)
        project=root/'project'
        project.mkdir()
        target=project/'expected.txt'
        old={'type':'exec','taskId':'turn','tool':'legacy','status':'ok'}
        scope={'project':'Sample','projectId':'p','planId':'approved','workTask':'B01','taskId':'turn'}
        ui=launch(program, root, version)
        try:
            ui.native('fs_root_add',path=str(project),write=False)
            def record(event):
                ui.native('journal_append',event=event)
            record(dict(scope,type='request',text='Read project file'))
            record(old)
            rejected=ui.native('ontology_check_plan',plan={'steps':[{'editor':'blender','tool':'ue_session'}]})
            assert not rejected['conforms']
            record(dict(scope,workTask='B02',type='preflight_reject',tool='ue_session',status='error'))
            for attempt in ('first','second'):
                if attempt=='second':
                    target.write_text('real retry evidence',encoding='utf8')
                record(dict(scope,type='work_call_start',callId=attempt,tool='fs_read',status='running'))
                try:
                    result=ui.native('fs_call',tool='fs_read',arguments={'path':str(target)})
                except RuntimeError as error:
                    assert attempt=='first', str(error)
                    status='error'
                else:
                    assert attempt=='second' and 'real retry evidence' in str(result),result
                    status='ok'
                record(dict(scope,type='work_call_finish',callId=attempt,tool='fs_read',status=status))
        finally:
            ui.close()
        ui=launch(program, root, version)
        try:
            steps=ui.native('sx_execution_trace',project='Sample',projectId='p')['runs'][0]['steps']
            assert [(s['type'],s['callId'],s['workTask'],s['status']) for s in steps]==[
                ('exec',None,None,'ok'),('preflight_reject',None,'B02','error'),
                ('work_call_finish','first','B01','error'),('work_call_finish','second','B01','ok')],steps
            assert [s['planId'] for s in steps]==[None,'approved','approved','approved']
            print(version, 'cold restart checks passed: legacy, rejection, failed and successful file reads',flush=True)
        finally:
            ui.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", type=Path)
    parser.add_argument("version")
    args = parser.parse_args()
    check(args.program.resolve(strict=True), args.version)
