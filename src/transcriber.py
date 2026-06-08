import os
import queue
import subprocess
import threading

WHISPER_BIN = os.environ.get('WHISPER_BIN', 'whisper-cli')
MODELS_DIR = os.environ.get('MODELS_DIR', '/app/models')

_NOISE_TOKENS = frozenset([
    '[BLANK_AUDIO]', '[MUSIC]', '[NOISE]', '[SILENCE]',
    '(Music)', '(Applause)', '(Laughter)',
])


class WhisperTranscriber:
    def __init__(self, on_text, model='large-v3-turbo', language='en', threads=4):
        self._on_text = on_text
        self._model_path = os.path.join(MODELS_DIR, f'ggml-{model}.bin')
        self._language = language
        self._threads = str(threads)
        self._q: queue.Queue[str | None] = queue.Queue()
        self._worker = threading.Thread(target=self._loop, daemon=True)
        self._worker.start()

    def submit(self, wav_path: str):
        self._q.put(wav_path)

    def stop(self):
        self._q.put(None)

    # ----------------------------------------------------------------- private

    def _loop(self):
        while True:
            wav_path = self._q.get()
            if wav_path is None:
                break
            try:
                text = self._run(wav_path)
                if text:
                    self._on_text(text)
            finally:
                if os.path.exists(wav_path):
                    os.unlink(wav_path)

    def _run(self, wav_path: str) -> str | None:
        if not os.path.exists(self._model_path):
            print(f'[transcriber] model not found: {self._model_path}')
            print(f'[transcriber] run: make download-model')
            return None
        try:
            result = subprocess.run(
                [
                    WHISPER_BIN,
                    '-m', self._model_path,
                    '-f', wav_path,
                    '-l', self._language,
                    '-t', self._threads,
                    '-nt',   # no timestamps
                    '-np',   # no extra prints
                ],
                capture_output=True,
                text=True,
                timeout=30,
            )
            return self._clean(result.stdout)
        except subprocess.TimeoutExpired:
            print('[transcriber] timeout')
            return None
        except FileNotFoundError:
            print(f'[transcriber] whisper-cli not found at: {WHISPER_BIN}')
            return None
        except Exception as e:
            print(f'[transcriber] error: {e}')
            return None

    @staticmethod
    def _clean(text: str) -> str | None:
        if not text:
            return None
        for token in _NOISE_TOKENS:
            text = text.replace(token, '')
        text = ' '.join(text.split())
        return text or None
