"""Verify original bytes offline. Never activate an overlay or overwrite a profile."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import core_knowledge
from tools.scope_audit import conforms


def project_graph(key,owner,in_repo):
    from rdflib import Graph,Literal,Namespace,RDF
    s=Namespace('urn:streamxr:')
    g=Graph()
    g.add((s.overlay,RDF.type,s.ProjectKnowledge))
    g.add((s.overlay,s.projectScoped,Literal(owner)))
    g.add((s.overlay,s.hasProjectKey,Literal(key)))
    g.add((s.overlay,s.inToolRepo,Literal(in_repo)))
    return g


def restore(directory,output=None,expected=None):
    directory=directory.resolve(strict=True)
    metadata=json.loads((directory/'manifest.json').read_text(encoding='utf-8-sig'))
    if not expected or hashlib.sha256((directory/'sources.zip').read_bytes()).hexdigest()!=expected:
        raise ValueError('Check archive digest against independent receipt')
    count=core_knowledge.verify_scope_archive(directory)
    key=metadata['project_key']
    files=[{'path':name,'sha256':r['sha256'],'size':r['size']} for name,r in sorted(metadata['files'].items())]
    if len({r['path'].casefold() for r in files})!=count:
        raise ValueError('Case collision')
    for row in files:
        for part in row['path'].split('/'):
            if (part.strip()!=part or part.endswith('.') or part.split('.')[0].casefold() in
                    {'con','prn','aux','nul','conin$','conout$'} or
                    part.split('.')[0].lower().startswith(('com','lpt')) and part.split('.')[0][3:].isdigit()
                    or any(ord(c)<32 or c in '*?<>|~"' for c in part)):
                raise ValueError('Invalid component')
    manifest={'schemaVersion':1,'projectKey':key,'files':files}
    if not output:
        return manifest
    parent=output.parent.resolve(strict=True)
    dest=parent/output.name
    if dest.exists() or dest.is_symlink() or dest.is_relative_to(ROOT.resolve()) or not output.name:
        raise ValueError('Restore only to a new directory outside the tool repository')
    if not conforms(project_graph(key,key,dest.is_relative_to(ROOT.resolve()))):
        raise ValueError('Project shape failed')
    dest.mkdir()
    base=dest/'projects'/key/'knowledge'
    objects=base/'objects'
    objects.mkdir(parents=True)
    with zipfile.ZipFile(directory/'sources.zip') as archive:
        for row in files:
            path=objects/row['sha256']
            if not path.exists():
                with path.open('xb') as f:
                    f.write(archive.read(row['path']))
            restored=path.read_bytes()
            if len(restored)!=row['size'] or hashlib.sha256(restored).hexdigest()!=row['sha256']:
                raise ValueError('Restored bytes do not match')
    encoded=json.dumps(manifest,ensure_ascii=False,indent=2)+'\n'
    (base/'manifest.json').write_text(encoded,encoding='utf8')
    (dest/'receipt.json').write_text(json.dumps({'active':False,'reviewRequired':True,
        'archiveSha256':expected,'files':count,'manifestSha256':hashlib.sha256((base/'manifest.json').read_bytes()).hexdigest()}),encoding='utf8')
    return manifest


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('directory',type=Path)
    parser.add_argument('--sha256',required=True)
    action=parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--restore',type=Path)
    action.add_argument('--dry-run',action='store_true')
    args=parser.parse_args()
    result=restore(args.directory,args.restore,args.sha256)
    print(json.dumps({'dryRun':args.dry_run,'active':False,'entries':len(result['files']),
          'bytes':sum(r['size'] for r in result['files'])}))
