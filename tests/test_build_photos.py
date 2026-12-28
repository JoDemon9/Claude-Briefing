"""Photo dependencies must never weaken validation of the saved archive."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

from build_fixture import build_fixture

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('photo_build',ROOT/'scripts/v2/build.py')
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)
cache = build.load_module('incremental')


class PhotoBuildTests(unittest.TestCase):
    def test_scoped_addition_matches_clean_render_then_modified_output_falls_back(self):
        with tempfile.TemporaryDirectory() as folder:
            root = build_fixture(Path(folder),'2026-10-13','2026-10-15')
            build.build(root)
            path = root/'content/articles/2026-10-15-midday/world-tsmc.json'
            article = json.loads(path.read_bytes())
            image = article['image']
            original = (root/'docs'/image['url']).read_bytes()
            image['url'] = 'assets/editorial/source/'+hashlib.sha256(original).hexdigest()+'.webp'
            target = root/'docs'/image['url']
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(original)
            path.write_text(json.dumps(article),encoding='utf-8')
            result = build.build(root,incremental=True)
            self.assertEqual(result['added_photos'],1)
            self.assertEqual(set(result['rendered_editions']),
                             {p.stem for p in (root/'content/editions').glob('2026-10-15-*.json')})
            expected = cache.hashes(root/'docs')
            build.build(root)
            self.assertEqual(cache.hashes(root/'docs'),expected)
            target.write_bytes(b'changed')
            self.assertIsNone(cache.affected(root,ROOT/'scripts/v2',True))
            target.unlink()
            self.assertIsNone(cache.affected(root,ROOT/'scripts/v2',True))
            with self.assertRaisesRegex(ValueError,'Image asset missing'):
                build.build(root,incremental=True)

    def test_shared_and_reused_photo_owners_and_unrelated_mutations(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            docs = root/'docs'
            (docs/'assets/editorial/source').mkdir(parents=True)
            (root/'content/editions').mkdir(parents=True)
            (root/'scripts').mkdir()
            (docs/'index.html').write_text('original')
            cache.save(root,root/'scripts',build.load_module('atomic'))
            url = 'assets/editorial/source/'+hashlib.sha256(b'photo').hexdigest()+'.webp'
            (docs/url).write_bytes(b'photo')
            def affected():
                return cache.affected(root,root/'scripts',True)
            self.assertIsNone(affected())  # orphan addition
            for day in ('01','02','03'):
                date = '2026-10-'+day
                path = 'articles/'+date+'-morning/story.json'
                (root/'content'/path).parent.mkdir(parents=True)
                image = {'url':url} if day!='03' else {'url':'assets/editorial/copy.webp',
                                                       'reuse_review':{'source_asset':url}}
                (root/'content'/path).write_text(json.dumps(dict(image=image)))
                edition = dict(id=day,date=date,type='morning',articles=[path],status='draft')
                (root/'content/editions'/(date+'.json')).write_text(json.dumps(edition))
            self.assertEqual(affected(),{'01','02','03'})
            (docs/'index.html').write_text('broken')
            self.assertIsNone(affected())
            (docs/'index.html').write_text('original')
            (root/'content/day-story-aliases.json').write_text('{}')
            self.assertIsNone(affected())
            (root/'content/day-story-aliases.json').unlink()
            (docs/'assets/article.css').write_text('shared')
            self.assertIsNone(affected())
            (docs/'assets/article.css').unlink()
            (docs/'assets/editorial/source/unexpected.webp').write_bytes(b'photo')
            self.assertIsNone(affected())
