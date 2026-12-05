"""Real bundled-FFmpeg checks using synthetic clips; never invokes H3."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import episode


@unittest.skipUnless(importlib.util.find_spec('imageio_ffmpeg'), 'install requirements.txt for real FFmpeg checks')
class RealEditTests(unittest.TestCase):
    def create_clip(self, path, frames=124, color='red'):
        subprocess.run([episode.ffmpeg_executable(), '-nostdin', '-v', 'error', '-f', 'lavfi',
                        '-i', 'color=c=%s:s=320x240:r=24' % color, '-frames:v', str(frames),
                        '-c:v', 'libx264', '-pix_fmt', 'yuv420p', str(path)], check=True)

    def test_seven_shot_pilot_produces_exactly_25_seconds(self):
        folder, manifest = episode.load_episode('projects/穿越清朝当皇帝/episodes/ep001-pilot001')
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()):
            root = Path(temporary)
            # Reuse one synthetic input; every shot still passes through the real trim/encode path.
            source = root / "带空格 ' source.mp4"
            self.create_clip(source)
            settings = {'output_root': root / 'output'}
            for shot in manifest['shots']:
                episode.select_take(settings, folder, shot['name'], source)
            episode.assemble(settings, folder, manifest)
            report = json.loads(next(root.rglob('edit-report.json')).read_text())
            self.assertEqual(report['metadata']['streams'][0]['frames'], 600)
            self.assertEqual(report['metadata']['format']['duration'], 25.0)
            self.assertEqual([s['actual_frames'] for s in report['shots']], [120, 96, 96, 96, 72, 48, 72])

    def test_nonzero_start_preserves_selected_order_and_changes_content(self):
        folder, manifest = episode.load_episode('projects/穿越清朝当皇帝/episodes/ep001-pilot001')
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()):
            root = Path(temporary)
            red, blue = root / 'red.mp4', root / 'blue.mp4'
            self.create_clip(red, 48, 'red'); self.create_clip(blue, 48, 'blue')
            settings = {'output_root': root / 'output'}
            episode.select_take(settings, folder, 'p01', red, edit={'start': 0.5, 'duration': 1})
            episode.select_take(settings, folder, 'p02', blue, edit={'start': 0.25, 'duration': 0.75})
            episode.assemble(settings, folder, manifest, ['p02', 'p01'])
            report_path = next(root.rglob('edit-report.json'))
            report = json.loads(report_path.read_text())
            self.assertEqual(report['metadata']['streams'][0]['frames'], 42)
            self.assertEqual(report['metadata']['format']['duration'], 1.75)
            frames = episode.ffmpeg_package().read_frames(str(report_path.parent / 'rough-cut.mp4'))
            info = next(frames)
            self.assertEqual(info['size'], (1344, 768))
            colors = []
            try:
                center = (768 // 2 * 1344 + 1344 // 2) * 3
                for frame in frames:
                    colors.append(tuple(frame[center:center+3]))
            finally:
                frames.close()
            self.assertEqual(len(colors), 42)
            self.assertGreater(colors[0][2], 200)  # Blue first despite the selection write order.
            self.assertGreater(colors[-1][0], 200)  # Red last.


if __name__ == '__main__':
    unittest.main()
