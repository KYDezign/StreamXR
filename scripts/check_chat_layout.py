"""Keyboard and responsive-layout checks in the isolated StreamXR window created by check_core_chat_package."""
import base64
import ctypes
from ctypes import wintypes
import hashlib
import json
from pathlib import Path
from urllib.parse import unquote_to_bytes
from xml.etree import ElementTree


def resize_window(ui, width, height, wait):
    user32 = ctypes.WinDLL('user32', use_last_error=True)
    user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
    previous = user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    matches = []
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    current = ui.js('({w:innerWidth,h:innerHeight,scale:devicePixelRatio})')

    @callback_type
    def collect(hwnd, _):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == ui.app.pid:
            rect = wintypes.RECT()
            if user32.GetClientRect(hwnd,ctypes.byref(rect)) and rect.right>100 and rect.bottom>100:
                distance = abs(rect.right-current['w']*current['scale'])+abs(rect.bottom-current['h']*current['scale'])
                matches.append((distance, hwnd, rect.right, rect.bottom))
        return True

    try:
        user32.EnumWindows(collect, 0)
        matches.sort()
        if not matches or matches[0][0]>35 or (len(matches)>1 and matches[0][0]==matches[1][0]):
            raise RuntimeError(f'Cannot match isolated PID {ui.app.pid} to {current}: {matches}')
        hwnd = matches[0][1]
        # Work in physical pixels while accounting for WebView's current scale and native nonclient area.
        rect = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        w = rect.right-rect.left + round((width-current['w'])*current['scale'])
        h = rect.bottom-rect.top + round((height-current['h'])*current['scale'])
        if not user32.SetWindowPos(hwnd, 0, 0, 0, w, h, 0x0002 | 0x0004 | 0x0010):
            raise ctypes.WinError(ctypes.get_last_error())
        wait('native window size', lambda: ui.js(f'Math.abs(innerWidth-{width})<=2 && Math.abs(innerHeight-{height})<=2'))
    finally:
        if previous:
            user32.SetThreadDpiAwarenessContext(previous)


def keyboard(ui, key, code, vk):
    args={'key':key, 'code':code, 'windowsVirtualKeyCode':vk, 'nativeVirtualKeyCode':vk}
    if key == 'Enter':
        ui.call('Input.dispatchKeyEvent',type='keyDown',text='\r',unmodifiedText='\r',**args)
    else:
        ui.call('Input.dispatchKeyEvent',type='rawKeyDown',**args)
    ui.call('Input.dispatchKeyEvent',type='keyUp',**args)


def check_layout(ui, output, wait):
    toggle = '.topbar button[aria-label="Панель работы"]'
    def panel(opened):
        state = 'document.querySelector('+json.dumps(toggle)+').getAttribute("aria-expanded")'
        if ui.js(state) != str(opened).lower():
            ui.click(toggle)
        wait('inspector visibility',lambda:bool(ui.js('document.querySelector(".ds-inspector")?.getBoundingClientRect().width')) == opened)

    dims = """(() => {
      function bounds(s) {
        const e=document.querySelector(s);
        if (!e) return null;
        const r=e.getBoundingClientRect();
        return {x:r.x,y:r.y,right:r.right,bottom:r.bottom,w:r.width,h:r.height};
      }
      return {w:innerWidth,h:innerHeight,scrollWidth:document.documentElement.scrollWidth,
        composer:bounds(".composer"),input:bounds(".composer textarea"), send:bounds(".composer .send"),
        search:bounds(".topbar .ds-search"), history:bounds(".messages"),workspace:bounds(".workspace"),
        field:bounds(".compose-box"),controls:bounds(".ds-window-controls"),header:bounds(".topbar"),
        diagnostic:document.querySelector(".sx-environment")?.textContent || "",inspector:bounds(".ds-inspector")};
    })()"""
    report = {}
    icons = {'Прикрепить файл':'ds-clip.svg','Диктовать сообщение':'ds-mic.svg','Отправить':'ds-send.svg',
             'Панель работы':'ds-eye.svg','Светлая тема':'ds-sun.svg'}
    source_root = Path(__file__).resolve().parents[1]/'frontend/src'
    for label,file in icons.items():
        selector=json.dumps('button[aria-label="' + label + '"] img')
        src=ui.js('document.querySelector('+selector+')?.currentSrc')
        assert src and src.startswith('data:image/svg+xml'), file
        header,payload=src.split(',',1)
        data=base64.b64decode(payload) if ';base64' in header else unquote_to_bytes(payload)
        def drawing(xml):
            tree=ElementTree.fromstring(xml)
            return (tree.get('viewBox'),[(node.get('d'),node.get('fill')) for node in tree.iter('{http://www.w3.org/2000/svg}path')])
        original=(source_root/file).read_bytes()
        assert drawing(data)==drawing(original) and drawing(data)[1], 'Unexpected packaged SVG geometry for '+file
        report.setdefault('svg',{})[file]=hashlib.sha256(original).hexdigest()
    for label, width, height in [('wide',1440,890),('standard',1100,760),('narrow',700,740)]:
        resize_window(ui,width,height,wait)
        panel(label!='narrow')
        scale = ui.js('devicePixelRatio')
        for theme in ('dark','light'):
            pressed=ui.js('document.querySelector(".ds-theme-switch").getAttribute("aria-pressed")')
            if pressed != str(theme=='light').lower():
                ui.click('.ds-theme-switch')
            wait(theme+' theme',lambda:ui.js('document.querySelector(".ds-theme-switch").getAttribute("aria-pressed")')==str(theme=='light').lower())
            before = ui.js(dims)
            ui.js('document.querySelector(".messages").scrollTop=0')
            ui.js('document.querySelector(".messages").scrollTop=document.querySelector(".messages").scrollHeight')
            after = ui.js(dims)
            shot=ui.call('Page.captureScreenshot',format='png')
            file='chat-'+label+'-'+theme+'.png'
            (output/file).write_bytes(base64.b64decode(shot['data']))
            assert after['field']['w'] >= min(780,after['workspace']['w']-55)-2, (label,after)
            assert after['controls']['right'] >= after['header']['right']-20 and after['controls']['y'] < after['search']['bottom'], (label,after)
            assert not any(name in after['diagnostic'].lower() for name in ('gigachat:', 'router:', 'гигачат')), after['diagnostic']
            assert after['scrollWidth'] <= after['w']+1, 'Whole document overflows at '+label
            for key in ('composer','input','send','search'):
                box=after[key]
                assert box and box['w']>1 and box['h']>1 and box['x']>=-1 and box['right']<=after['w']+1, (label,key,box)
            assert 0<=after['search']['y']<80 and after['search']['bottom']<=after['history']['y']+1
            assert -1<=after['workspace']['bottom']-after['composer']['bottom']<=32, (label,after)
            assert after['h']-after['composer']['bottom']<68 and after['composer']['bottom']<=after['h']+1
            assert abs(before['composer']['y']-after['composer']['y'])<2
            report[label+'-'+theme]={**after,'scale':scale,'file':file}
        if label!='narrow':
            panel(False)
            panel(True)
        else:
            before = ui.js(dims)
            panel(True)
            opened = ui.js(dims)
            assert opened['inspector']['w']>0 and abs(opened['composer']['w']-before['composer']['w'])<2
            shot=ui.call('Page.captureScreenshot',format='png')
            (output/'chat-narrow-panel.png').write_bytes(base64.b64decode(shot['data']))
            panel(False)
        report[label+'InspectorToggle']=True
    chat_search='[...document.querySelectorAll(".ds-chat-head button")].find(b=>b.textContent.trim()==="Поиск в чате")'
    assert ui.js(chat_search+'.getBoundingClientRect().bottom <= document.querySelector(".messages").getBoundingClientRect().top+1')
    ui.js(chat_search+'.click()')
    wait('chat search input',lambda:ui.js('Boolean(document.querySelector(\'input[aria-label="Текст в сообщениях"]\'))'))
    ui.js('document.querySelector(\'input[aria-label="Текст в сообщениях"]\').focus()')
    keyboard(ui,'Escape','Escape',27)
    wait('closed chat search',lambda:not ui.js('Boolean(document.querySelector(".ds-chat-find input"))'))
    ui.click('.ds-sessions summary')
    assert ui.js('document.querySelector(".ds-sessions").open && document.querySelector(\'select[aria-label="Сессии чата"]\').options.length>0')
    ui.click('.ds-sessions summary')
    report['chatSearchAndSessions']=True
    actions='[...document.querySelectorAll(".msg.assistant .ds-message-actions")].at(-1)'
    wait('message actions',lambda:ui.js('Boolean('+actions+'?.querySelector("button"))'))
    ui.js(actions+'.querySelector("button").focus()')
    assert ui.js('document.activeElement.textContent.trim()')=='Копировать'
    keyboard(ui,'Tab','Tab',9)
    assert ui.js('document.activeElement.getAttribute("aria-label")')=='Ещё действия с сообщением'
    keyboard(ui,'Enter','Enter',13)
    wait('expanded message menu',lambda:ui.js(actions+'.querySelector("details").open'))
    keyboard(ui,'Tab','Tab',9)
    focused=ui.js('document.activeElement.textContent.trim()')
    assert focused=='В проект…', focused
    assert ui.js('Number(getComputedStyle(document.activeElement).opacity) > 0')
    keyboard(ui,'Escape','Escape',27)
    wait('closed message menu',lambda:not ui.js(actions+'.querySelector("details").open'))
    assert ui.js('document.activeElement.getAttribute("aria-label")')=='Ещё действия с сообщением'
    report['keyboard']={'first':'Копировать','tab':'Ещё действия с сообщением','activated':'Enter','nextAction':focused,'escape':'closed and focus returned'}
    assert not ui.js('Boolean(document.querySelector("#sx-dock-host"))')
    for group, label, selector in [('Процессы','Просмотр','select[aria-label="Концепт"]'),
                                   ('Модели и провайдеры','Выбор локальной модели','input[aria-label="Название модели"]')]:
        ui.click('.ds-nav-toggle')
        menu='[...document.querySelectorAll(".ds-nav-group")].find(el=>el.querySelector("summary").textContent==='+json.dumps(group)+')'
        if not ui.js(menu+'.open'):
            ui.js(menu+'.querySelector("summary").click()')
        button=menu+'.querySelectorAll("button")'
        target='[...'+button+'].find(el=>el.textContent.trim()==='+json.dumps(label)+')'
        assert ui.js('Boolean('+target+'?.getBoundingClientRect().width)'), (group,label)
        ui.js(target+'.focus()')
        keyboard(ui,'Enter','Enter',13)
        wait(label,lambda:ui.js('Boolean(document.querySelector('+json.dumps('.ds-tool-page '+selector)+')?.getBoundingClientRect().width)'))
        assert ui.js('document.querySelector(".section h2")?.textContent')==label
        report.setdefault('narrowNavigation',[]).append(label)
    return report
