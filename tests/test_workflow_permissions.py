"""Pin validation and publication to their intended events and token scopes."""
from pathlib import Path
import re
import unittest

import yaml


class WorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        workflow = Path(__file__).resolve().parents[1]/'.github/workflows/content-checks.yml'
        cls.flow = yaml.load(workflow.read_text(encoding='utf8'), Loader=yaml.BaseLoader)
        cls.checks = cls.flow['jobs']['checks']
        cls.publisher = cls.flow['jobs']['publish']

    def test_validation_is_read_only_for_all_triggers(self):
        self.assertEqual(self.flow['permissions'], {})
        self.assertEqual(set(self.flow['on']), {'pull_request','push','workflow_dispatch'})
        self.assertEqual(self.checks['permissions'], {'contents':'read'})
        self.assertNotIn('secrets.',str(self.checks))
        self.assertEqual(self.publisher['permissions'], {'contents':'write','pages':'write','actions':'read'})
        self.assertEqual(self.publisher['needs'],'checks')
        for job in self.flow['jobs'].values():
            for step in job['steps']:
                if step.get('uses','').startswith('actions/checkout@'):
                    self.assertEqual(step['with']['persist-credentials'],'false')

    def test_pull_requests_dispatch_and_fork_pushes_cannot_publish(self):
        uploads = {s['with']['name']:s for s in self.checks['steps']
                   if s.get('uses','').startswith('actions/upload-artifact@')}
        self.assertEqual(set(uploads), {'briefing-built-candidate','briefing-gate-report','briefing-candidate-checks'})
        self.assertEqual(uploads['briefing-built-candidate']['with']['path'].splitlines(),
                         ['docs/', 'content/**/*.json'])
        self.assertEqual(uploads['briefing-candidate-checks']['with']['path'],'.work/check-report.json')
        for step in (self.publisher, uploads['briefing-built-candidate'], uploads['briefing-gate-report']):
            # Fail on expressions outside this narrow, auditable set of equality conditions.
            required = {}
            for part in step['if'].split(' && '):
                key,value = re.fullmatch(r"github\.(event_name|ref|repository) == '([^']+)'",part).groups()
                required[key] = value
            repo = 'JoDemon9/Claude-Briefing'
            fork = 'fork/Claude-Briefing'
            for event,ref,project,head,allowed in (
                ('pull_request','refs/pull/42/merge',repo,repo,False),
                ('pull_request','refs/pull/43/merge',repo,fork,False),
                ('workflow_dispatch','refs/heads/main',repo,repo,False),
                ('push','refs/heads/main',fork,fork,False),
                ('push','refs/heads/feature',repo,repo,False),
                ('push','refs/heads/main',repo,repo,True)):
                actual = dict(event_name=event,ref=ref,repository=project,head_repository=head)
                self.assertEqual(all(actual[k]==v for k,v in required.items()),allowed,(event,ref,project))
        self.assertEqual(self.flow['on']['push']['branches'],['main'])

    def test_previous_audit_is_read_before_staging_and_never_replaces_full_audit(self):
        steps = self.publisher['steps']
        prior = next(s for s in steps if s.get('run')=='python scripts/v2/verification_history.py')
        self.assertEqual(prior['env']['PREVIOUS_SHA'],'${{ github.event.before }}')
        self.assertLess(steps.index(prior),next(i for i,s in enumerate(steps)
                                               if 'checked_commit_sha' in s.get('run','')))
        publish = next(s for s in steps if 'scripts/v2/publish.py' in s.get('run',''))
        self.assertEqual(publish['env']['ORACLE_PREVIOUS_SHA'],prior['env']['PREVIOUS_SHA'])
        audit = Path(__file__).resolve().parents[1]/'.github/workflows/verify-deployment.yml'
        flow = yaml.load(audit.read_text(encoding='utf8'),Loader=yaml.BaseLoader)
        self.assertIn('release.py --verify-live --full',str(flow))
        self.assertNotIn('actions/cache',str(flow))

    def test_retry_uses_the_same_run_and_commit(self):
        downloads = [s['with'] for s in self.publisher['steps']
                     if s.get('uses','').startswith('actions/download-artifact@')]
        self.assertEqual({s['name'] for s in downloads},{'briefing-built-candidate','briefing-gate-report'})
        self.assertTrue(all(set(s)=={'name','path'} for s in downloads))
        restore = next(s['run'] for s in self.publisher['steps'] if 'checked_commit_sha' in s.get('run',''))
        self.assertIn('git merge-base --is-ancestor "$GITHUB_SHA" origin/main',restore)
        self.assertIn('git diff --quiet "$GITHUB_SHA" origin/main',restore)
        self.assertIn("candidate.get('checked_commit_sha') != os.environ['GITHUB_SHA']",restore)
        self.assertIn("str(candidate.get('workflow_run_id')) != os.environ['GITHUB_RUN_ID']",restore)
        self.assertNotIn('GITHUB_RUN_ATTEMPT',restore)
        self.assertIn('--checks-receipt .work/check-report.json --publish',str(self.publisher))
