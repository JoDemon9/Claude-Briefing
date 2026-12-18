#!/usr/bin/env python3
"""Offline private-pack replay & baseline report. Never fetch, reseal or overwrite production packets.

Only saved excerpts and bounded discovery inventories can be replayed; absent raw HTML,
unrecorded pre-fetch titles/timestamps and unfetched alternatives remain explicitly unknown.
Store URL-level outputs privately, never in public artifacts.
"""
from __future__ import annotations

import argparse
from collections import Counter
import copy
from datetime import datetime
import importlib.util
import json
from pathlib import Path
from statistics import median
import sys

FAVOURITE_LANES = ('omonoia', 'manutd', 'realmadrid', 'formula1', 'padel')
_ENCODER = None
_ENCODER_CHECKED = False


def module(name):
    spec = importlib.util.spec_from_file_location('audit_' + name, Path(__file__).with_name(name + '.py'))
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def _parse_iso(value):
    if not value or not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return dt if dt.tzinfo is not None else None
    except ValueError:
        return None


def _ref_tokens(text):
    """Reference o200k_base token count (proxy only, never account-quota percentage)."""
    global _ENCODER, _ENCODER_CHECKED
    if not _ENCODER_CHECKED:
        _ENCODER_CHECKED = True
        try:
            import tiktoken
            _ENCODER = tiktoken.get_encoding('o200k_base')
        except Exception:
            _ENCODER = None
    if _ENCODER is None or text is None:
        return None
    return len(_ENCODER.encode(text))


def _canonical(news, url):
    if not url or not isinstance(url, str):
        return ''
    try:
        return news.canonical(url)
    except Exception:
        return url


def replay(pack, *, discovery_policy='legacy', ranking_policy='legacy'):
    """Re-apply deterministic routing and body/timestamp gates without mutating pack."""
    news = module('news_digest')
    news._validate_policies(discovery_policy, ranking_policy)
    markets = module('market_briefing') if discovery_policy != 'legacy' else None
    financial = module('financial_insights') if discovery_policy != 'legacy' else None
    ranking_mod = module('editorial_ranking') if ranking_policy != 'legacy' else None
    projected = copy.deepcopy(pack)
    if ranking_policy != 'legacy':
        projected['ranking_policy'] = ranking_policy
    else:
        projected.pop('ranking_policy', None)
    items = []
    excluded = []
    routing = []
    candidates_in = pack.get('candidates') or []
    prepared_dt = _parse_iso(pack.get('prepared_at'))
    by_evidence = {
        e['id']: c
        for c in candidates_in
        if isinstance(c, dict)
        for e in (c.get('evidence') or [])
        if isinstance(e, dict) and e.get('id')
    }
    for candidate in candidates_in:
        if not isinstance(candidate, dict):
            continue
        c_title = candidate.get('title') or ''
        c_section = candidate.get('section') or 'world'
        for original in candidate.get('evidence') or []:
            if not isinstance(original, dict):
                continue
            item = copy.deepcopy(original)
            item_title = item.get('title') or c_title
            item_url = item.get('url') or (item.get('source') or {}).get('url') or ''
            section = news.geography(item_title, item_url, c_section) if item_url else c_section
            if section != c_section:
                routing.append(dict(id=item.get('id'), url=item_url, before=c_section, after=section))
            item['section'] = section
            if section == 'sports':
                item['sports_lane'] = news.sports_lane(item_title, item.get('sports_lane') or 'other', policy=discovery_policy)
            reason = (
                item.get('rejection_reason')
                if item.get('access') != 'article_excerpt'
                else news.body_rejection(item.get('excerpt') or '')
            )
            if item_title and not news.news_report(item_title):
                reason = 'not_reporting'
            published = item.get('published_at') or (item.get('source') or {}).get('published_at')
            pub_dt = _parse_iso(published)
            if pub_dt and prepared_dt and pub_dt > prepared_dt:
                reason = 'future_publication'
            if item.get('access') != 'article_excerpt':
                reason = reason or 'feed_only'
            if reason:
                excluded.append(dict(id=item.get('id'), url=item_url, section=section, reason=reason))
                item.update(access='feed_only', source=None, rejection_reason=reason)
            else:
                item['excerpt'] = news.article_text(item.get('excerpt') or '')
                if discovery_policy != 'legacy' and isinstance(item.get('source'), dict):
                    wire = (news.detect_wire_agency(item_title + ' ' + item.get('feed_excerpt', ''))
                            or news._wire_credit_in_body(item['excerpt']))
                    if wire:
                        item['syndicated'] = True
                        item['reporting_group'] = wire
                        item['source']['reporting_group'] = wire
                        item['source']['kind'] = 'wire'
            items.append(item)

    alerts = []
    if discovery_policy != 'legacy' and isinstance(pack.get('data'), dict) and pack.get('prepared_at'):
        try:
            alerts = markets.alerts(pack['data'].get('markets') or [], pack['prepared_at'])
        except (ValueError, TypeError):
            alerts = []
    news_led = bool(financial and pack.get('financial_policy') == financial.POLICY)

    candidates = []
    clusterable = [i for i in items if i.get('title') is not None]
    for group in news.cluster(clusterable):
        lead_id = group[0].get('id')
        original = by_evidence.get(lead_id, {})
        candidate = copy.deepcopy(original)
        candidate.update(
            section=group[0].get('section', original.get('section', 'world')),
            sports_lane=group[0].get('sports_lane'),
            evidence=group,
        )
        if discovery_policy != 'legacy':
            c_title = candidate.get('title') or group[0].get('title') or ''
            base_topic = group[0].get('topic') if group[0].get('topic') in ('finance', 'technology') else None
            candidate.pop('priority_required', None)
            if candidate['section'] != 'sports':
                candidate['finance_candidate'] = financial.candidate(c_title, base_topic, markets, policy=discovery_policy) if news_led else False
                candidate['topic'] = markets.topic(c_title, base_topic, policy=discovery_policy)
                candidate['market_priority'] = markets.discovery_score(c_title, candidate['topic'], alerts, policy=discovery_policy)
            if candidate['section'] == 'cyprus':
                candidate['local_topics'] = news.local_topics(c_title, policy=discovery_policy)
        for key in ('baseline_matches', 'known_story_matches'):
            candidate[key] = []
            for item in group:
                src = by_evidence.get(item.get('id'), {})
                for hint in src.get(key) or []:
                    if hint not in candidate[key]:
                        candidate[key].append(hint)
        candidates.append(candidate)

    if discovery_policy != 'legacy':
        if ranking_mod is not None:
            baseline_stories = pack.get('baseline_stories') or []
            for candidate in candidates:
                group = candidate.get('evidence') or []
                if not group:
                    continue
                fetched_map = {e['url']: e for e in group if isinstance(e, dict) and e.get('url')}
                lead_stub = dict(group[0])
                if candidate.get('section') == 'cyprus':
                    lead_stub['local_topics'] = candidate.get('local_topics') or []
                if candidate.get('section') != 'sports':
                    lead_stub['topic'] = candidate.get('topic')
                pre_sc = ranking_mod.score_discovery([lead_stub] + group[1:], baseline_stories, pack.get('prepared_at'))
                post_sc = ranking_mod.score_evidence([lead_stub] + group[1:], fetched_map, pre_sc, pack.get('prepared_at'))
                candidate['ranking'] = {
                    'policy': ranking_mod.POLICY,
                    'pre_fetch_score': post_sc['pre_fetch_score'],
                    'post_fetch_score': post_sc['post_fetch_score'],
                    'evidence_delta': post_sc['evidence_delta'],
                    'distinct_coverage_delta': post_sc.get('distinct_coverage_delta', 0),
                    'distinct_reporting_groups': post_sc.get('distinct_reporting_groups'),
                    'dimensions': post_sc['dimensions'],
                    'topic_key': post_sc['topic_key'],
                    'exceptional': post_sc['exceptional'],
                    'reasons': post_sc['reasons'],
                    'adjustment_reasons': post_sc['adjustment_reasons'],
                }
            candidates.sort(
                key=lambda c: (
                    (c.get('ranking') or {}).get('post_fetch_score', 0),
                    1 if (c.get('ranking') or {}).get('exceptional') else 0,
                    ((c.get('ranking') or {}).get('dimensions') or {}).get('scale', 0),
                    ((c.get('ranking') or {}).get('dimensions') or {}).get('local_personal', 0),
                    ((c.get('ranking') or {}).get('dimensions') or {}).get('novelty', 0),
                    ((c.get('evidence') or [{}])[0]).get('published_at') or '',
                    ((c.get('evidence') or [{}])[0]).get('url') or '',
                ),
                reverse=True,
            )
            ranking_mod.order_sports(candidates)
            required = sorted(
                [c for c in candidates if c.get('section') != 'sports' and (c.get('market_priority') or 0) >= 6
                 and (c.get('ranking') or {}).get('evidence_delta', 0) > -2
                 and any(e.get('access') == 'article_excerpt' for e in (c.get('evidence') or []))],
                key=lambda c: ((c.get('ranking') or {}).get('post_fetch_score', 0), c.get('market_priority', 0)),
                reverse=True,
            )[:2]
        else:
            required = sorted(
                [c for c in candidates if c.get('section') != 'sports' and (c.get('market_priority') or 0) >= 6
                 and any(e.get('access') == 'article_excerpt' for e in (c.get('evidence') or []))],
                key=lambda c: c.get('market_priority', 0),
                reverse=True,
            )[:2]
        for c in required:
            c['priority_required'] = True

    projected['candidates'] = candidates
    projected['evidence'] = {e['id']: e for e in items if e.get('id')}
    metrics = projected.get('metrics')
    if not isinstance(metrics, dict):
        metrics = {}
        projected['metrics'] = metrics
    pipeline_root = metrics.get('pipeline')
    if not isinstance(pipeline_root, dict):
        pipeline_root = {}
        metrics['pipeline'] = pipeline_root
    for desk in ('cyprus', 'world', 'sports'):
        pipeline = pipeline_root.get(desk)
        if not isinstance(pipeline, dict):
            pipeline = {}
            pipeline_root[desk] = pipeline
        pipeline.update(
            discovered=sum(e.get('section') == desk for e in items),
            fetched=sum(e.get('section') == desk for e in items),
            readable=sum(
                c.get('section') == desk and any(e.get('access') == 'article_excerpt' for e in c.get('evidence') or [])
                for c in candidates
            ),
            rejected=[e for e in excluded if e.get('section') == desk],
        )
    events = [
        dict(
            id=c.get('id'),
            section=c.get('section'),
            evidence=[e.get('id') for e in (c.get('evidence') or []) if e.get('id')],
        )
        for c in candidates
    ]
    return projected, dict(excluded=excluded, routing=routing, events=events)


def _safe_digest(projected):
    """Render synthesis digest safely even on incomplete synthetic/legacy packs."""
    required_keys = ('edition_id', 'prepared_at', 'sha256')
    if any(not projected.get(k) for k in required_keys):
        return None, 'incomplete_pack_header'
    data = projected.get('data')
    if not isinstance(data, dict) or 'markets' not in data or not isinstance(data.get('sports'), dict):
        return None, 'incomplete_pack_data'
    try:
        digest = module('context_view').synthesis(projected)
        return digest, None
    except Exception as exc:
        return None, str(exc)


def _parse_visible_digest(digest):
    visible_ids = []
    visible_by_desk = Counter()
    diagnostic_lines = []
    if not digest:
        return visible_ids, dict(visible_by_desk), diagnostic_lines
    for line in digest.splitlines():
        if line.startswith(('Excluded article-backed', 'Evidence shortfall', 'Visible article-backed')):
            diagnostic_lines.append(line)
        elif line.startswith('{"id":') and '"section":' in line:
            try:
                row = json.loads(line)
                cid = row.get('id')
                sec = row.get('section')
                if cid:
                    visible_ids.append(cid)
                if sec:
                    visible_by_desk[sec] += 1
            except ValueError:
                continue
    return visible_ids, dict(visible_by_desk), diagnostic_lines


def _synthesis_metrics(root, pack, synthesis_dir):
    if not synthesis_dir or not pack.get('edition_id'):
        return {'present': False}
    path = Path(synthesis_dir) / f"{pack['edition_id']}.md"
    if not path.is_file():
        return {'present': False, 'path': str(path)}
    text = path.read_text(encoding='utf-8')
    info = {
        'present': True,
        'bytes': len(text.encode('utf-8')),
        'reference_tokens_o200k': _ref_tokens(text),
    }
    try:
        parsed = module('markdown_input').parse(text, Path(root), pack)
    except Exception as exc:
        info['parse_error'] = str(exc)
        return info
    articles = parsed.get('articles') or []
    raw_sb = parsed.get('sport_briefs') or {}
    if isinstance(raw_sb, dict):
        sb_lanes = sorted(str(k) for k in raw_sb.keys())
    else:
        sb_lanes = sorted(b.get('interest') for b in raw_sb if isinstance(b, dict) and b.get('interest'))
    info.update(
        parse_error=None,
        tool_usage=parsed.get('tool_usage'),
        authored_articles=len(articles),
        authored_by_desk=dict(Counter(a.get('section', 'unknown') for a in articles)),
        authored_urls=[
            s.get('url')
            for a in articles
            for s in (a.get('sources') or [])
            if isinstance(s, dict) and s.get('url')
        ],
        carry_story_ids=parsed.get('carry_story_ids') or [],
        omitted_stories_count=len((parsed.get('selection_review') or {}).get('omitted_stories') or {}),
        financial_briefs_count=len(parsed.get('financial_briefs') or []),
        sport_briefs_lanes=sb_lanes,
        candidate_exclusions_count=len(parsed.get('candidate_exclusions') or {}),
        priority_skips_count=len(parsed.get('priority_skips') or {}),
        synthesis_points_count=len(parsed.get('synthesis_points') or []),
        world_exception_reason=(parsed.get('selection_review') or {}).get('global_exception_reason'),
    )
    return info


def _published_metrics(root, pack, projected, news):
    eid = pack.get('edition_id')
    if not eid:
        return {'present': False, 'articles': []}
    edition_path = Path(root) / 'content/editions' / f'{eid}.json'
    if not edition_path.is_file():
        return {'present': False, 'articles': []}
    edition = json.loads(edition_path.read_text(encoding='utf-8'))
    articles = []
    missing_articles = []
    for rel in edition.get('articles') or []:
        art_path = Path(root) / 'content' / rel
        if art_path.is_file():
            articles.append(json.loads(art_path.read_text(encoding='utf-8')))
        else:
            missing_articles.append(rel)

    pub_urls = {
        _canonical(news, s.get('url'))
        for a in articles
        for s in (a.get('sources') or [])
        if isinstance(s, dict) and s.get('url')
    }
    pub_counts = {
        desk: dict(Counter(
            s.get('publisher') or 'unknown'
            for a in articles
            if (a.get('daily') or {}).get('section') == desk
            for s in (a.get('sources') or [])[:1]
            if isinstance(s, dict)
        ))
        for desk in ('cyprus', 'world', 'sports')
    }
    all_source_urls = [
        _canonical(news, s.get('url'))
        for a in articles
        for s in (a.get('sources') or [])
        if isinstance(s, dict) and s.get('url')
    ]
    url_counts = Counter(all_source_urls)
    duplicate_urls = sorted(u for u, c in url_counts.items() if c > 1)
    unselected = [
        dict(
            id=e.get('id'),
            url=e.get('url'),
            section=e.get('section'),
            reason=e.get('rejection_reason') or 'not_selected_in_published_snapshot',
        )
        for e in (projected.get('evidence') or {}).values()
        if _canonical(news, e.get('url')) not in pub_urls
    ]
    passed_over_readable = []
    for c in projected.get('candidates') or []:
        ev = c.get('evidence') or []
        readable_urls = {
            _canonical(news, e.get('url') or (e.get('source') or {}).get('url'))
            for e in ev
            if e.get('access') == 'article_excerpt'
        }
        if readable_urls and not (readable_urls & pub_urls):
            passed_over_readable.append(dict(id=c.get('id'), section=c.get('section'), title=c.get('title')))

    sports_block = edition.get('sports') or {}
    briefings = sports_block.get('briefings') or {}
    sport_brief_lanes = sorted(briefings.keys()) if isinstance(briefings, dict) else []
    coverage = module('selection').coverage(edition, articles) if not missing_articles else None
    return {
        'present': True,
        'articles': articles,
        'missing_articles': missing_articles,
        'published_at': edition.get('published_at'),
        'editorial_profile': edition.get('editorial_profile') or edition.get('briefing_policy') or 'legacy',
        'briefing_policy': edition.get('briefing_policy'),
        'financial_policy': edition.get('financial_policy'),
        'selection_policy': edition.get('selection_policy'),
        'article_count': len(articles),
        'coverage': coverage,
        'insights_count': len(edition.get('financial_insights') or []),
        'sport_brief_lanes': sport_brief_lanes,
        'publisher_counts_by_desk': pub_counts,
        'duplicate_source_urls': duplicate_urls,
        'unselected_evidence': unselected,
        'passed_over_readable_candidates': passed_over_readable,
    }


def _portal_metrics(portal_root, edition_id):
    if not portal_root or not edition_id:
        return {'checked': False}
    portal_root = Path(portal_root)
    ed_file = portal_root / 'docs/data/editions.json'
    if not ed_file.is_file():
        return {'checked': True, 'present': False, 'reason': 'missing_editions_json'}
    rows = json.loads(ed_file.read_text(encoding='utf-8'))
    items = rows if isinstance(rows, list) else rows.get('editions', [])
    match = next((r for r in items if r.get('id') == edition_id), None)
    latest_file = portal_root / 'docs/data/latest.json'
    latest = json.loads(latest_file.read_text(encoding='utf-8')) if latest_file.is_file() else {}
    return {
        'checked': True,
        'present': match is not None,
        'published_at': match.get('published_at') if match else None,
        'url': match.get('url') if match else None,
        'is_portal_latest': latest.get('edition_id') == edition_id,
    }


def _freshness_metrics(prepared_at, projected, pub_articles):
    cutoff = _parse_iso(prepared_at)
    def summarize(items):
        ages = []
        unknown = 0
        future = 0
        for ts in items:
            dt = _parse_iso(ts)
            if dt is None or cutoff is None:
                unknown += 1
                continue
            hours = round((cutoff - dt).total_seconds() / 3600.0, 2)
            if hours < 0:
                future += 1
            ages.append(hours)
        return {
            'known_count': len(ages),
            'unknown_published_at_count': unknown,
            'future_count': future,
            'min_hours': min(ages) if ages else None,
            'median_hours': round(median(ages), 2) if ages else None,
            'max_hours': max(ages) if ages else None,
        }

    readable_dates = [
        e.get('published_at') or (e.get('source') or {}).get('published_at')
        for e in (projected.get('evidence') or {}).values()
        if e.get('access') == 'article_excerpt'
    ]
    published_dates = [
        s.get('published_at')
        for a in pub_articles
        for s in (a.get('sources') or [])
        if isinstance(s, dict)
    ]
    return {
        'pack_readable_evidence': summarize(readable_dates),
        'published_sources': summarize(published_dates),
    }


def _favourite_metrics(pack, projected, visible_ids, synthesis_info, pub_info):
    inv = pack.get('discovery_inventory') or []
    inv_lanes = Counter(r.get('sports_lane') for r in inv if r.get('section') == 'sports' and r.get('sports_lane'))
    readable_lanes = Counter()
    visible_lanes = Counter()
    visible_set = set(visible_ids)
    for c in projected.get('candidates') or []:
        if c.get('section') != 'sports':
            continue
        lane = c.get('sports_lane') or 'other'
        if any(e.get('access') == 'article_excerpt' for e in c.get('evidence') or []):
            readable_lanes[lane] += 1
            if c.get('id') in visible_set:
                visible_lanes[lane] += 1
    pub_article_lanes = Counter(
        lane
        for a in pub_info.get('articles') or []
        if (a.get('daily') or {}).get('section') == 'sports'
        for lane in (a.get('driver_tags') or [a.get('sports_interest') or 'other'])
    )
    pub_brief_lanes = set(pub_info.get('sport_brief_lanes') or [])
    syn_brief_lanes = set(synthesis_info.get('sport_briefs_lanes') or [])

    lanes = {}
    for lane in FAVOURITE_LANES:
        discovered = inv_lanes[lane] if inv else None
        lanes[lane] = {
            'discovered_in_pack': discovered,
            'readable_in_pack': readable_lanes[lane],
            'visible_in_digest': visible_lanes[lane],
            'in_synthesis_brief': lane in syn_brief_lanes,
            'in_published_brief': lane in pub_brief_lanes,
            'in_published_articles': pub_article_lanes[lane],
            'covered_published': (lane in pub_brief_lanes) or (pub_article_lanes[lane] > 0),
        }
    return lanes


def _inventory_truncated(inv, orig_metrics):
    if bool(orig_metrics.get('discovery_inventory_truncated')):
        return True
    if not inv:
        return False
    unique_urls = orig_metrics.get('unique_urls')
    if isinstance(unique_urls, int) and len(inv) < unique_urls:
        return True
    inv_total = orig_metrics.get('discovery_inventory_total')
    if isinstance(inv_total, int) and len(inv) < inv_total:
        return True
    return False


def _must_cover_evaluation(must_cover_rows, pack, projected, visible_ids, pub_articles, news):
    if not must_cover_rows:
        return []
    eid = pack.get('edition_id') or ''
    day = eid[:10]
    matching = [row for row in must_cover_rows if row.get('edition_id') == eid or (not row.get('edition_id') and row.get('day') == day)]
    if not matching:
        return []
    inv = pack.get('discovery_inventory') or []
    orig_metrics = pack.get('metrics') if isinstance(pack.get('metrics'), dict) else {}
    inv_truncated = _inventory_truncated(inv, orig_metrics)
    inv_urls = {_canonical(news, r.get('url')) for r in inv if r.get('url')}
    orig_pipeline = orig_metrics.get('pipeline') if isinstance(orig_metrics.get('pipeline'), dict) else {}
    rejected_urls = {
        _canonical(news, r.get('url'))
        for p in orig_pipeline.values()
        if isinstance(p, dict)
        for r in (p.get('rejected') or [])
        if isinstance(r, dict) and r.get('url')
    }
    visible_set = set(visible_ids)
    pub_urls = {
        _canonical(news, s.get('url'))
        for a in pub_articles
        for s in (a.get('sources') or [])
        if isinstance(s, dict) and s.get('url')
    }
    pub_story_ids = {a.get('story_id') for a in pub_articles if a.get('story_id')}
    out = []
    for row in matching:
        target_urls = {_canonical(news, u) for u in (row.get('urls') or []) if u}
        keywords = [k.casefold() for k in (row.get('keywords') or []) if k]
        target_sids = set(row.get('story_ids') or [])

        def text_hit(text):
            low = (text or '').casefold()
            return bool(keywords and any(k in low for k in keywords))

        in_pack_cands = [
            c for c in (projected.get('candidates') or [])
            if ({_canonical(news, e.get('url')) for e in (c.get('evidence') or [])} & target_urls) or text_hit(c.get('title'))
        ]
        readable_cands = [c for c in in_pack_cands if any(e.get('access') == 'article_excerpt' for e in (c.get('evidence') or []))]
        digest_cands = [c for c in readable_cands if c.get('id') in visible_set]
        in_discovered = bool((inv_urls & target_urls) or (rejected_urls & target_urls) or in_pack_cands or any(text_hit(r.get('title')) for r in inv))
        in_published = bool((pub_urls & target_urls) or (pub_story_ids & target_sids) or any(text_hit(a.get('headline')) or text_hit(a.get('summary')) for a in pub_articles))
        stage = 'published' if in_published else (
            'visible_in_digest' if digest_cands else (
                'readable_in_pack' if readable_cands else (
                    'fetched_in_pack' if in_pack_cands else (
                        'discovered_only' if in_discovered else ('unknown' if (not inv or inv_truncated) else 'missing_from_discovery')
                    )
                )
            )
        )
        out.append({
            'id': row.get('id'),
            'label': row.get('label'),
            'desk': row.get('desk'),
            'stage_reached': stage,
            'covered_published': in_published,
        })
    return out


def _audit_one(root, pack, synthesis_dir=None, portal_root=None, must_cover_rows=None, saved_digest_path=None, *, discovery_policy='legacy', ranking_policy='legacy'):
    news = module('news_digest')
    original = copy.deepcopy(pack)
    projected, report = replay(pack, discovery_policy=discovery_policy, ranking_policy=ranking_policy)
    raw_digest, raw_digest_error = _safe_digest(pack)
    digest, digest_error = _safe_digest(projected)
    assert pack == original, 'Replay mutated a sealed packet'

    eid = pack.get('edition_id') or 'unknown'
    raw_digest_bytes = len(raw_digest.encode('utf-8')) if raw_digest is not None else None
    digest_bytes = len(digest.encode('utf-8')) if digest is not None else None
    if digest_bytes is not None and digest_bytes > 48000:
        raise ValueError(f'{eid}: projected digest exceeds 48000 bytes ({digest_bytes})')

    saved_digest = saved_digest_path.read_text(encoding='utf-8') if (saved_digest_path and saved_digest_path.is_file()) else None
    saved_digest_bytes = len(saved_digest.encode('utf-8')) if saved_digest is not None else None

    if saved_digest is not None:
        visible_ids, visible_by_desk, diagnostic_lines = _parse_visible_digest(saved_digest)
        visible_source = 'saved_digest'
    elif raw_digest is not None:
        visible_ids, visible_by_desk, diagnostic_lines = _parse_visible_digest(raw_digest)
        visible_source = 'raw_digest'
    elif digest is not None:
        visible_ids, visible_by_desk, diagnostic_lines = _parse_visible_digest(digest)
        visible_source = 'replayed_digest'
    else:
        visible_ids, visible_by_desk, diagnostic_lines = [], None, []
        visible_source = 'unavailable'

    basis_pack = pack if visible_source in ('saved_digest', 'raw_digest') else projected

    if visible_source == 'unavailable':
        dropped_by_byte_cap = None
    else:
        visible_set = set(visible_ids)
        dropped_by_byte_cap = [
            c.get('id')
            for c in (basis_pack.get('candidates') or [])
            if any(e.get('access') == 'article_excerpt' for e in (c.get('evidence') or []))
            and c.get('id') not in visible_set
        ]

    if digest is not None:
        replayed_visible_ids, replayed_visible_by_desk, _ = _parse_visible_digest(digest)
        replayed_set = set(replayed_visible_ids)
        replayed_dropped = [
            c.get('id')
            for c in (projected.get('candidates') or [])
            if any(e.get('access') == 'article_excerpt' for e in (c.get('evidence') or []))
            and c.get('id') not in replayed_set
        ]
    else:
        replayed_visible_ids = []
        replayed_visible_by_desk = None
        replayed_dropped = None

    orig_metrics = pack.get('metrics') if isinstance(pack.get('metrics'), dict) else {}
    orig_pipeline = orig_metrics.get('pipeline') if isinstance(orig_metrics.get('pipeline'), dict) else {}
    pre_fetch_reasons = {}
    discovered_by_desk = {}
    fetched_by_desk = {}
    for desk in ('cyprus', 'world', 'sports'):
        dp = orig_pipeline.get(desk) if isinstance(orig_pipeline.get(desk), dict) else {}
        discovered_by_desk[desk] = dp.get('discovered')
        fetched_by_desk[desk] = dp.get('fetched')
        pre_fetch_reasons[desk] = dict(Counter(
            r.get('reason', 'unknown')
            for r in (dp.get('rejected') or [])
            if isinstance(r, dict)
        ))

    proj_pipeline = (projected.get('metrics') or {}).get('pipeline') or {}
    readable_events = {k: (v.get('readable', 0) if isinstance(v, dict) else 0) for k, v in proj_pipeline.items()}

    syn_info = _synthesis_metrics(root, pack, synthesis_dir)
    pub_info = _published_metrics(root, pack, basis_pack, news)
    portal_info = _portal_metrics(portal_root, eid if eid != 'unknown' else None)
    freshness = _freshness_metrics(pack.get('prepared_at'), projected, pub_info.get('articles') or [])
    favourites = _favourite_metrics(pack, basis_pack, visible_ids, syn_info, pub_info)
    must_cover = _must_cover_evaluation(must_cover_rows or [], pack, basis_pack, visible_ids, pub_info.get('articles') or [], news)
    if ranking_policy != 'legacy':
        # A published match can hide an omission in a simulated digest.
        replay_checks = _must_cover_evaluation(must_cover_rows or [], pack, projected, replayed_visible_ids, [], news)
        for event, check in zip(must_cover, replay_checks):
            event['visible_in_replay'] = check['stage_reached'] == 'visible_in_digest'

    prep_dt = _parse_iso(pack.get('prepared_at'))
    pub_dt = _parse_iso(pub_info.get('published_at'))
    prep_to_pub = round((pub_dt - prep_dt).total_seconds(), 1) if (prep_dt and pub_dt) else None
    inv = pack.get('discovery_inventory') or []
    inv_truncated = _inventory_truncated(inv, orig_metrics)
    inv_complete = bool(inv) and not inv_truncated
    tech_finance_titles = [
        dict(id=c.get('id'), title=c.get('title'), market_priority=c.get('market_priority'))
        for c in (pack.get('candidates') or [])
        if isinstance(c, dict) and c.get('finance_candidate')
    ]

    report.update(
        edition_id=eid,
        slot=eid.rsplit('-', 1)[-1] if '-' in eid else 'unknown',
        pack_sha256=pack.get('sha256'),
        prepared_at=pack.get('prepared_at'),
        profile=pack.get('editorial_profile') or pack.get('briefing_policy') or 'legacy',
        financial_policy=pack.get('financial_policy'),
        discovery={
            'feed_requests': orig_metrics.get('feed_requests'),
            'feed_items': orig_metrics.get('feed_items'),
            'unique_urls': orig_metrics.get('unique_urls'),
            'discovered_by_desk': discovered_by_desk,
            'fetched_by_desk': fetched_by_desk,
            'pre_fetch_rejections_by_desk': pre_fetch_reasons,
            'discovery_inventory_count': len(inv),
            'discovery_inventory_total': orig_metrics.get('discovery_inventory_total') or (len(inv) if inv else None),
            'discovery_inventory_truncated': inv_truncated,
            'discovery_metadata_complete': inv_complete,
            'replay_limit': (
                'discovery_inventory_truncated_at_capture_limit'
                if inv_truncated
                else (None if inv_complete else 'historical_pack_lacks_prefetch_titles_and_timestamps')
            ),
        },
        recorded_article_requests=orig_metrics.get('article_requests'),
        financial_articles=orig_metrics.get('financial_articles'),
        finance_candidates=tech_finance_titles,
        priority_required_ids=[c.get('id') for c in (pack.get('candidates') or []) if isinstance(c, dict) and c.get('priority_required')],
        readable_events=readable_events,
        saved_digest_present=saved_digest is not None,
        saved_digest_bytes=saved_digest_bytes,
        saved_digest_reference_tokens_o200k=_ref_tokens(saved_digest),
        raw_digest_bytes=raw_digest_bytes,
        raw_digest_reference_tokens_o200k=_ref_tokens(raw_digest),
        raw_digest_error=raw_digest_error,
        digest_bytes=digest_bytes,
        digest_reference_tokens_o200k=_ref_tokens(digest),
        digest_error=digest_error,
        visibility_source=visible_source,
        visible_candidates_by_desk=visible_by_desk,
        dropped_by_byte_cap_ids=dropped_by_byte_cap,
        replayed_visible_candidates_by_desk=replayed_visible_by_desk,
        replayed_dropped_by_byte_cap_ids=replayed_dropped,
        diagnostic_lines=diagnostic_lines,
        synthesis=syn_info,
        freshness=freshness,
        favourites=favourites,
        must_cover=must_cover,
        portal=portal_info,
        timing_and_failures={
            'prepared_at': pack.get('prepared_at'),
            'published_at': pub_info.get('published_at'),
            'prep_to_publish_seconds': prep_to_pub,
            'pack_failures_count': len(pack.get('failures') or []),
            'market_failures': orig_metrics.get('market_failures') or {},
            'market_rows': orig_metrics.get('market_rows'),
            'market_available': orig_metrics.get('market_available'),
            'http_requests': orig_metrics.get('http_requests'),
            'ai_collection_calls': orig_metrics.get('ai_collection_calls'),
        },
    )
    if discovery_policy != 'legacy':
        report['discovery_policy'] = discovery_policy
        report['replayed_finance_candidates'] = [
            dict(id=c.get('id'), title=c.get('title'), market_priority=c.get('market_priority'))
            for c in (projected.get('candidates') or [])
            if isinstance(c, dict) and c.get('finance_candidate')
        ]
        report['replayed_priority_required_ids'] = [
            c.get('id') for c in (projected.get('candidates') or [])
            if isinstance(c, dict) and c.get('priority_required')
        ]
        report['replayed_cyprus_local_topics'] = {
            c.get('id'): c.get('local_topics') or []
            for c in (projected.get('candidates') or [])
            if isinstance(c, dict) and c.get('section') == 'cyprus'
        }
        report['replayed_syndicated_evidence_count'] = sum(
            1 for c in (projected.get('candidates') or [])
            for e in (c.get('evidence') or [])
            if isinstance(e, dict) and e.get('syndicated')
        )
    if ranking_policy != 'legacy':
        ranking_mod = module('editorial_ranking')
        orig_ids = [c.get('id') for c in (pack.get('candidates') or []) if isinstance(c, dict)]
        replayed_ids = [c.get('id') for c in (projected.get('candidates') or []) if isinstance(c, dict)]
        orig_top_cyprus = [c.get('id') for c in (pack.get('candidates') or []) if isinstance(c, dict) and c.get('section') == 'cyprus'][:3]
        rep_top_cyprus = [c.get('id') for c in (projected.get('candidates') or []) if isinstance(c, dict) and c.get('section') == 'cyprus'][:3]
        orig_top_world = [c.get('id') for c in (pack.get('candidates') or []) if isinstance(c, dict) and c.get('section') == 'world'][:3]
        rep_top_world = [c.get('id') for c in (projected.get('candidates') or []) if isinstance(c, dict) and c.get('section') == 'world'][:3]
        topic_conc = dict(Counter(
            (c.get('ranking') or {}).get('topic_key', 'unknown')
            for c in (projected.get('candidates') or [])
            if isinstance(c, dict)
        ))
        rg_conc = dict(Counter(
            (((c.get('evidence') or [{}])[0].get('source') or {}).get('reporting_group')
             or ((c.get('evidence') or [{}])[0]).get('reporting_group')
             or ((c.get('evidence') or [{}])[0]).get('publisher')
             or 'unknown')
            for c in (projected.get('candidates') or [])
            if isinstance(c, dict)
        ))
        alloc_sim = (
            ranking_mod.simulate_allocation(
                inv,
                pack.get('prepared_at'),
                news_led=(pack.get('financial_policy') == module('financial_insights').POLICY),
                cluster_fn=news.cluster,
                stories=pack.get('baseline_stories') or [],
            )
            if inv_complete else {
                'available': False,
                'reason': 'discovery_inventory_truncated_at_capture_limit' if inv_truncated else 'historical_pack_lacks_discovery_inventory',
            }
        )
        unresolved_gaps = []
        if not inv_complete:
            unresolved_gaps.append(alloc_sim['reason'])
        for lane in ranking_mod.CORE_FAVOURITES:
            if not (favourites.get(lane) or {}).get('readable_in_pack'):
                unresolved_gaps.append(f'favourite_zero_readable:{lane}')
        orig_dropped = dropped_by_byte_cap
        dropped_delta = (len(replayed_dropped) - len(orig_dropped)) if (replayed_dropped is not None and orig_dropped is not None) else None
        vis_set = set(replayed_visible_ids or [])
        vis_cands = [c for c in (projected.get('candidates') or []) if isinstance(c, dict) and c.get('id') in vis_set]
        drop_cands = [c for c in (projected.get('candidates') or []) if isinstance(c, dict) and c.get('id') in set(replayed_dropped or [])]
        fav_lanes_visible = sorted({
            (c.get('sports_lane') or ((c.get('evidence') or [{}])[0]).get('sports_lane'))
            for c in vis_cands if c.get('section') == 'sports'
        } & set(ranking_mod.CORE_FAVOURITES))
        report['ranking_policy'] = ranking_policy
        report['replayed_ranking'] = {
            'policy': ranking_policy,
            'allocation_replay_available': bool(alloc_sim.get('available')),
            'allocation_replay': alloc_sim,
            'candidate_order_changed': orig_ids != replayed_ids,
            'top_cyprus_before': orig_top_cyprus,
            'top_cyprus_after': rep_top_cyprus,
            'top_world_before': orig_top_world,
            'top_world_after': rep_top_world,
            'priority_required_before': report['priority_required_ids'],
            'priority_required_after': report['replayed_priority_required_ids'],
            'topic_concentration_selected': dict(sorted(topic_conc.items())),
            'reporting_group_concentration_selected': dict(sorted(rg_conc.items())),
            'digest_dropped_delta_vs_basis': dropped_delta,
            'digest_visible_finance_count': sum(bool(c.get('finance_candidate')) for c in vis_cands),
            'digest_visible_core_favourites': fav_lanes_visible,
            'digest_sports_order': [c.get('sports_lane') for cid in replayed_visible_ids
                                    for c in vis_cands if c.get('id') == cid and c.get('section') == 'sports'],
            'digest_missing_core_favourites': [lane for lane in ranking_mod.CORE_FAVOURITES if lane not in fav_lanes_visible],
            'digest_strongest_omitted': (
                {'id': drop_cands[0].get('id'), 'section': drop_cands[0].get('section'),
                 'post_fetch_score': (drop_cands[0].get('ranking') or {}).get('post_fetch_score'),
                 'title': drop_cands[0].get('title')}
                if drop_cands else None
            ),
            'digest_ecb_announcements_present': any(
                line.startswith('ECB announcements (distinct from ecb-deposit observation_date/quoted_at): ')
                for line in (digest or '').splitlines()
            ),
            'scores': [
                {
                    'id': c.get('id'),
                    'section': c.get('section'),
                    'title': c.get('title'),
                    'topic_key': (c.get('ranking') or {}).get('topic_key'),
                    'pre_fetch_score': (c.get('ranking') or {}).get('pre_fetch_score'),
                    'post_fetch_score': (c.get('ranking') or {}).get('post_fetch_score'),
                    'evidence_delta': (c.get('ranking') or {}).get('evidence_delta'),
                    'exceptional': (c.get('ranking') or {}).get('exceptional'),
                    'reasons': (c.get('ranking') or {}).get('reasons'),
                    'adjustment_reasons': (c.get('ranking') or {}).get('adjustment_reasons'),
                }
                for c in (projected.get('candidates') or [])
                if isinstance(c, dict)
            ],
            'unresolved_discovery_gaps': unresolved_gaps,
        }
    if pub_info['present']:
        report['published_present'] = True
        report['published_at'] = pub_info['published_at']
        report['published_profile'] = pub_info['editorial_profile']
        report['published_selection'] = pub_info['coverage']
        report['published_insights_count'] = pub_info['insights_count']
        report['published_sport_brief_lanes'] = pub_info['sport_brief_lanes']
        report['published_publisher_counts_by_desk'] = pub_info['publisher_counts_by_desk']
        report['published_duplicate_source_urls'] = pub_info['duplicate_source_urls']
        report['unselected_evidence'] = pub_info['unselected_evidence']
        report['passed_over_readable_candidates'] = pub_info['passed_over_readable_candidates']
        if pub_info['missing_articles']:
            report['published_missing_articles'] = pub_info['missing_articles']
    else:
        report['published_present'] = False
    return report


def _summarize(results):
    by_profile = Counter(r.get('profile', 'unknown') for r in results)
    by_slot = Counter(r.get('slot', 'unknown') for r in results)
    stage_totals = Counter()
    fav_totals = {lane: {'readable': 0, 'visible': 0, 'published': 0} for lane in FAVOURITE_LANES}
    must_cover_counts = Counter()

    for r in results:
        disc = r.get('discovery') or {}
        if isinstance(disc.get('unique_urls'), int):
            stage_totals['unique_urls'] += disc['unique_urls']
        if isinstance(r.get('recorded_article_requests'), int):
            stage_totals['article_requests'] += r['recorded_article_requests']
        for desk, count in (r.get('readable_events') or {}).items():
            if isinstance(count, int):
                stage_totals[f'readable_{desk}'] += count
        stage_totals['dropped_by_byte_cap'] += len(r.get('dropped_by_byte_cap_ids') or [])
        if r.get('published_present'):
            stage_totals['published_editions'] += 1
            cov = r.get('published_selection') or {}
            for desk, count in (cov.get('counts') or {}).items():
                stage_totals[f'published_{desk}'] += count
        if (r.get('synthesis') or {}).get('present'):
            stage_totals['synthesis_files'] += 1
        for lane in FAVOURITE_LANES:
            fl = (r.get('favourites') or {}).get(lane) or {}
            if fl.get('readable_in_pack'):
                fav_totals[lane]['readable'] += 1
            if fl.get('covered_published'):
                fav_totals[lane]['published'] += 1
            if fl.get('visible_in_digest'):
                fav_totals[lane]['visible'] += 1
        for mc in r.get('must_cover') or []:
            must_cover_counts[mc.get('stage_reached', 'unknown')] += 1

    return {
        'total_packs': len(results),
        'by_profile': dict(sorted(by_profile.items())),
        'by_slot': dict(sorted(by_slot.items())),
        'stage_totals': dict(sorted(stage_totals.items())),
        'favourite_editions_covered': fav_totals,
        'must_cover_stages': dict(sorted(must_cover_counts.items())),
    }


def audit(root, runs, start, end, *, synthesis_dir=None, portal_root=None, edition_ids=None, must_cover=None, discovery_policy='legacy', ranking_policy='legacy'):
    """Run deterministic read-only offline replay across sealed packs."""
    module('news_digest')._validate_policies(discovery_policy, ranking_policy)
    root = Path(root)
    runs_path = Path(runs)
    wanted = set(edition_ids) if edition_ids else None
    must_cover_rows = []
    if must_cover:
        mc_data = json.loads(Path(must_cover).read_text(encoding='utf-8'))
        must_cover_rows = mc_data if isinstance(mc_data, list) else mc_data.get('events', [])

    results = []
    for path in sorted(runs_path.glob('*/research_pack.json')):
        eid = path.parent.name
        if wanted is not None:
            if eid not in wanted:
                continue
        elif not start <= eid[:10] <= end:
            continue
        raw = json.loads(path.read_text(encoding='utf-8'))
        if raw.get('version') == 1 and 'sha256' in raw:
            try:
                pack = module('research_pack').load(path)
            except ValueError:
                pack = raw
                pack_integrity = 'sha256_mismatch'
            else:
                pack_integrity = 'verified'
        else:
            pack = raw
            pack_integrity = 'unsealed_or_incomplete'
        row = _audit_one(
            root,
            pack,
            synthesis_dir=synthesis_dir,
            portal_root=portal_root,
            must_cover_rows=must_cover_rows,
            saved_digest_path=path.parent / 'digest.md',
            discovery_policy=discovery_policy,
            ranking_policy=ranking_policy,
        )
        row['pack_integrity'] = pack_integrity
        results.append(row)

    if not results:
        raise ValueError('No sealed packs in the requested interval')
    out = {
        'scope': (
            'Offline saved-excerpt replay; no raw HTML or unfetched alternatives are inferred. '
            'Historical editorial omissions without recorded reasons remain unspecified.'
        ),
        'summary': _summarize(results),
        'packs': results,
    }
    if ranking_policy != 'legacy':
        out['ranking_comparison_summary'] = {
            'policy': ranking_policy,
            'packs_evaluated': len(results),
            'allocation_replay_available_packs': sum(bool((r.get('replayed_ranking') or {}).get('allocation_replay_available')) for r in results),
            'order_changed_packs': sum(bool((r.get('replayed_ranking') or {}).get('candidate_order_changed')) for r in results),
            'priority_required_changed_packs': sum(
                (r.get('replayed_ranking') or {}).get('priority_required_before') != (r.get('replayed_ranking') or {}).get('priority_required_after')
                for r in results
            ),
            'total_unresolved_discovery_gaps': sum(len((r.get('replayed_ranking') or {}).get('unresolved_discovery_gaps') or []) for r in results),
        }
    return out


def format_markdown(report):
    """Render a compact Markdown baseline summary without raw article prose."""
    summary = report.get('summary') or {}
    lines = [
        '# Offline Baseline & Replay Report',
        '',
        f"- Packs audited: `{summary.get('total_packs', 0)}`",
        f"- By profile: `{json.dumps(summary.get('by_profile', {}), ensure_ascii=False, sort_keys=True)}`",
        f"- By slot: `{json.dumps(summary.get('by_slot', {}), ensure_ascii=False, sort_keys=True)}`",
        f"- Stage totals: `{json.dumps(summary.get('stage_totals', {}), ensure_ascii=False, sort_keys=True)}`",
        '',
        '| Edition | Profile | Unique URLs | Reads | Readable (C/W/S) | Digest B / Tok | Synth B | Pub | Fails |',
        '|---|---|---:|---:|---|---:|---:|---:|---:|',
    ]
    for p in report.get('packs') or []:
        disc = p.get('discovery') or {}
        rd = p.get('readable_events') or {}
        syn = p.get('synthesis') or {}
        tf = p.get('timing_and_failures') or {}
        pub_art = ((p.get('published_selection') or {}).get('counts')) if p.get('published_present') else None
        pub_str = str(sum(pub_art.values())) if isinstance(pub_art, dict) else ('yes' if p.get('published_present') else 'no')
        lines.append(
            f"| {p['edition_id']} | {p.get('profile')} | {disc.get('unique_urls')} | "
            f"{p.get('recorded_article_requests')} | {rd.get('cyprus', 0)}/{rd.get('world', 0)}/{rd.get('sports', 0)} | "
            f"{p.get('digest_bytes')} / {p.get('digest_reference_tokens_o200k')} | "
            f"{syn.get('bytes') if syn.get('present') else 'missing'} | {pub_str} | {tf.get('pack_failures_count')} |"
        )
    return '\n'.join(lines) + '\n'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument('--runs', type=Path, required=True)
    parser.add_argument('--start', default='0000-00-00')
    parser.add_argument('--end', default='9999-99-99')
    parser.add_argument('--editions', nargs='*', help='Explicit edition IDs to audit')
    parser.add_argument('--synthesis', type=Path, help='Private sources/synthesis directory')
    parser.add_argument('--portal', type=Path, help='Portal repository checkout')
    parser.add_argument('--must-cover', type=Path, help='Private JSON file of manually reviewed must-cover events')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--markdown', type=Path, help='Optional Markdown summary path')
    parser.add_argument('--discovery-policy', choices=('legacy', 'phase2-v1'), default='legacy')
    parser.add_argument('--ranking-policy', choices=('legacy', 'phase3-v1'), default='legacy')
    args = parser.parse_args()
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    result = audit(
        args.root,
        args.runs,
        args.start,
        args.end,
        synthesis_dir=args.synthesis,
        portal_root=args.portal,
        edition_ids=args.editions,
        must_cover=args.must_cover,
        discovery_policy=args.discovery_policy,
        ranking_policy=args.ranking_policy,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if args.markdown:
        args.markdown.parent.mkdir(parents=True, exist_ok=True)
        args.markdown.write_text(format_markdown(result), encoding='utf-8')
    print(json.dumps({'packs': len(result['packs']), 'output': str(args.output)}))
