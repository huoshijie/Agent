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
        expected = {3: '1080p', 4: '1080p', 5: '800p', 8: '800p',
                    10: '768p', 11: '640p', 12: '640p', 13: '576p', 15: '576p'}
        for seconds, resolution in expected.items():
            with self.subTest(seconds=seconds):
                plan = t.make_plan(self.path, seconds)
                self.assertEqual(plan['resolution'], resolution)
                self.assertEqual(plan['resolution_requested'], 'auto')
                selected = plan['resolution_selection']['selected_profile']
                self.assertEqual(selected['id'], resolution)
                self.assertLessEqual(seconds, plan['resolution_selection']['rule']['max_request_seconds'])
                self.assertIn('一只猫看向窗外。', plan['prompt'])

    def test_fractional_boundaries_follow_requested_seconds(self):
        for seconds, wanted in [(4,'1080p'),(4.0001,'800p'),(8,'800p'),(8.0001,'768p'),
                                (10,'768p'),(10.0001,'640p'),(12,'640p'),(12.0001,'576p')]:
            with self.subTest(seconds=seconds):
                self.assertEqual(t.make_plan(self.path,seconds)['resolution'],wanted)
        self.assertEqual(t.make_plan(self.path,10)['output_frames'],243)
        self.assertEqual(t.make_plan(self.path,10)['resolution'],'768p')

    def test_manual_sizes_and_legacy_benchmark_calls(self):
        plan = t.make_plan(self.path, 15, '768p')
        self.assertEqual((plan['generation_width'], plan['generation_height']), (1344, 768))
        self.assertIsNone(plan['resolution_selection'])
        self.assertEqual(plan['generation_frames'], 362)
        for name, size in [('640p', (1152, 640)), ('576p', (1024, 576))]:
            plan = t.make_plan(self.path, 3, name)
            self.assertEqual((plan['output_width'], plan['output_height']), size)

    def test_standard_output_crop_and_full_generated_duration(self):
        for seconds, expected in [(3, (1920, 1088, 1920, 1080, 4)),
                                  (10, (1344, 768, 1344, 768, 0))]:
            plan = t.make_plan(self.path, seconds)
            self.assertEqual((plan['generation_width'], plan['generation_height'],
                              plan['output_width'], plan['output_height'], plan['crop']['top']), expected)
            self.assertEqual(plan['requested_frames'], seconds*24)
            self.assertEqual(plan['requested_seconds'], seconds)
            self.assertEqual(plan['output_frames'], plan['generation_frames'])
            self.assertEqual(plan['output_seconds'], plan['generation_frames']/24)

    def test_mode_and_invalid_profile_fail_closed(self):
        config = json.loads((t.runner.ROOT/'profiles/resolution-duration.json').read_text())
        path = Path(self.temp.name)/'profile.json'
        profile = next(p for p in config['profiles'] if p['id']=='800p')
        profile['generation_modes']=['image_to_video']
        path.write_text(json.dumps(config))
        with self.assertRaisesRegex(ValueError,'不支持生成模式'):
            t.make_plan(self.path,8,'auto',str(path))
        profile['crop']['top']=4
        path.write_text(json.dumps(config))
        with self.assertRaisesRegex(ValueError,'裁剪尺寸'):
            t.make_plan(self.path,8,'auto',str(path))

    def test_config_controls_dimensions_and_rules(self):
        config=json.loads((t.runner.ROOT/'profiles/resolution-duration.json').read_text())
        path=Path(self.temp.name)/'custom.json'
        profile=next(p for p in config['profiles'] if p['id']=='800p')
        profile['generation_width']=1472;profile['output_width']=1472
        path.write_text(json.dumps(config))
        self.assertEqual(t.make_plan(self.path,5,'auto',str(path))['generation_width'],1472)
        self.assertEqual(t.make_plan(self.path,5,'800p',str(path))['generation_width'],1472)
        config['rules'][1]['resolution']='720p'
        path.write_text(json.dumps(config))
        self.assertEqual(t.make_plan(self.path,5,'auto',str(path))['resolution'],'720p')

    def test_image_and_text_use_same_policy(self):
        for seconds in (3,4,5,8,9,10,11,12,13,15):
            plan=t.make_plan(self.path,seconds)
            profile,selection=t.choose_resolution(plan['generation_frames'],mode='image_to_video',requested_seconds=seconds)
            self.assertEqual(profile['id'],plan['resolution'])
        with self.assertRaisesRegex(ValueError,'requested_seconds'):
            t.choose_resolution(243)

    def test_plan_cli_default_does_not_touch_model_or_ffmpeg(self):
        with patch.object(t.episode, 'ffmpeg_executable') as ffmpeg, \
             patch.object(t, 'submit_text') as submit, contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(t.main(['--text-file', str(self.path), '--seconds', '12', '--plan']), 0)
        ffmpeg.assert_not_called(); submit.assert_not_called()
        plan = json.loads(output.getvalue())
        self.assertEqual(plan['resolution'], '640p')
        self.assertEqual(plan['requested_frames'], 288)
        self.assertEqual(plan['output_frames'], 294)

    def test_five_second_request_keeps_all_124_frames(self):
        plan = t.make_plan(self.path, 5)
        self.assertEqual(plan['resolution'], '800p')
        self.assertEqual(plan['requested_frames'], 120)
        self.assertEqual(plan['output_frames'], 124)
        self.assertAlmostEqual(plan['output_seconds'], 5.1666666667)

    def test_encoder_crops_picture_without_trimming_time(self):
        from unittest.mock import Mock
        plan = t.make_plan(self.path, 5)
        package = Mock()
        def stream(size):
            yield {'size': size, 'fps': 24}
        package.read_frames.side_effect = [stream((1408,800)), stream((1408,800))]
        package.count_frames_and_secs.side_effect = [(124,124/24), (124,124/24)]
        with patch.object(t.episode, 'ffmpeg_package', return_value=package), \
             patch.object(t.subprocess, 'run') as encode:
            t.finish_video(Path('raw.mp4'), Path('out.mp4'), plan,
                           '/mock/ffmpeg', Path(self.temp.name)/'ffmpeg.log')
        args = encode.call_args.args[0]
        self.assertIn('crop=1408:800:0:0', args)
        for flag in ('-t','-to','-frames:v','-shortest','-r'):
            self.assertNotIn(flag, args)

    def test_structured_text_is_preserved(self):
        prompt = ('integrated_multimodal_description: [Shot 1] Cat.\n\n'
                  'overall_soundscape: Rain.\n\nnon_diegetic_music: N/A')
        self.path.write_text(prompt, encoding='utf-8')
        self.assertEqual(t.make_plan(self.path, 3)['prompt'], prompt)


if __name__ == '__main__':
    unittest.main()
