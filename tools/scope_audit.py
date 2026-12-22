"""Read the actual tree or a Git revision, never the active user profile."""
import argparse
from collections import Counter
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.bridge_contracts import contracts,load_registry

FOLDERS = ('core/', 'agents/', 'skills/', 'tools/', 'scripts/', 'standards/', 'frontend/src/',
           'frontend/src-tauri/src/', 'unreal-bridge/', 'blender-bridge/', 'figma-bridge/')
EXTRA = ('streamxr/', 'knowledge/', 'tests/', 'ontology/')
# Fingerprints of the initial audit vocabulary, kept separate from content and prompts.
# A local operator can extend the vocabulary using STREAMXR_SCOPE_TERMS (JSON array).
FINGERPRINTS = {
    4: {'6014322f1f89eb3c67de','bca6d80bbbb2e949eb3c','b0417aefcc3446cb11bc'},
    6: {'41063f87900da0c407a1','47331821b0af664d86ca','3f83e748a5b3a0a3f1cb'},
    7: {'dd4ed0b662e7ec992190','be77035d0a609bbe0394'},
}
def sha(data):
    return hashlib.sha256(data).hexdigest()


def git(*args, data=None):
    return subprocess.run(['git', *args], cwd=ROOT, input=data, capture_output=True, check=True).stdout


def include(p):
    return (p.startswith(FOLDERS + EXTRA) or ('/' not in p and p.endswith(('.py','.js','.rs','.ps1')))
            or (p.startswith('frontend/') and p.endswith('.test.mjs')))


def files(commit=None):
    args = ('ls-tree','-rz','--name-only',commit) if commit else ('ls-files','-z','--cached','--others','--exclude-standard')
    paths = sorted(p for p in git(*args).decode().split('\0') if include(p))
    if commit:
        stream = io.BytesIO(git('cat-file','--batch',data=''.join(f'{commit}:{p}\n' for p in paths).encode()))
        for path in paths:
            size = int(stream.readline().split()[-1])
            yield path, stream.read(size)
            stream.read(1)
    else:
        for path in paths:
            file = ROOT/path
            if file.is_symlink() or not file.resolve().is_relative_to(ROOT):
                raise ValueError(f'Linked source: {path}')
            if file.is_file():
                yield path, file.read_bytes()


def terms(source):
    custom = json.loads(os.environ.get('STREAMXR_SCOPE_TERMS','[]'))
    if not isinstance(custom,list) or not all(isinstance(t,str) and t.strip() for t in custom):
        raise ValueError('Expected JSON array of non-empty strings')
    found = {t.casefold() for t in custom}
    words = set(re.findall(r'[^\W\d_]{4,}',source.casefold()))
    for length, hashes in FINGERPRINTS.items():
        seen = set()
        for word in words:
            for i in range(len(word)-length+1):
                part = word[i:i+length]
                if part not in seen:
                    seen.add(part)
                    if sha(part.encode())[:20] in hashes:
                        found.add(part)
    return re.compile('|'.join(map(re.escape,sorted(found,key=lambda v:(-len(v),v)))) if found else '(?!)',re.I)


def measure(commit=None):
    data = dict(files(commit))
    docs = {p:unicodedata.normalize("NFKC",s.decode("utf8","replace")) for p,s in data.items()}
    names = terms('\n'.join(list(docs)+list(docs.values())))
    matches, raw = {}, {}
    for path, body in docs.items():
        if path.startswith(FOLDERS) and (count := len(names.findall(body))):
            raw[path]=count
        # The SVG attribute and a UI inspection routine contain incidental Latin substrings.
        clean = re.sub(r'\b(?:preserveAspectRatio|inspectRenderedUi)\b','',body)
        if names.search(path) or names.search(clean):
            matches[path]=sha(data[path])
    rust = [b for p,b in data.items() if p.startswith('frontend/src-tauri/src/') and p.endswith('.rs')]
    return {'version':(git('show',commit+':VERSION') if commit else (ROOT/'VERSION').read_bytes()).decode().strip(),
        'commit':commit or git('rev-parse','HEAD').decode().strip(),
        'sha256':sha(b''.join(p.encode()+b'\0'+hashlib.sha256(b).digest() for p,b in sorted(data.items()))),
        'files':len(data), 'rust':len(rust), 'rustLf':sum(b.count(b'\n') for b in rust),
        'testAttributes':sum(len(re.findall(rb'(?m)^[ \t]*#\[test\]',b)) for b in rust),
        'rawFiles':len(raw), 'rawHits':sum(raw.values()), 'matches':matches},data


def graph(report,data,commands):
    from rdflib import Graph,Literal,Namespace,RDF,URIRef
    g=Graph()
    s=Namespace('urn:streamxr:')
    for p,b in data.items():
        node=URIRef('urn:file:'+sha(p.encode()))
        g.add((node,RDF.type,s.ToolArtifact))
        if p.startswith('skills/'):g.add((node,RDF.type,s.SkillArtifact))
        if p.startswith('agents/'):g.add((node,RDF.type,s.RoleArtifact))
        g.add((node,s.neutral,Literal(p not in report['matches'])))
        g.add((node,s.digest,Literal(sha(b))))
        g.add((node,s.hostedIn,s.Repository))
    g.add((s.Measured,RDF.type,s.Snapshot))
    g.add((s.Measured,s.derivedFrom,s.Checked))
    g.add((s.Checked,RDF.type,s.Revision))
    g.add((s.Checked,s.commit,Literal(report['commit'])))
    g.add((s.Checked,s.digest,Literal(report['sha256'])))
    g.add((s.Checked,s.fromSource,s.Repository))
    g.add((s.Repository,RDF.type,s.Source))
    registry=load_registry()
    for name,(owner,write,cap) in commands.items():
        node=s[name]
        g.add((node,RDF.type,s.Command))
        g.add((node,s.ownedBy,s[owner]))
        g.add((s[owner],RDF.type,s.Bridge))
        g.add((node,s.write,Literal(write)))
        g.add((node,s.requires,s[cap]))
        g.add((s[cap],RDF.type,s.Capability))
        g.add((node,s.schema,Literal(json.dumps(registry[name]["inputSchema"],sort_keys=True))))
    return g


def conforms(g):
    from rdflib import Graph
    from pyshacl import validate
    shapes=Graph()
    for name in ('tool_neutrality','project_knowledge','access_gate','revision'):
        shapes.parse(ROOT/'ontology'/f'{name}.ttl')
    return validate(g,shacl_graph=shapes,abort_on_first=True)[0]


def gate_model(reg):
    # Bounded symbolic policy model, not a proof of implementation equivalence.
    from z3 import Bool,And,Or,Not,Solver,unsat
    known,unique,forbidden,deny,grant,timed,clock,fresh=map(Bool,'known unique forbidden deny grant timed clock fresh'.split())
    allowed=And(known,unique,Not(forbidden),Not(deny),Or(grant,And(timed,clock,fresh)))
    conditions={'selfGrant':forbidden,'denied':deny,'ambiguous':Not(unique),'unknown':Not(known),
                'missingGrant':And(Not(grant),Not(timed)),'expiry':And(Not(grant),Not(fresh))}
    if 'self-grant' not in reg['forbiddenAlways'] or not reg['actors']:
        raise ValueError('Registry missing mandatory policy')
    for actor in reg['actors']:
        for right in actor['grants']:
            if right=='self-grant' or (right=='*' and actor['id']!='operator'):
                raise ValueError('Incompatible grant')
    results={}
    for key,condition in conditions.items():
        solver=Solver()
        solver.add(allowed,condition)
        outcome=solver.check()
        if outcome!=unsat:raise ValueError(key)
        results[key]=str(outcome)
    return results


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--baseline',help='Measure a Git commit without running its code')
    parser.add_argument('--report',type=Path)
    args=parser.parse_args()
    rev=git('rev-parse','--verify','--end-of-options',args.baseline+'^{commit}').decode().strip() if args.baseline else None
    report,data=measure(rev)
    if not rev:
        import core_knowledge
        core_knowledge.build(check_only=True)
        cmds=contracts()
        report['commands']=dict(Counter(v[0] for v in cmds.values()))
        report['smtModel']=gate_model(json.loads(data['core/capabilities.json'].decode('utf-8-sig')))
        report['shacl']=bool(conforms(graph(report,data,cmds)))
    if args.report:
        args.report.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
    print(json.dumps({**report,'matches':len(report['matches'])},ensure_ascii=False))
    if rev:return 0
    for p in report['matches']:print('Review:',p)
    return int(bool(report['matches']) or not report['shacl'])


if __name__=='__main__':
    sys.exit(main())
