import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from cooking.zion_bridge import ZionError, ZionInterpreter


class ZionBridgeTests(unittest.TestCase):
    def test_real_protocol_preserves_user_text_as_variable_and_polls(self):
        calls = []
        expected = {'summary': '人数改为3', 'actions': [{'op': 'meal.update', 'servings': 3}],
                    'clarification': None}
        def graphql(query, variables, timeout):
            calls.append((query, variables))
            if query.startswith('mutation'):
                return {'fz_zai_y0sdr8mb5': 42}
            return {'fz_zai_conversation_result': {'status': 'COMPLETED',
                                                  'data': json.dumps(expected)}}
        user_text = '三个人 $(echo secret) & "do not execute"'
        actual = ZionInterpreter(graphql=graphql).interpret({'request': user_text})
        self.assertEqual(actual, expected)
        self.assertNotIn(user_text, calls[0][0])
        self.assertEqual(json.loads(calls[0][1]['request'])['request'], user_text)
        self.assertEqual(calls[1][1], {'id': 42})

    def test_provider_failure_never_leaks_payload(self):
        responses = iter([{'fz_zai_y0sdr8mb5': 1}, {'fz_zai_conversation_result': {
            'status': 'FAILED', 'data': {'token': 'PRIVATE'}}}])
        client = ZionInterpreter(graphql=lambda *a: next(responses))
        with self.assertRaisesRegex(ZionError, '^Zion model invocation failed.$'):
            client.interpret({'request': 'hello'})

    def test_invalid_model_json_is_not_repaired_or_executed(self):
        for raw in ('```json\n{}\n```', '[]', 'null'):
            with self.subTest(raw=raw):
                responses = iter([{'fz_zai_y0sdr8mb5': 1}, {'fz_zai_conversation_result': {
                    'status': 'COMPLETED', 'data': raw}}])
                with self.assertRaises(ZionError):
                    ZionInterpreter(graphql=lambda *a: next(responses)).interpret({})

    def test_polling_has_one_overall_deadline(self):
        clock = [0.0]
        def graphql(query, *args):
            if query.startswith('mutation'):
                return {'fz_zai_y0sdr8mb5': 1}
            return {'fz_zai_conversation_result': {'status': 'IN_PROGRESS'}}
        def sleep(seconds):
            clock[0] += seconds
        with self.assertRaisesRegex(ZionError, 'timed out'):
            ZionInterpreter(graphql=graphql, timeout=3, poll_interval=1,
                            clock=lambda: clock[0], sleep=sleep).interpret({})
        self.assertEqual(clock[0], 3)

    def test_transport_uses_no_shell_and_disables_sensitive_logs(self):
        completed = subprocess.CompletedProcess([], 0, '{"ok":true}', '')
        with patch('cooking.zion_bridge.cli_prefix', return_value=['node', 'npx-cli.js', '-y', 'zion-mcp@2.8.3']), \
             patch('cooking.zion_bridge.subprocess.run', return_value=completed) as run:
            result = ZionInterpreter()._cli_graphql('query{test}', {'value': '& $(hello)'}, 10)
        self.assertEqual(result, {'ok': True})
        self.assertFalse(run.call_args.kwargs['shell'])
        self.assertEqual(run.call_args.kwargs['env']['MCP_LOG_FILE'], 'off')
        self.assertEqual(run.call_args.kwargs['env']['MCP_AUTO_UPGRADE'], '0')

    def test_cli_error_is_sanitized(self):
        completed = subprocess.CompletedProcess([], 0, '{"error":"PRIVATE"}', '')
        with patch('cooking.zion_bridge.cli_prefix', return_value=['npx']), \
             patch('cooking.zion_bridge.subprocess.run', return_value=completed):
            with self.assertRaises(ZionError) as error:
                ZionInterpreter()._cli_graphql('query{x}', {}, 1)
        self.assertNotIn('PRIVATE', str(error.exception))

    def test_wsl_interop_forwards_log_controls_without_credentials(self):
        completed = subprocess.CompletedProcess([], 0, '{"ok":true}', '')
        with patch('cooking.zion_bridge.os.name', 'posix'), \
             patch.dict('cooking.zion_bridge.os.environ', {
                 'ZION_WINDOWS_NODE': '/mnt/e/node.exe', 'WSLENV': 'EXISTING/p'}), \
             patch('cooking.zion_bridge.cli_prefix', return_value=['/mnt/e/node.exe']), \
             patch('cooking.zion_bridge.subprocess.run', return_value=completed) as run:
            ZionInterpreter()._cli_graphql('query{x}', {}, 1)
        forwarded = run.call_args.kwargs['env']['WSLENV'].split(':')
        self.assertIn('EXISTING/p', forwarded)
        self.assertIn('MCP_LOG_FILE', forwarded)
        self.assertIn('MCP_AUTO_UPGRADE', forwarded)

    def test_rejects_graphql_identifier_injection(self):
        with self.assertRaises(ValueError):
            ZionInterpreter(agent_id='x){evil}')
