"""Isolated build inputs with real articles, photos and prior publication state."""
import json
from pathlib import Path
import shutil


ROOT = Path(__file__).resolve().parents[1]


def copy_public_file(root, relative):
    relative = Path(relative)
    if relative.is_absolute() or '..' in relative.parts:
        raise ValueError(f'Unsafe fixture path: {relative}')
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / relative, target)


def copy_photo(root, article):
    image = article.get('image') or {}
    for url in (image.get('url'), image.get('reuse_review', {}).get('source_asset')):
        if url and url.startswith('assets/editorial/'):
            copy_public_file(root, 'docs/' + url)


def copy_assets(root, articles=()):
    # Keep the shared reader resources and original bytes for reuse checks.
    shutil.copytree(ROOT / 'docs/assets', root / 'docs/assets',
                    ignore=shutil.ignore_patterns('editorial'))
    # Sports and historical layouts also select images from the shared policy.
    policy = json.loads((root / 'templates/v2/photo-policy.json').read_text(encoding='utf-8'))
    for photo in policy['photos'].values():
        copy_public_file(root, 'docs/' + photo['asset'])
    for article in articles:
        copy_photo(root, article)


def build_fixture(root, *dates):
    """Include every slot of each requested day, including the previous outputs.

    Never link mutable files to the checkout. Tests intentionally corrupt these
    inputs and replace the docs directory during promotion and rollback.
    """
    root = Path(root)
    shutil.copytree(ROOT / 'templates', root / 'templates')
    for relative in ('content/story-identity-reviews.json',
                     'docs/index.html', 'docs/today.html', 'docs/latest.html'):
        copy_public_file(root, relative)
    (root / 'content/legacy-editions.json').write_text('[]', encoding='utf-8')
    editions = set()
    articles = []
    for date in dates:
        paths = sorted((ROOT / 'content/editions').glob(f'{date}-*.json'))
        if not paths:
            raise ValueError(f'No editions for {date}')
        copy_public_file(root, f'docs/daily/{date}.html')
        copy_public_file(root, f'docs/data/days/{date}.json')
        for path in paths:
            copy_public_file(root, path.relative_to(ROOT))
            edition = json.loads(path.read_text(encoding='utf-8'))
            editions.add(edition['id'])
            copy_public_file(root, 'docs/' + edition['url'])
            for article in edition['articles']:
                copy_public_file(root, 'content/' + article)
                copy_public_file(root, 'docs/data/' + article)
                articles.append(json.loads((root / 'content' / article).read_text(encoding='utf-8')))
    copy_assets(root, articles)
    aliases = Path('content/day-story-aliases.json')
    mapping = json.loads((ROOT / aliases).read_text(encoding='utf-8'))
    ids = {article['story_id'] for article in articles}
    (root / aliases).write_text(json.dumps({k: v for k, v in mapping.items() if k in ids or v in ids}),
                                encoding='utf-8')
    data = ROOT / 'docs/data'
    registry = json.loads((data / 'editions.json').read_text(encoding='utf-8'))
    contracts = json.loads((data / 'edition-contracts.json').read_text(encoding='utf-8'))
    (root / 'docs/data/editions.json').write_text(
        json.dumps([e for e in registry if e['id'] in editions]), encoding='utf-8')
    (root / 'docs/data/edition-contracts.json').write_text(
        json.dumps({k: v for k, v in contracts.items() if k in editions}), encoding='utf-8')
    return root
