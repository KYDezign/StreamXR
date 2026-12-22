"""Supplementary open publications and photo records. No model-supplied host or URL."""
from contextlib import closing
import json
import re
from time import monotonic
from urllib.parse import urlencode,urlsplit,quote
from . import scene_research as web,web_reader,research,public_search

def _read(job):
    host,params=job
    if host not in ("ru.wikipedia.org","commons.wikimedia.org"):return []
    ip=web_reader._address(host)
    with closing(web_reader._Pinned(host,ip,4)) as conn:
        conn.request("GET","/w/api.php?"+urlencode(dict(action="query",format="json",formatversion=2,
                     maxlag=5,**params)),headers={"Accept":"application/json","Accept-Encoding":"identity",
                     "User-Agent":"StreamXR-Roy/1.0 (desktop research assistant, MediaWiki API)"})
        with closing(conn.getresponse()) as result:
            if (result.status!=200 or result.getheader('Content-Encoding','identity')!='identity'
                    or result.getheader('Content-Type','').split(';')[0].lower()!='application/json'):return []
            raw=result.read(384*1024+1)
            if len(raw)>384*1024:return []
            body=json.loads(raw)
            if not isinstance(body,dict) or not isinstance(body.get('query'),dict):return []
            rows=body["query"].get('pages')
            return rows[:5] if isinstance(rows,list) else []

def lookup(query,allowed):
    """Only public subject terms are accepted. Returned strings are untrusted evidence."""
    research._permitted(allowed)
    if (not re.fullmatch(r"[a-zA-Z0-9а-яА-ЯёЁ +()–—-]{3,119}",query)
            or web._PRIVATE_TOPIC.search(query) or re.search(r"\d{6}",query)
            or not public_search._terms(query)):return []
    initial=dict(generator="search",gsrsearch=query,gsrlimit=4)
    out=[]
    deadline=monotonic()+13
    for host,extra in (("ru.wikipedia.org",dict(gsrnamespace=0,prop="extracts",explaintext=1,exlimit=4,exintro=1,exchars=1100)),
                       ("commons.wikimedia.org",dict(gsrnamespace=6,prop="imageinfo",iiprop="url|mime",iiurlwidth=1280))):
        records=web._call(_read,(host,dict(initial,**extra)),allowed,deadline)
        if not isinstance(records,list):continue
        for row in records:
            if not isinstance(row,dict) or not isinstance(row.get('title'),str):continue
            title=web._clean(row["title"],180)
            page=web._url('https://'+host+'/wiki/'+quote(row['title'].replace(" ","_"),safe=":(),-"))
            if not page or not title:continue
            if host=='ru.wikipedia.org':
                body=web._clean(row.get("extract"),1200)
                hit=web._source(query,page,title,body,'page')
            else:
                images=row.get("imageinfo")
                if not isinstance(images,list) or not images or not isinstance(images[0],dict):continue
                info=images[0]
                url=web._url(info.get("thumburl") or info.get("url"))
                if not url or urlsplit(url).hostname!="upload.wikimedia.org":continue
                hit=web._source(query,page,title,"","title")
                if hit:hit["asset"]=url
            if hit:out.append(hit)
    research._permitted(allowed)
    return out
