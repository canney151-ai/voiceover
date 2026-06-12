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
    def __init__(self, on_text, on_state=None, model='small', language='en', threads=4):
        self._on_text = on_text
        self._on_state = on_state
        self._requested_model = model
        self._env_model = os.environ.get('VOICEOVER_MODEL')
        self._resolved_model_path: str | None = None
        self._language = language
        self._threads = str(threads)
        self._q: queue.Queue[str | None] = queue.Queue()
        self._lock = threading.Lock()
        self._pending = 0
        self._worker = threading.Thread(target=self._loop, daemon=True)
        self._worker.start()

    def submit(self, wav_path: str):
        with self._lock:
            self._pending += 1
            pending = self._pending
        self._q.put(wav_path)
        self._emit_state('queued', pending)

    def stop(self):
        self._q.put(None)

    # ----------------------------------------------------------------- private

    def _loop(self):
        while True:
            wav_path = self._q.get()
            if wav_path is None:
                break
            with self._lock:
                pending = self._pending
            self._emit_state('transcribing', pending)
            try:
                text = self._run(wav_path)
                if text:
                    self._on_text(text)
            finally:
                if os.path.exists(wav_path):
                    os.unlink(wav_path)
                with self._lock:
                    self._pending = max(0, self._pending - 1)
                    pending = self._pending
                self._emit_state('idle' if pending == 0 else 'queued', pending)

    def _run(self, wav_path: str) -> str | None:
        model_path = self._resolve_model_path()
        if not model_path:
            requested_path = os.path.join(MODELS_DIR, f'ggml-{self._requested_model}.bin')
            print(f'[transcriber] model not found: {requested_path}')
            available = self._list_available_models()
            if available:
                print(f"[transcriber] available models: {', '.join(available)}")
            print(f'[transcriber] run: make download-model MODEL={self._requested_model}')
            return None
        try:
            result = subprocess.run(
                [
                    WHISPER_BIN,
                    '-m', model_path,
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
            if result.returncode != 0:
                print(f'[transcriber] whisper-cli failed with exit code {result.returncode}')
                if result.stderr:
                    print(result.stderr.strip())
                return None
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

    def _resolve_model_path(self) -> str | None:
        for model_name in self._candidate_models():
            model_path = os.path.join(MODELS_DIR, f'ggml-{model_name}.bin')
            if os.path.exists(model_path):
                if self._resolved_model_path != model_path:
                    if model_name != self._requested_model:
                        print(
                            f'[transcriber] requested model "{self._requested_model}" is missing; '
                            f'using "{model_name}"'
                        )
                    self._resolved_model_path = model_path
                return model_path
        self._resolved_model_path = None
        return None

    def _candidate_models(self) -> list[str]:
        candidates: list[str] = []
        seen: set[str] = set()

        def add(name: str | None):
            if name and name not in seen:
                seen.add(name)
                candidates.append(name)

        add(self._requested_model)
        add(self._env_model)
        for model_name in self._list_available_models():
            add(model_name)
        return candidates

    @staticmethod
    def _list_available_models() -> list[str]:
        try:
            files = sorted(os.listdir(MODELS_DIR))
        except FileNotFoundError:
            return []
        return [
            name[len('ggml-'):-len('.bin')]
            for name in files
            if name.startswith('ggml-') and name.endswith('.bin')
        ]

    def _emit_state(self, state: str, pending: int):
        if not self._on_state:
            return
        try:
            self._on_state(state, pending)
        except Exception as e:
            print(f'[transcriber] state callback error: {e}')

    @staticmethod
    def _clean(text: str) -> str | None:
        if not text:
            return None
        for token in _NOISE_TOKENS:
            text = text.replace(token, '')
        text = ' '.join(text.split())
        return text or None
