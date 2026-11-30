"""Readiness ownership checks, without launching a desktop or listening socket."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cooking import launch


class LaunchTests(unittest.TestCase):
    def test_apps_layout_uses_local_wrapper_outside_repository(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {}, clear=True):
            repo = Path(tmp) / 'project'
            wrapper = Path(tmp) / 'sdk-local.py'
            wrapper.touch()
            self.assertEqual(launch.sdk_path(repo), wrapper)

    def test_clean_checkout_uses_repository_sdk_wrapper(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {}, clear=True):
            repo = Path(tmp) / 'project'
            self.assertEqual(launch.sdk_path(repo), repo / 'tools/sdk.py')

    def test_explicit_sdk_override_wins_for_worktrees(self):
        with tempfile.TemporaryDirectory() as tmp:
            wrapper = Path(tmp) / 'custom.py'
            with patch.dict(os.environ, {'COOKING_SDK_PATH': str(wrapper)}):
                self.assertEqual(launch.sdk_path(Path(tmp) / 'project'), wrapper.resolve())

    def test_background_service_imports_from_apps_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(launch, 'RUNTIME', Path(tmp)), patch.object(launch.subprocess, 'Popen') as start:
                start.return_value.pid = 123
                launch.background(['python', '-m', 'cooking.server'], 'service')
                cwd = start.call_args.kwargs['cwd']
                self.assertEqual(cwd.name, 'APPs')
                self.assertEqual(cwd / 'cooking', launch.HERE)

    def test_missing_sdk_does_not_start_service(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(launch, 'RUNTIME', Path(tmp)), \
                 patch.object(launch, 'SDK', Path(tmp) / 'missing-sdk.py'), \
                 patch.object(launch, 'SDK_PYTHON', Path(__file__)), \
                 patch.object(launch, 'APP_PYTHON', Path(__file__)), \
                 patch.object(launch, 'background') as start:
                with self.assertRaisesRegex(SystemExit, 'COOKING_SDK_PATH'):
                    launch.main()
                start.assert_not_called()

    def test_unrelated_process_cannot_supply_simulator_readiness(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime = Path(tmp)
            (runtime / 'simulator.pid').write_text('123')
            with patch.object(launch, 'RUNTIME', runtime), patch.object(Path, 'read_bytes', return_value=b'python\0other-service.py\0--port\028076\0'):
                self.assertFalse(launch.owns_simulator())

    def test_expected_sdk_and_package_process_is_recognized(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime = Path(tmp)
            (runtime / 'simulator.pid').write_text('123')
            args = ['python', str(launch.SDK), 'run', str(runtime / 'cooking-copilot.fuiapp'), '--port', '28076']
            with patch.object(launch, 'RUNTIME', runtime), patch.object(Path, 'read_bytes', return_value='\0'.join(args).encode()):
                self.assertTrue(launch.owns_simulator())

    def test_historical_ready_at_cannot_complete_launch(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(launch, 'RUNTIME', Path(tmp)), patch.object(Path, 'is_file', return_value=True), \
                 patch.object(launch, 'listening', return_value=True), patch.object(launch, 'owns_simulator', return_value=True), \
                 patch.object(launch, 'health', return_value={'service': 'cooking-copilot', 'native_ready_at': 1}), \
                 patch.object(launch.time, 'time', return_value=2), patch.object(launch.time, 'sleep'):
                with self.assertRaisesRegex(SystemExit, 'No fresh native Presented'):
                    launch.main()


if __name__ == '__main__':
    unittest.main()
