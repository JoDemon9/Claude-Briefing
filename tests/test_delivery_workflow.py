"""Private recovery ticks can check a release without composing or publishing it."""
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import urllib.error


def load(name):
    path = Path(__file__).resolve().parents[1] / 'scripts/v2' / (name + '.py')
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


delivery = load('delivery')
submit = load('submit_synthesis')
prepare = load('pre_run')
EDITION = '2030-01-01-evening'


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.private = self.root / 'private'
        self.summary = self.root / 'summary'
        self.output = self.root / 'output'
        self.args = ['run', '--root', str(self.root), '--private-root', str(self.private),
                     '--github-output', str(self.output)]
        env = mock.patch.dict(os.environ, GITHUB_EVENT_NAME='schedule',
                              GITHUB_REPOSITORY='JoDemon9/Claude-Briefing-Private',
                              GITHUB_STEP_SUMMARY=str(self.summary))
        env.start()
        self.addCleanup(env.stop)

    def test_scheduled_no_op_fails_if_only_submitted_and_does_not_emit_candidate(self):
        md = self.private / 'sources/synthesis' / (EDITION + '.md')
        md.parent.mkdir(parents=True)
        md.write_text('private fixture')
        with mock.patch.object(sys, 'argv', self.args + ['--backup', EDITION]):
            with self.assertRaisesRegex(SystemExit, 'not confirmed'):
                submit.main()
            self.assertFalse(self.output.exists())
            text = self.summary.read_text(encoding='utf-8')
            self.assertIn('submission_present', text)
            self.assertIn('Εκκρεμεί', text)
            self.assertNotIn('private fixture', text)

    def test_existing_edition_gets_rechecked_only_on_private_scheduled_backup(self):
        item = self.root / 'content/editions' / (EDITION + '.json')
        item.parent.mkdir(parents=True)
        item.write_text('{}')
        with mock.patch.object(sys, 'argv', self.args + ['--backup', EDITION]), \
                mock.patch.object(subprocess, 'run', return_value=mock.Mock(returncode=0, stdout='ok')) as run:
            submit.main()
            self.assertEqual(run.call_args.args[0][-1], EDITION)
            os.environ['GITHUB_EVENT_NAME'] = 'workflow_dispatch'
            submit.main()
            os.environ.update(GITHUB_REPOSITORY='JoDemon9/Claude-Briefing', GITHUB_EVENT_NAME='schedule')
            submit.main()
            run.assert_called_once()
            self.assertFalse(self.output.exists())

    def test_lookback_timeout_does_not_block_preparation_or_target_midday(self):
        fake = mock.Mock()
        fake.module.return_value = delivery
        spec = mock.Mock()
        with mock.patch.object(importlib.util, 'spec_from_file_location', return_value=spec), \
                mock.patch.object(importlib.util, 'module_from_spec', return_value=fake), \
                mock.patch.object(subprocess, 'run', side_effect=subprocess.TimeoutExpired('fixture', 15)) as run, \
                mock.patch('sys.stdout', new_callable=io.StringIO) as stdout:
            for slot in ('morning', 'midday', 'evening'):
                fake.prepare.return_value = {'edition_id': '2030-01-01-' + slot}
                with mock.patch.object(sys, 'argv', self.args + ['--slot', slot]):
                    prepare.main()
            self.assertEqual([call.args[0][-1] for call in run.call_args_list],
                             ['2029-12-31-evening', '2030-01-01-morning'])
            self.assertEqual(stdout.getvalue().count('::warning::'), 2)
            self.assertEqual(self.output.read_text().count('edition_id='), 3)

    def test_temporary_fetch_failure_repeats_only_the_same_read(self):
        with mock.patch.object(delivery.time, 'sleep'), \
                mock.patch.object(delivery.urllib.request, 'urlopen',
                                  side_effect=[TimeoutError(), io.BytesIO(b'ok')]) as opener:
            self.assertEqual(delivery.live('portal', 'index.html'), b'ok')
            self.assertEqual(opener.call_args_list[0], opener.call_args_list[1])
            self.assertEqual(opener.call_args.args[0].get_method(), 'GET')
        with mock.patch.object(delivery.urllib.request, 'urlopen',
                               side_effect=urllib.error.HTTPError('url', 404, 'missing', {}, None)) as opener:
            with self.assertRaises(urllib.error.HTTPError):
                delivery.live('source', 'today.html')
            opener.assert_called_once()

    def test_checks_diagnostic_is_for_the_exact_main_push_and_attempt(self):
        repo = {'full_name': 'JoDemon9/Claude-Briefing'}
        head = 'a' * 40
        run = dict(repository=repo, head_repository=repo, event='push', id=12, head_branch='main',
                   path='.github/workflows/content-checks.yml', head_sha=head, run_attempt=2)
        job = dict(name='checks', head_sha=head, run_id=12, run_attempt=2, conclusion='failure')
        with mock.patch.object(subprocess, 'check_output', return_value=head):
            for attempt, expected in ((2, 'CI failure'), (1, 'CI άγνωστο')):
                responses = [json.dumps({'workflow_runs': [run]}),
                             json.dumps({'jobs': [dict(job, run_attempt=attempt)]})]
                with mock.patch.object(delivery, 'download', side_effect=responses):
                    self.assertIn(expected, delivery.check_run(self.root))
