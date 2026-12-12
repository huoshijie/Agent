import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import text_to_video as t


class AutoResolutionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / '中文 空格.txt'
        self.path.write_text('一只猫看向窗外。', encoding='utf-8-sig')

    def test_integer_duration_choices(self):
        expected = {3: '1080p', 4: '1080p', 5: '720p', 8: '720p',
                    10: '720p', 11: '640p', 12: '640p', 13: '576p', 15: '576p'}
        for seconds, resolution in expected.items():
            with self.subTest(seconds=seconds):
                plan = t.make_plan(self.path, seconds)
                self.assertEqual(plan['resolution'], resolution)
                self.assertEqual(plan['resolution_requested'], 'auto')
                selected = plan['resolution_selection']['selected_profile']
                self.assertLessEqual(plan['generation_frames'], selected['max_verified_generation_frames'])
                self.assertIn('一只猫看向窗外。', plan['prompt'])

    def test_fractional_boundaries_follow_frames(self):
        self.assertEqual(t.make_plan(self.path, 107/24)['resolution'], '1080p')
        self.assertEqual(t.make_plan(self.path, 4.48)['resolution'], '720p')
        self.assertEqual(t.make_plan(self.path, 243/24)['resolution'], '720p')
        self.assertEqual(t.make_plan(self.path, 10.15)['resolution'], '640p')

    def test_manual_sizes_and_legacy_benchmark_calls(self):
        plan = t.make_plan(self.path, 15, '768p', '/not/read/in/manual/mode')
        self.assertEqual((plan['generation_width'], plan['generation_height']), (1344, 768))
        self.assertIsNone(plan['resolution_selection'])
        self.assertEqual(plan['generation_frames'], 362)
        for name, size in [('640p', (1152, 640)), ('576p', (1024, 576))]:
            plan = t.make_plan(self.path, 3, name)
            self.assertEqual((plan['output_width'], plan['output_height']), size)

    def test_standard_output_crop_and_exact_clip_duration(self):
        for seconds, expected in [(3, (1920, 1088, 1920, 1080, 4)),
                                  (10, (1280, 736, 1280, 720, 8))]:
            plan = t.make_plan(self.path, seconds)
            self.assertEqual((plan['generation_width'], plan['generation_height'],
                              plan['output_width'], plan['output_height'], plan['crop']['top']), expected)
            self.assertEqual(plan['output_frames'], seconds*24)
            self.assertEqual(plan['output_seconds'], seconds)

    def test_unverified_mode_and_invalid_profile_fail_closed(self):
        config = json.loads((t.runner.ROOT/'profiles/resolution-duration.json').read_text())
        path = Path(self.temp.name)/'profile.json'
        config['profiles'] = [p for p in config['profiles'] if p['id'] == '768p']
        path.write_text(json.dumps(config))
        with self.assertRaisesRegex(ValueError, '没有已验证档位'):
            t.make_plan(self.path, 8, 'auto', str(path))
        config['profiles'][0]['crop']['top'] = 4
        path.write_text(json.dumps(config))
        with self.assertRaisesRegex(ValueError, '裁剪尺寸'):
            t.make_plan(self.path, 8, 'auto', str(path))

    def test_plan_cli_default_does_not_touch_model_or_ffmpeg(self):
        with patch.object(t.episode, 'ffmpeg_executable') as ffmpeg, \
             patch.object(t, 'submit_text') as submit, contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(t.main(['--text-file', str(self.path), '--seconds', '12', '--plan']), 0)
        ffmpeg.assert_not_called(); submit.assert_not_called()
        plan = json.loads(output.getvalue())
        self.assertEqual(plan['resolution'], '640p')
        self.assertEqual(plan['output_frames'], 288)

    def test_structured_text_is_preserved(self):
        prompt = ('integrated_multimodal_description: [Shot 1] Cat.\n\n'
                  'overall_soundscape: Rain.\n\nnon_diegetic_music: N/A')
        self.path.write_text(prompt, encoding='utf-8')
        self.assertEqual(t.make_plan(self.path, 3)['prompt'], prompt)


if __name__ == '__main__':
    unittest.main()
