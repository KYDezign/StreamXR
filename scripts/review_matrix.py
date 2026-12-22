"""Write 24 evidence rows from a completed portable run. No executable input from Telegram."""
from pathlib import Path
import hashlib, json, re, sys, zipfile

def sha(b):
    return hashlib.sha256(b).hexdigest()

def write(folder):
    receipt=json.loads((folder/"proof.json").read_bytes())
    raw=(folder/"portable.log").read_bytes()
    if receipt["exit"]!=0 or sha(raw)!=receipt["portable_log"]:
        raise ValueError("Invalid run")
    log=raw.decode()
    with (folder/"tested.zip").open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=receipt["archive_sha256"]:
            raise ValueError("Invalid archive")
    rows=[]
    with zipfile.ZipFile(folder/"tested.zip") as z:
        if z.comment.decode()!=receipt["snapshot"]:
            raise ValueError("Wrong revision")
        def observe(index,name,expression,missing):
            if name=="portable.log":
                body=log
            elif name in z.namelist():
                body=z.read(name).decode("utf-8-sig")
            else:
                body=""
            hits=[(i,x.strip()) for i,x in enumerate(body.splitlines(),1) if re.search(expression,x,re.I)]
            line,output=hits[0] if hits else (0,"совпадений 0")
            status="INSUFFICIENT_DATA"
            if index==2 and hits and re.search(r"fail\s+0\b",log):
                status="CHECKED_LOCAL"
            if index==3 and hits and all(receipt["results"]["counts"].values()):
                status="CHECKED_LOCAL"
            if index==5 and "exit=1" in log.split("grep -rnF",1)[-1].split("$",1)[0] and "ls knowledge_seed.factory.json" in log:
                status="CHECKED_LOCAL"
            rows.append(dict(code=f"W-{index:02}",status=status,file=name,line=line or None,
                command="python scripts/review_matrix.py <run> · re.search("+repr(expression)+", line, re.I)",matches=len(hits),
                output=output[:180],scope=missing))
        observe(1,"VERSION","^[0-9]","Публикация W-01b требует решения владельца")
        observe(2,"portable.log",r"pass +[1-9]","npm test, без удалённого CI")
        observe(3,"portable.log","StreamXR test OK","scripts/dev.sh test на снимке")
        observe(4,".github/workflows/ci.yml","jobs:","Запуск CI на сервере не подтверждён")
        observe(5,"portable.log","grep -rnF","Только py, rs, js, json. D физически подключён")
        observe(6,".gitattributes","filter=lfs","История артефактов не переписана")
        for i,k in enumerate(["Observation","unit","validate","taskHash"],7):
            observe(i,"frontend/src-tauri/src/core_ontology.rs",k,"Нужна приёмка всех требований к модели")
        observe(11,"README.md","ГОСТ","Нужны официальные тексты")
        observe(12,"docs/KNOWLEDGE_SCOPE.md","knowledge","Границы всех трёх видов не аттестованы")
        observe(13,"docs/ARCHITECTURE.md","figma","Нужен сквозной тест границы Rust/Python")
        observe(14,"frontend/src-tauri/src/lib.rs","python","Не подтверждено единое разрешение Python")
        observe(15,"README.md","scripts","Не подтверждён перенос всех сценариев")
        observe(16,"scripts/dev.sh","unittest","Покрытие каждого скрипта не измерено")
        observe(17,".github/workflows/ci.yml","architecture|layer","Не подтверждён запрет всех нарушений слоёв")
        observe(18,"docs/ARCHITECTURE.md","876[567]","Сверка каждого порта с рантаймом не завершена")
        for i,pat in enumerate(["docs","_archive","AGENTS"],19):
            observe(i,"README.md",pat,"Нужна независимая проверка документации")
        observe(22,"README.md","dev.sh","Вход в проект с нуля не проверен пользователем")
        observe(23,"README.md","agents","Полнота указателя ролей не доказана")
        observe(24,".github/workflows/ci.yml","commit","История не переписана")
    (folder/"W.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf8")
    print("W",len(rows),[r["code"] for r in rows if r["status"]=="CHECKED_LOCAL"])

if __name__=="__main__":
    write(Path(sys.argv[1]))
