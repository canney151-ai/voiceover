import os
import queue
import threading
import wave
from collections import deque

import sounddevice as sd
import webrtcvad

SAMPLE_RATE = 16000
CHANNELS = 1
FRAME_MS = 30
FRAME_SAMPLES = int(SAMPLE_RATE * FRAME_MS / 1000)  # 480 samples per frame
FRAME_BYTES = FRAME_SAMPLES * 2                       # int16 = 2 bytes

# Ring buffer of frames kept before speech starts (padding)
_PADDING_FRAMES = int(300 / FRAME_MS)  # 10 frames = 300ms


class AudioCapture:
    def __init__(
        self,
        on_segment,
        vad_aggressiveness=2,
        silence_duration=0.45,
        max_segment_duration=6.0,
        speech_start_ratio=0.6,
        device=None,
    ):
        self._on_segment = on_segment
        self._vad = webrtcvad.Vad(vad_aggressiveness)
        self._silence_frames = max(1, int(silence_duration * 1000 / FRAME_MS))
        self._max_segment_frames = max(1, int(max_segment_duration * 1000 / FRAME_MS))
        self._speech_start_ratio = min(max(speech_start_ratio, 0.1), 1.0)
        self._q = queue.Queue()
        self._active = False
        self._stream = None
        self._worker: threading.Thread | None = None
        self._device = device
        self._reset_state()

    def set_device(self, device):
        was_active = self._active
        if was_active:
            self.stop()
        self._device = device
        if was_active:
            self.start()

    # ------------------------------------------------------------------ public

    def start(self):
        if self._active:
            return
        self._active = True
        self._reset_state()
        self._worker = threading.Thread(target=self._vad_loop, daemon=True)
        self._worker.start()
        try:
            self._stream = sd.RawInputStream(
                samplerate=SAMPLE_RATE,
                channels=CHANNELS,
                dtype='int16',
                blocksize=FRAME_SAMPLES,
                callback=self._audio_cb,
                device=self._device,
            )
            self._stream.start()
        except Exception as e:
            print(f'[audio] failed to open input stream: {e}')
            print('[audio] available devices:', sd.query_devices())
            self._active = False
            self._q.put(None)
            raise

    def stop(self):
        if not self._active:
            return
        self._active = False
        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        self._q.put(None)
        if self._worker:
            self._worker.join(timeout=2)
        self._reset_state()

    # ----------------------------------------------------------------- private

    def _audio_cb(self, indata, frames, time_info, status):
        if status:
            print(f'[audio] callback status: {status}')
        if self._active:
            self._q.put(bytes(indata))

    def _vad_loop(self):
        while True:
            try:
                frame = self._q.get(timeout=0.2)
            except queue.Empty:
                continue
            if frame is None:
                break
            if len(frame) == FRAME_BYTES:
                self._process(frame)

    def _process(self, frame: bytes):
        try:
            is_speech = self._vad.is_speech(frame, SAMPLE_RATE)
        except Exception:
            is_speech = False

        if not self._triggered:
            self._ring.append((frame, is_speech))
            voiced = sum(1 for _, s in self._ring if s)
            required = max(3, int(len(self._ring) * self._speech_start_ratio))
            if len(self._ring) >= 3 and voiced >= required:
                self._triggered = True
                self._buf = [f for f, _ in self._ring]
                self._ring.clear()
                self._silent = 0
        else:
            self._buf.append(frame)
            if len(self._buf) >= self._max_segment_frames:
                self._flush()
                return
            if is_speech:
                self._silent = 0
            else:
                self._silent += 1
                if self._silent >= self._silence_frames:
                    self._flush()

    def _flush(self):
        if not self._buf:
            self._reset_state()
            return
        audio = b''.join(self._buf)
        # Write to shared memory to avoid disk I/O
        path = f'/dev/shm/voiceover_{id(audio) & 0xFFFFFF}.wav'
        try:
            with wave.open(path, 'wb') as wf:
                wf.setnchannels(CHANNELS)
                wf.setsampwidth(2)
                wf.setframerate(SAMPLE_RATE)
                wf.writeframes(audio)
            self._on_segment(path)
        except Exception as e:
            print(f'[audio] flush error: {e}')
            if os.path.exists(path):
                os.unlink(path)
        self._reset_state()

    def _reset_state(self):
        self._triggered = False
        self._buf: list[bytes] = []
        self._silent = 0
        self._ring: deque = deque(maxlen=_PADDING_FRAMES)
