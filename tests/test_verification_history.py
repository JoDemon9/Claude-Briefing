"""Only a complete verified predecessor may supply the publisher's history."""
from io import BytesIO
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, MagicMock
from urllib.parse import urlsplit
import zipfile

ROOT = Path(__file__).resolve().parents[1]
def load(name):
    spec = importlib.util.spec_from_file_location(name,ROOT/'scripts/v2'/(name+'.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


history = load('verification_history')
release = load('release')
SHA = 'a'*40


class HistoryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.docs = self.root/'docs'
        self.latest = '2026-10-12-morning'
        records = [dict(id=self.latest,url='morning.html',date='2026-10-12',status='published')]
        self.put('data/editions.json',json.dumps(records))
        for name in ('morning.html','daily/2026-10-12.html','data/days/2026-10-12.json','assets/search.js',
                     'data/saved-revisions.json','assets/editorial/reused.webp',
                     'articles/'+self.latest+'/example.html','archive.html','old.html'):
            self.put(name,'before')
        (self.root/'content/editions').mkdir(parents=True)
        (self.root/'content/editions'/(self.latest+'.json')).write_text('{"articles":["story.json"]}')
        (self.root/'content/story.json').write_text('{"image":{"url":"assets/editorial/reused.webp"}}')
        self.receipt = release.record(self.root)
        self.proof = dict(status='verified',mode='full',schema_version=2,base_url=release.BASE,
                          release_id=self.receipt['release_id'],files=self.receipt['files'],
                          checked_files=len(self.receipt['files'])+1)
        self.calls = []

    def put(self,name,value):
        dest = self.docs/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_text(value,encoding='utf-8')

    def opener(self,request,**kwargs):
        name = urlsplit(request.full_url).path.removeprefix('/Claude-Briefing/')
        self.calls.append(name)
        response = MagicMock()
        response.__enter__.return_value = response
        response.status = 200
        response.geturl.return_value = request.full_url
        response.read.return_value = (self.docs/name).read_bytes()
        return response

    def test_exact_predecessor_and_full_file_mapping_required(self):
        self.assertTrue(history.matches(self.receipt,self.proof,release.BASE))
        for field,value in [('release_id','z'),('status','pending'),('base_url','https://invalid.example/'),
                            ('files',{}),('mode','changed_and_current'),('checked_files',1),('schema_version',1)]:
            self.assertFalse(history.matches(self.receipt,dict(self.proof,**{field:value}),release.BASE),field)
        self.assertFalse(history.matches(dict(self.receipt,sources={}),self.proof,release.BASE))
        self.assertFalse(history.matches(self.receipt,None,release.BASE))

    def test_only_exact_main_audit_artifact_is_read(self):
        repo = {'full_name':history.REPO}
        run = dict(id=14,path=history.WORKFLOW,event='workflow_run',head_sha=SHA,head_branch='main',
                   conclusion='success',status='completed',repository=repo,head_repository=repo)
        archive = BytesIO()
        with zipfile.ZipFile(archive,'w') as package:
            package.writestr('publication-check.json',json.dumps(self.proof))
        def api(path):
            if path.startswith('workflows/'):
                self.assertIn('head_sha='+SHA,path)
                return json.dumps({'workflow_runs':[run]})
            if path=='runs/14/artifacts':
                return json.dumps(dict(artifacts=[dict(name=history.ARTIFACT,expired=False,id=33,size_in_bytes=999)]))
            self.assertEqual(path,'artifacts/33/zip')
            return archive.getvalue()
        self.assertEqual(history.fetch(SHA,api),self.proof)
        for key,bad in [('head_sha','b'*40),('head_branch','fork'),('event','pull_request'),
                        ('path','other.yml'),('conclusion','failure'),('head_repository',{'full_name':'another'})]:
            with patch.dict(run,{key:bad}),self.assertRaises(StopIteration):
                history.fetch(SHA,api)

    def test_missing_stale_or_failed_history_falls_back(self):
        raw = (self.docs/'data/release.json').read_bytes()
        with patch.object(history.subprocess,'check_output',side_effect=[SHA.encode(),raw]), \
                patch.object(history,'fetch',return_value=self.proof):
            self.assertEqual(history.predecessor(self.root,SHA,release.BASE),self.proof)
        for answers in ([b'bad'],[SHA.encode(),b'{}'],[SHA.encode(),raw]):
            with patch.object(history.subprocess,'check_output',side_effect=answers), \
                    patch.object(history,'fetch',side_effect=OSError):
                self.assertIsNone(history.predecessor(self.root,SHA,release.BASE))
        self.assertEqual(history.load(self.root,'',release.BASE),{})
        with patch.object(history.subprocess,'check_output',return_value=raw):
            self.assertEqual(history.load(self.root,SHA,release.BASE),{})
            (self.root/'.work').mkdir(exist_ok=True)
            file = self.root/'.work/verified-predecessor.json'
            file.write_text(json.dumps(self.proof))
            self.assertEqual(history.load(self.root,SHA,release.BASE),self.proof)
            file.write_text('broken')
            self.assertEqual(history.load(self.root,SHA,release.BASE),{})

    def test_live_pointer_current_assets_and_every_change_precede_promotion(self):
        self.put('old.html','changed')
        self.put('new.html','new')
        receipt = release.record(self.root)
        result = release.verify_live(self.root,opener=self.opener,predecessor=self.proof)
        self.assertEqual(self.calls[0],'data/release.json')
        self.assertEqual(set(self.calls[1:]),set(receipt['files'])-{'archive.html'})
        self.assertEqual(result['mode'],'changed_and_current')
        self.calls.clear()
        # Explicitly missing history must not fall through to a local receipt.
        result = release.verify_live(self.root,opener=self.opener,predecessor={})
        self.assertEqual(result['mode'],'full')
        self.assertEqual(len(self.calls),len(receipt['files'])+1)
        self.assertIn('archive.html',self.calls)
        self.calls.clear()
        release.verify_live(self.root,opener=self.opener,predecessor=self.proof,full=True)
        self.assertIn('archive.html',self.calls)
        self.assertEqual(self.calls.count('data/release.json'),1)
