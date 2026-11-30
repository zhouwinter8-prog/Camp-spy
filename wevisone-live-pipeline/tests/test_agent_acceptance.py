"""Interchangeable cases and budget preflight run without Modal or GPU."""
import json
import tempfile
import unittest
from pathlib import Path

from assistant.agent.core import act, plan
from eval.agent.acceptance import load_cases, run, summary
from eval.agent.run_budget import reserve_run, settle
from tests.unified_helpers import envelope as plan


class AcceptanceTests(unittest.TestCase):
    def test_custom_case_and_output_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            cases = Path(directory) / 'different-inputs.json'
            output = Path(directory) / 'results.json'
            cases.write_text(json.dumps([dict(id='unseen', input='任意新句子',
                                             tasks=[], fixture_memory=[],
                                             expected_actions=[act('add_task', target='药店')],
                                             effect='has_tasks')]))
            model = lambda context: plan(act('add_task', target='药店'))
            results = run(model, cases_path=cases, out_path=output)
            self.assertTrue(results[0]['pass_effect'])
            self.assertEqual(summary(results)['fallback_final'], 0)
            self.assertEqual(json.loads(output.read_text())[0]['id'], 'unseen')

    def test_prefix_is_model_input(self):
        with tempfile.TemporaryDirectory() as directory:
            cases = Path(directory) / 'cases.json'
            output = Path(directory) / 'results.json'
            cases.write_text(json.dumps([dict(id='custom', input='再次打招呼',
                                             prefix=['前一句话'], fixture_memory=[],
                                             expected_actions=[act('none')], effect='unchanged')]))
            calls = []
            def model(context):
                calls.append(context['input'])
                return plan(act('none'))
            run(model, cases_path=cases, out_path=output)
            self.assertEqual(calls, ['前一句话', '再次打招呼'])

    def test_repeat_requires_budget_not_once_flag(self):
        with tempfile.TemporaryDirectory() as directory:
            ledger = Path(directory) / 'ledger.json'
            cases = [dict(input='hello')]
            first = reserve_run(cases, 'a.json', ledger)
            with self.assertRaises(RuntimeError):
                reserve_run(cases, 'b.json', ledger)
            settle(first['id'], .02, True, ledger)
            second = reserve_run(cases, 'b.json', ledger)
            self.assertNotEqual(first['id'], second['id'])
            self.assertLessEqual(second['reserved_usd'] + .02, .5)

    def test_failed_stop_keeps_reservation(self):
        with tempfile.TemporaryDirectory() as directory:
            ledger = Path(directory) / 'ledger.json'
            first = reserve_run([dict(input='hello')], 'a.json', ledger)
            settle(first['id'], .01, False, ledger)
            with self.assertRaises(RuntimeError):
                reserve_run([dict(input='hello')], 'b.json', ledger)

    def test_oversize_rejected_before_remote_import(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(RuntimeError):
                reserve_run([dict(input='x')] * 200, 'a.json', Path(directory) / 'ledger.json')
