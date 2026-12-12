#!/usr/bin/env python3
from __future__ import annotations
import hashlib, json, os, subprocess, tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

STATE_DIR = '.codemium'
IGNORE_DIRS = {'.git','.hg','.svn','node_modules','.next','dist','build','coverage','.venv','venv','vendor','target','__pycache__','.codemium'}

def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00','Z')

def state_root(root: str|Path) -> Path:
    return Path(root).resolve()/STATE_DIR

def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix='.'+path.name+'.',dir=str(path.parent))
    try:
        with os.fdopen(fd,'w',encoding='utf-8',newline='\n') as f:
            f.write(text); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        try: os.unlink(tmp)
        except FileNotFoundError: pass

def read_json(path: Path, default: Any) -> Any:
    try: return json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError: return default

def write_json(path: Path, data: Any) -> None:
    atomic_write(path, json.dumps(data,ensure_ascii=False,indent=2,sort_keys=True)+'\n')

def append_jsonl(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a',encoding='utf-8',newline='\n') as f:
        f.write(json.dumps(data,ensure_ascii=False,sort_keys=True)+'\n')

def read_jsonl(path: Path) -> list[dict]:
    if not path.exists(): return []
    out=[]
    for line in path.read_text(encoding='utf-8').splitlines():
        if line.strip():
            try: out.append(json.loads(line))
            except json.JSONDecodeError: continue
    return out

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def git(root: Path, *args: str) -> str|None:
    try:
        p=subprocess.run(['git','-C',str(root),*args],capture_output=True,text=True,timeout=15)
        return p.stdout.strip() if p.returncode==0 else None
    except (OSError,subprocess.TimeoutExpired): return None

def repo_state(root: Path) -> str:
    head=git(root,'rev-parse','HEAD') or 'nogit'
    diff=git(root,'diff','--binary') or ''
    staged=git(root,'diff','--cached','--binary') or ''
    # Hash actual untracked content, including binary files and symlink targets.
    # Exclude Codemium's own transient state from the repository evidence.
    digest=hashlib.sha256()
    digest.update(json.dumps([head,diff,staged], ensure_ascii=True).encode())
    try:
        top=git(root,'rev-parse','--show-toplevel')
        base=Path(top) if top else root
        proc=subprocess.run(['git','-C',str(base),'ls-files','--others',
                             '--exclude-standard','-z'],capture_output=True,timeout=15)
        if proc.returncode:
            raise OSError('git ls-files failed')
        for raw in sorted(filter(None,proc.stdout.split(b'\0'))):
            name=os.fsdecode(raw)
            if name.split('/')[0] in IGNORE_DIRS:
                continue
            path=base/name
            digest.update(raw+b'\0')
            if path.is_symlink():
                digest.update(b'link\0'+os.fsencode(os.readlink(path)))
            elif path.is_file():
                content=hashlib.sha256()
                with path.open('rb') as stream:
                    for chunk in iter(lambda: stream.read(1024*1024),b''):
                        content.update(chunk)
                digest.update(b'file\0'+content.digest())
            else:
                digest.update(b'missing\0')
    except (OSError,subprocess.TimeoutExpired):
        # Do not claim unchanged evidence after an incomplete scan.
        digest.update(b'incomplete\0'+os.urandom(16))
    return digest.hexdigest()[:20]
