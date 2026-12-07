import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import crash10


class CrashWorkflowTests(unittest.TestCase):
    def test_scene_partition_and_render_bounds(self):
        folder, manifest, scenes = crash10.read_package()
        self.assertEqual([n for sc in scenes for n in sc['shots']], [s['name'] for s in manifest['shots']])
        self.assertEqual(sum(sc['duration'] for sc in scenes), 600)
        self.assertEqual(scenes[0]['shots'], ['c001', 'c002', 'c003', 'c004', 'c005', 'c006'])
        self.assertEqual(scenes[-1]['shots'][-1], 'c081')
        for shot in manifest['shots']:
            self.assertEqual((shot['frames'] - 5) % 17, 0)
            self.assertLessEqual(shot['frames'], 226)
            self.assertGreaterEqual(shot['frames'], shot['edit']['duration'] * 24)

    def test_dry_run_does_not_generate_or_select(self):
        with mock.patch.object(crash10, 'check_inputs') as check, mock.patch.object(crash10.subprocess, 'Popen') as popen, contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(crash10.main(['scene', 'A12', '--skip-generation', '--dry-run']), 0)
        check.assert_not_called(); popen.assert_not_called()
        self.assertNotIn(' generate ', out.getvalue())
        self.assertIn('assemble --shots c075 c076 c077 c078 c079 c080 c081', out.getvalue())

    def test_failed_generation_stops_before_collect(self):
        folder, manifest, scenes = crash10.read_package()
        fake_child = mock.Mock()
        fake_child.stdout = io.StringIO('synthetic failure\n')
        fake_child.wait.return_value = 42
        with tempfile.TemporaryDirectory() as temporary:
            local = Path(temporary)
            with mock.patch.object(crash10, 'check_inputs'), mock.patch.object(crash10.runner, 'load_settings', return_value={}), mock.patch.object(crash10.episode, 'local_dir', return_value=local), mock.patch.object(crash10.subprocess, 'Popen', return_value=fake_child) as popen, contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(crash10.workflow(folder, manifest, scenes[0]['shots'], None, False, False), 42)
            self.assertEqual(popen.call_count, 1)
            state = json.loads(next(local.glob('workflows/*/status.json')).read_text())
            self.assertEqual(state['state'], 'failed')
            self.assertEqual(state['exit_code'], 42)
            self.assertEqual(state['stage'], 'generate c001')

    def test_skip_generation_keeps_scene_order(self):
        self.assertEqual(crash10.commands_for(['c013', 'c014'], True), [
            ['collect', '--shots', 'c013', 'c014'], ['assemble', '--shots', 'c013', 'c014']])

    def test_collect_option_is_forwarded(self):
        with mock.patch.object(crash10.subprocess, 'run') as run:
            run.return_value.returncode = 0
            self.assertEqual(crash10.main(['collect', '--shots', 'c001', 'c002']), 0)
        self.assertEqual(run.call_args.args[0][-4:], ['collect', '--shots', 'c001', 'c002'])


if __name__ == '__main__':
    unittest.main()
