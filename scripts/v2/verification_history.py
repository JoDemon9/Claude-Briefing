"""Seed a main publisher only from the last commit's successful full Pages audit."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import zipfile
import zlib

REPO = 'JoDemon9/Claude-Briefing'
WORKFLOW = '.github/workflows/verify-deployment.yml'
ARTIFACT = 'verified-publication-receipt'
LIMIT = 8_000_000


def api(path):
    return subprocess.check_output(['gh', 'api', 'repos/'+REPO+'/actions/'+path],
                                   timeout=15, stderr=subprocess.DEVNULL)


def fetch(sha, request=api):
    path = ('workflows/verify-deployment.yml/runs?event=workflow_run&branch=main'
            '&status=success&head_sha='+sha+'&per_page=5')
    runs = json.loads(request(path))['workflow_runs']
    run = next(r for r in runs if r['head_sha']==sha and r['path']==WORKFLOW
               and r['head_branch']=='main' and r['event']=='workflow_run'
               and r['conclusion']=='success' and r['status']=='completed'
               and r['repository']['full_name']==REPO and r['head_repository']['full_name']==REPO)
    artifacts = json.loads(request(f"runs/{int(run['id'])}/artifacts"))['artifacts']
    matches = [a for a in artifacts if a['name']==ARTIFACT and not a['expired']]
    if len(matches)!=1 or not 0 < matches[0]['size_in_bytes'] <= LIMIT:
        return None
    raw = request(f"artifacts/{int(matches[0]['id'])}/zip")
    if len(raw)>LIMIT:
        return None
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        # Never extract or execute downloaded files.
        if archive.namelist()!=['publication-check.json'] or archive.infolist()[0].file_size>LIMIT:
            return None
        return json.loads(archive.read('publication-check.json'))


def matches(receipt, proof, base):
    if not isinstance(proof,dict) or not isinstance(receipt,dict):
        return False
    sources, files = receipt.get('sources'), receipt.get('files')
    if not isinstance(sources,dict) or not isinstance(files,dict) or not files:
        return False
    identity = hashlib.sha256(json.dumps(dict(sources=sources,files=files),sort_keys=True).encode()).hexdigest()
    return (receipt.get('schema_version')==1 and proof.get('schema_version')==2
            and proof.get('status')=='verified' and proof.get('mode')=='full'
            and proof.get('base_url')==base and proof.get('files')==files
            and proof.get('checked_files')==len(files)+1
            and proof.get('release_id')==receipt.get('release_id')==identity)


def predecessor(root, sha, base):
    """Run before the checked candidate replaces docs. Any uncertainty costs a full check."""
    def git(*args):
        return subprocess.check_output(['git','-C',root,*args],timeout=10,stderr=subprocess.DEVNULL)
    try:
        if not re.fullmatch('[a-f0-9]{40}',sha) or git('rev-parse','HEAD^1').decode().strip()!=sha:
            return None
        raw = git('show',sha+':docs/data/release.json')
        if raw!=(root/'docs/data/release.json').read_bytes():
            return None
        receipt = json.loads(raw)
        proof = fetch(sha)
        if matches(receipt,proof,base):
            return proof
    except (OSError,ValueError,TypeError,KeyError,StopIteration,RuntimeError,zipfile.BadZipFile,zlib.error,
            subprocess.SubprocessError):
        pass
    return None


def load(root, sha, base):
    """Recheck the seed against immutable Git inputs after candidate staging."""
    try:
        if not re.fullmatch('[a-f0-9]{40}',sha):
            return {}
        raw = subprocess.check_output(['git','-C',root,'show',sha+':docs/data/release.json'],
                                      timeout=10,stderr=subprocess.DEVNULL)
        proof = json.loads((root/'.work/verified-predecessor.json').read_bytes())
        if matches(json.loads(raw),proof,base):
            return proof
    except (OSError,ValueError,TypeError,subprocess.SubprocessError):
        pass
    return {}


if __name__=='__main__':
    import atomic
    import release
    root = Path.cwd()
    proof = predecessor(root,os.environ.get('PREVIOUS_SHA',''),release.BASE)
    # This file is a hint, never a successful receipt for the new candidate.
    atomic.write_json(root/'.work/verified-predecessor.json',proof or {})
    print('Verified prior full audit: '+proof['release_id'] if proof else 'No matching prior audit. Full verification required.')
