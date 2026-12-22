"""Declarative layouts. A planner selects bands, order, spacing and shared services."""
import math
from . import scene_plan as plan

def bounds(items):
    rects=[]
    for item in items:
        x,y=item["x"],item["y"]
        w,d=item["w"],item["d"]
        if item['yaw']%180:w,d=d,w
        rects.append((x-w/2,y-d/2,x+w/2,y+d/2))
    return (min(r[0] for r in rects),min(r[1] for r in rects),
            max(r[2] for r in rects),max(r[3] for r in rects))

def arrange(cfg,data):
    sizes={k:bounds(v) for k,v in data['items'].items()}
    dims={k:[round(x1-x0),round(y1-y0)] for k,(x0,y0,x1,y1) in sizes.items()}
    if cfg['base']:dims['BASE']=[236,146]
    response=plan.request(
        "Ты Рой, проектировщик 3D-макета. Следуй замечаниям последней сверки сверху в previous. Устрани пустоты "
        "и разрозненные площадки. Сам перекомпонуй учебную сцену. Размести в 4–6 плотных поперечных рядах "
        "похожие по глубине и назначению участки. Примерная ширина рядов может отличаться. Не вычисляй координаты и точный оптимум. "
        "Учитывай предоставленные габариты в метрах. Строго в rows дай только ID через пробел "
        "и перевод строки между рядами. Каждый ID ровно раз включая BASE в середине, если он дан. В gap запиши "
        "целое от 14 до 22 (метры), в surface одно из concrete, steel, dark, в services через пробел "
        "выбери виды общей инфраструктуры road, rack, pipe, обязательно свяжи участки. В note и gaps дай по 1 короткому предложению. "
        "Приведи в gaps конкретные пробелы в составе, неизвестные контуры и размеры. Без реальных координат.",
        dict(goal=cfg['topic'],previous=data.get('audit','')[:950],sizes=dims,
             names={z['id']:z['label'] for z in data['zones']},base=cfg['base_label'],
             findings=[dict(title=s['title'],kind=s['kind'],text=s['excerpt'][:260]) for s in data.get('more',[]) if s['kind']=='page']),
        dict(rows=1400,gap=8,surface=16,services=40,note=850,gaps=900),6000)
    rows=[line.replace(',',' ').split() for line in response['rows'].splitlines() if line.strip()]
    if (not 2<=len(rows)<=9 or sorted(k for row in rows for k in row)!=sorted(dims)
            or not 14<=int(response["gap"])<=22 or response["surface"] not in ('concrete','steel','dark')
            or not set(response["services"].split())<={'road','rack','pipe'}):
        raise ValueError("arrangement")
    return dict(response,rows=rows,gap=int(response["gap"]))

def compose(data,has_base,*,max_items=plan.LIMIT):
    spec=data['layout']
    rows=spec['rows']
    gap=spec['gap']
    services=spec["services"].split()
    rects={k:bounds(v) for k,v in data['items'].items()}
    if has_base:rects['BASE']=(-122,-73,114,73)
    if sorted(r for row in rows for r in row)!=sorted(rects):raise ValueError('layout scope')
    widths=[sum(rects[k][2]-rects[k][0]+gap for k in row) for row in rows]
    depths=[max(rects[k][3]-rects[k][1] for k in row)+gap for row in rows]
    width=max(widths)
    moves={}
    decor=[]
    def add(kind,x,y,z,w,d,h,material,yaw=0):
        decor.append(dict(kind=kind,x=x,y=y,z=z,w=w,d=d,h=h,material=material,yaw=yaw))
    y=0
    for row,w,h in zip(rows,widths,depths):
        x=(width-w)*.5
        for key in row:
            a,b,c,d=rects[key]
            length=c-a
            cx=x+(length+gap)/2
            cy=y+h/2
            moves[key]=(cx-(a+c)/2,cy-(b+d)/2)
            add('box',cx,cy,-.45,length+3,d-b+3,.44,spec['surface'])
            if 'road' in services:
                add('road',x,y+h/2,.01,h-6,5,.06,'dark',90)
            x+=length+gap
        if 'road' in services:
            add('road',x,y+h/2,.01,h-6,5,.06,'dark',90)
            add('road',width/2,y,.01,width,6,.06,'dark')
        if 'rack' in services or 'pipe' in services:
            # Standard corridor, no through-road columns. Stanchions clear the roadway.
            spans=math.ceil(width/17)
            span=width/spans
            if 'rack' in services:
                for i in range(spans):
                    add('rack',(i+.5)*span,y,0,span,8,7,'steel')
            if 'pipe' in services and 'rack' in services:
                for line in (-1,0,1):
                    add('pipe',width/2,y+line,7,width,.6,.6,'teal' if line==0 else 'steel')
        y+=h
    if 'road' in services:add('road',width/2,y,.01,width,6,.06,'dark')
    add('box',width/2,y/2,-1,width+12,y+12,.54,'dark')
    ox,oy=moves.get('BASE',(width/2,y/2))
    def move(items,dx,dy):
        return [dict(o,x=round(o['x']+dx-ox,4),y=round(o['y']+dy-oy,4)) for o in items]
    parts=[dict(id=z['id'],label=z['label'],items=move(data['items'][z['id']],*moves[z['id']]))
           for z in data['zones']]
    parts.append(dict(id='common.site',label='Общая инфраструктура',items=move(decor,0,0)))
    if sum(len(p['items']) for p in parts)>max_items:raise ValueError('density')
    return dict(parts=parts)
