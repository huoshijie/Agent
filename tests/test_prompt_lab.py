import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import episode
import prompt_lab


class PromptLabTests(unittest.TestCase):
    def test_b_and_c_change_only_music_and_keep_chinese_dialogue(self):
        folder, manifest = prompt_lab.load_lab()
        prompts = {c['name']: episode.inside(folder, c['prompt_file']).read_text() for c in manifest['shots']}
        self.assertEqual(prompts['B'].split('non_diegetic_music:')[0],
                         prompts['C'].split('non_diegetic_music:')[0])
        self.assertNotIn('<d>', prompts['A'])
        self.assertIn('<d>[Chinese] 请系好安全带。</d>', prompts['B'])
        self.assertEqual({s['frames'] for s in manifest['shots']}, {192})
        self.assertEqual({s['image'] for s in manifest['shots']}, {'assets/first-frame.png'})

    def test_failed_generation_stops_following_cases_and_leaves_review_page(self):
        folder, manifest = prompt_lab.load_lab()
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()):
            root = Path(temporary)
            with mock.patch.object(episode, 'generate', return_value=1) as generate, \
                 mock.patch.object(episode, 'collect_latest') as collect:
                code = prompt_lab.run_lab({'output_root': root}, folder, manifest, ['A', 'B'])
            self.assertEqual(code, 1)
            self.assertEqual(generate.call_count, 1)
            collect.assert_not_called()
            result_path = next(root.rglob('results.json'))
            report = json.loads(result_path.read_text())
            self.assertEqual([r['state'] for r in report['cases']], ['failed', 'pending'])
            self.assertTrue((result_path.parent/'compare.html').is_file())
            self.assertEqual(list(root.rglob('*.mp4')), [])

    def test_collection_keeps_original_bytes_and_does_not_mark_quality_passed(self):
        folder, manifest = prompt_lab.load_lab()
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()):
            root = Path(temporary)
            settings = {'output_root': root}
            source = root/'source.mp4'
            # Sentinel bytes test preservation only; not an actual encoded media fixture.
            source.write_bytes(b'mocked video bytes plus original audio bytes')
            def collect(settings, folder, manifest, names):
                for name in names:
                    episode.select_take(settings, folder, name, source)
            with mock.patch.object(episode, 'generate') as generate, \
                 mock.patch.object(episode, 'collect_latest', side_effect=collect):
                code = prompt_lab.run_lab(settings, folder, manifest, ['B'], reuse=True)
            generate.assert_not_called()
            self.assertEqual(code, 0)
            target = next(root.rglob('B.mp4'))
            self.assertEqual(target.read_bytes(), source.read_bytes())
            report = json.loads((target.parent/'results.json').read_text())
            self.assertEqual(report['state'], 'ready_for_review')
            self.assertEqual(report['cases'][0]['sha256'], episode.fingerprint(source))
            self.assertIn('预期台词（非识别结果）', (target.parent/'compare.html').read_text())


if __name__ == '__main__':
    unittest.main()
