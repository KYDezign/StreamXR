"""Exercise the normal external action queue of a disposable StreamXR restricted project."""
import hashlib
import json
from uuid import uuid4


def tasks():
    page = [{'id': f'Q{i:03}', 'title': f'Архив приёмки {i}', 'status': 'done', 'deps': []} for i in range(100)]
    return [*page,
            {'id':'Q701','title':'Сверить размер контрольного файла','status':'todo','deps':[]},
            {'id':'Q702','title':'Сверить SHA-256 контрольного файла','status':'todo','deps':['Q701']}]


def check_queue(ui, root, project, wait):
    mcp = root/'data/stream-core/mcp'
    for stage in ('inbox','active','results'):
        (mcp/stage).mkdir(parents=True,exist_ok=True)
    checked = []
    def send(action, args, expected='answered'):
        job = uuid4().hex
        target = mcp/'inbox'/(job+'.json')
        temporary = target.with_suffix('.tmp')
        temporary.write_text(json.dumps({'id':job,'action':action,'arguments':args},ensure_ascii=False),encoding='utf8')
        temporary.replace(target)
        result = mcp/'results'/target.name
        result_text = wait(action,lambda:result.read_text(encoding='utf8') if result.exists() else None)
        receipt=json.loads(result_text)
        assert receipt['id']==job and receipt['action']==action
        assert receipt['status']==expected, (action,expected,receipt)
        checked.append({'action':action,'status':expected,'job':job})
        return receipt['data'] if expected=='answered' else receipt['summary']

    target = {'project':project['name']}
    def lookup():
        listing = send('list_tasks',{'ids':['Q701','Q702']})
        assert listing['total']==2
        return {row['id']:row for row in listing['tasks']}
    def durable():
        return json.loads(ui.native('sx_project_read',projectRoot=project['path'],name='backlog.json'))
    send('list_tasks',{'limit':101},'error')
    send('list_tasks',{'offset':-1},'error')
    first_page=send('list_tasks',{'limit':100})
    assert first_page['nextOffset']==100 and 'Q702' not in {row['id'] for row in first_page['tasks']}
    tail=send('list_tasks',{'offset':100,'limit':100})
    assert tail['nextOffset'] is None and {'Q701','Q702'} <= {row['id'] for row in tail['tasks']}
    origin=lookup()
    original=send('read_queue',target)
    peer_dir = root/'second-project'
    peer_dir.mkdir()
    peer_name = 'Проверка второго проекта'
    ui.native('fs_root_add', path=str(peer_dir), write=False)
    peer = send('create_project', {'name':peer_name, 'path':peer_dir.as_posix()})
    assert peer['created'] and peer['name']==peer_name
    primary = durable()
    peer_tasks = [t for t in primary['tasks'] if t['id'] in origin]
    peer_seed = {'tasks':peer_tasks}
    if 'execution' in primary:
        peer_seed['execution'] = primary['execution']
    ui.native('sx_project_write', projectRoot=peer['path'], name='backlog.json',
              content=json.dumps(peer_seed,ensure_ascii=False), expectedContent=None)
    peer_queue=send('read_queue',{'project':peer_name})
    assert peer_queue['plan']==original['plan'] and peer_queue['revision']!=original['revision']
    peer_card=lookup()['Q701']
    assert peer_card['title']==origin['Q701']['title'] and peer_card['revision']!=origin['Q701']['revision']
    edited=send('update_task',{'id':'Q701','note':'Проверка второго проекта','expected_revision':peer_card['revision']})
    assert edited['revision']==lookup()['Q701']['revision']
    send('open_project',{'id':project['id']})
    assert lookup()==origin and durable()==primary
    start={**target,'current':'Q701','next':['Q702'],'expected_revision':original['revision']}
    selected=send('set_queue',start)
    assert selected['plan']['current']=='Q701' and selected['plan']['next']==['Q702']
    assert durable()['execution']==selected['plan']
    assert 'изменилась' in send('set_queue',start,'error')
    cards=lookup()
    assert cards['Q701']['status']=='doing'
    assert cards['Q702']['deps']==['Q701']
    file=root/'project/readme.txt'
    evidence1=f'Файл readme.txt перечитан: {len(file.read_bytes())} байт.'
    evidence2='Повторное чтение SHA-256 readme.txt: '+hashlib.sha256(file.read_bytes()).hexdigest()
    def accept(key, revision, fact, status='answered'):
        return send('record_task_result',{**target,'id':key,'expected_revision':revision,'evidence':fact},status)
    before=durable()
    assert 'очереди' in accept('Q702',cards['Q702']['revision'],evidence2,'error')
    assert 'изменилась' in accept('Q701',origin['Q701']['revision'],evidence1,'error')
    assert durable()==before, 'A denied request changed the stored tasks or execution plan'
    result=accept('Q701',cards['Q701']['revision'],evidence1)
    assert result['evidence']==evidence1 and result['status']=='done'
    advanced=send('read_queue',target)
    assert advanced['plan']['current']=='Q702' and not advanced['plan']['next']
    confirmed=lookup()
    assert confirmed['Q701']['status']=='done' and confirmed['Q702']['status']=='todo'
    repeated=accept('Q701',confirmed['Q701']['revision'],evidence1)
    assert repeated['revision']==confirmed['Q701']['revision'] and repeated['evidence']==evidence1
    second=accept('Q702',confirmed['Q702']['revision'],evidence2)
    assert second['evidence']==evidence2
    final=durable()
    assert not final['execution']['current'] and not final['execution']['next']
    observed={row['id']:row.get('evidence') for row in final['tasks'] if row['id'] in origin}
    assert observed=={'Q701':evidence1,'Q702':evidence2}
    return {'operations':checked,'savedEvidence':observed,'afterFirst':advanced['plan'],
            'assignedNextStatus':confirmed['Q702']['status'],'finalPlan':final['execution']}
