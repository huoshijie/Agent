"""Real bundled-FFmpeg checks using synthetic clips; never invokes H3."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import wave
from array import array

import episode
import finish_pilot


@unittest.skipUnless(importlib.util.find_spec('imageio_ffmpeg'), 'install requirements.txt for real FFmpeg checks')
class RealEditTests(unittest.TestCase):
    def create_clip(self, path, frames=226, color='red', tone=440):
        subprocess.run([episode.ffmpeg_executable(), '-nostdin', '-v', 'error', '-f', 'lavfi',
                        '-i', 'color=c=%s:s=320x240:r=24' % color, '-f', 'lavfi',
                        '-i', 'sine=frequency=%s:sample_rate=48000' % tone, '-t', str(frames/24),
                        '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', str(path)], check=True)

    def test_six_shot_pilot_preserves_native_audio_for_exactly_49_seconds(self):
        folder, manifest = episode.load_episode(episode.DEFAULT_EPISODE)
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
            self.assertEqual(report['metadata']['streams'][0]['frames'], 1176)
            self.assertEqual(report['metadata']['format']['duration'], 49.0)
            self.assertEqual([s['actual_frames'] for s in report['shots']], [216, 204, 216, 168, 156, 216])
            self.assertEqual(report['audio'], 'native_required')
            with wave.open(str(next(root.rglob('native.wav'))), 'rb') as audio:
                self.assertEqual(audio.getnframes(), 49 * 48000)
                self.assertEqual(audio.getnchannels(), 2)
            # Real subtitle burn-in and native stereo mix without depending on say voices.
            report_path = next(root.rglob('edit-report.json'))
            final = finish_pilot.finish(report_path.parent/'rough-cut.mp4', root/'finished',
                                        finish_pilot.load_timeline(folder), None, 160, narration=False)
            finished = json.loads((final.parent/'finish-report.json').read_text())
            self.assertEqual(finished['metadata']['streams'][0]['frames'], 1176)
            self.assertFalse(finished['narration_enabled'])
            with wave.open(str(final.parent/'mix.wav'), 'rb') as audio:
                self.assertEqual(audio.getnframes(), 49 * 48000)
                self.assertEqual(audio.getnchannels(), 2)

    def test_nonzero_start_preserves_selected_order_and_changes_content(self):
        folder, manifest = episode.load_episode(episode.DEFAULT_EPISODE)
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()):
            root = Path(temporary)
            red, blue = root / 'red.mp4', root / 'blue.mp4'
            self.create_clip(red, 48, 'red', 400); self.create_clip(blue, 48, 'blue', 800)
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
            # Decode the actual MP4 audio, not merely the pre-mux WAV, and check order.
            data = subprocess.run([episode.ffmpeg_executable(), '-v', 'error', '-i', str(report_path.parent/'rough-cut.mp4'),
                                   '-map', '0:a:0', '-ac', '1', '-ar', '48000', '-f', 's16le', '-'],
                                  check=True, capture_output=True).stdout
            pcm = array('h', data)
            def frequency(at):
                samples = pcm[round(at*48000):round((at+0.1)*48000)]
                return sum(a <= 0 < b for a,b in zip(samples, samples[1:])) / 0.1
            self.assertAlmostEqual(frequency(0.2), 800, delta=20)
            self.assertAlmostEqual(frequency(1.0), 400, delta=20)

    def test_missing_native_audio_stops_instead_of_silencing(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / 'silent.mp4'
            subprocess.run([episode.ffmpeg_executable(), '-v', 'error', '-f', 'lavfi',
                            '-i', 'color=s=320x240:r=24:d=1', '-an', '-c:v', 'libx264', str(source)], check=True)
            with self.assertRaisesRegex(RuntimeError, '原生音轨'):
                episode.extract_audio(episode.ffmpeg_executable(), source, root/'audio.wav', 1)


if __name__ == '__main__':
    unittest.main()
