"""Public, per-edition notices. Keep annotations out of reporting and day fingerprints."""
from datetime import datetime
import json
import re


BACKUPS = {
    'Αποσπάσματα πηγών': 'Το φύλλο περιέχει αποσπάσματα από τις πηγές.',
    'Gemini': 'Η σύνθεση έγινε με το εφεδρικό σύστημα Gemini.',
}


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate edition notice or field')
        result[key] = value
    return result


def instant(value):
    if not isinstance(value, str) or not re.fullmatch(
            r'\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d{1,6})?)?(?:Z|[+-]\d\d:[0-5]\d)', value):
        raise ValueError('Edition notice needs a timestamp with a UTC offset')
    return datetime.fromisoformat(value.replace('Z', '+00:00'))


def collect(root, bundles, backend):
    path = root / 'content/edition-notices.json'
    corrections = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique_fields) if path.exists() else {}
    if not isinstance(corrections, dict):
        raise ValueError('Expected edition notices keyed by published edition ID')
    notices = {}
    for edition, articles in bundles:
        if edition['status'] != 'published':
            continue
        key = edition['id']
        # Match only the exact titles issued by resilience.compile_slot.
        for method, reason in BACKUPS.items():
            if edition.get('title') == f'Εφεδρική έκδοση · {method} · {key}':
                notices[key] = dict(kind='backup', reason=reason, corrected_at=None)
                break
        if key not in corrections:
            continue
        record = corrections.pop(key)
        if key in notices or not isinstance(record, dict) or set(record) - {'reporting_sha256', 'reason', 'corrected_at'}:
            raise ValueError('Invalid or conflicting edition notice for ' + key)
        if record.get('reporting_sha256') != backend.reporting_fingerprint(edition, articles):
            raise ValueError('Correction notice must match reviewed reporting for ' + key)
        reason = record.get('reason')
        if (not isinstance(reason, str) or not 1 <= len(reason) <= 160
                or reason.strip() != reason or not reason.isprintable()):
            raise ValueError('A correction requires a short public explanation for ' + key)
        if 'corrected_at' in record and instant(record['corrected_at']) < instant(edition['published_at']):
            raise ValueError('Correction predates publication for ' + key)
        notices[key] = dict(kind='corrected', reason=reason, corrected_at=record.get('corrected_at'))
    if corrections:
        raise ValueError('Unknown or unpublished edition in correction notices')
    return notices
