import sys
import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk, GLib

import config
from audio import AudioCapture
from injector import TextInjector
from transcriber import WhisperTranscriber
from window import VoiceOverWindow


def main():
    settings = config.load()

    injector = TextInjector()

    window_ref: list[VoiceOverWindow] = []

    def on_state(state: str, pending: int):
        if not window_ref:
            return
        window = window_ref[0]
        if state == 'queued' and pending > 1:
            window.set_status(f'Queued ({pending})…', 'working')
        elif state == 'transcribing':
            label = 'Transcribing…' if pending <= 1 else f'Transcribing ({pending})…'
            window.set_status(label, 'working')
        elif state == 'idle':
            if window.mic_btn.get_active():
                window.set_status('Listening…', 'listening')
            else:
                window.set_status('Idle')

    def on_text(text: str):
        if window_ref:
            window_ref[0].set_status('Injecting…', 'working')
        injector.inject(text)

    transcriber = WhisperTranscriber(
        on_text=on_text,
        on_state=on_state,
        model=settings['model'],
        language=settings['language'],
        threads=settings.get('threads', 4),
    )

    audio = AudioCapture(
        on_segment=lambda path: (
            transcriber.submit(path),
        ),
        vad_aggressiveness=settings.get('vad_aggressiveness', 2),
        silence_duration=settings.get('silence_duration', 0.45),
        max_segment_duration=settings.get('max_segment_duration', 6.0),
        speech_start_ratio=settings.get('speech_start_ratio', 0.6),
    )

    app = Gtk.Application(application_id='com.voiceover.app')

    def on_activate(app):
        def handle_toggle(active: bool):
            if not window_ref:
                return
            if active:
                try:
                    audio.start()
                    window_ref[0].set_status('Listening…', 'listening')
                except Exception:
                    window_ref[0].set_status('Mic error', 'working')
                    window_ref[0].mic_btn.set_active(False)
            else:
                audio.stop()
                window_ref[0].set_status('Idle')

        win = VoiceOverWindow(
            app=app,
            on_toggle=handle_toggle,
            on_device_change=audio.set_device,
        )
        window_ref.append(win)
        win.present()

    app.connect('activate', on_activate)

    try:
        app.run(sys.argv)
    finally:
        audio.stop()
        transcriber.stop()


if __name__ == '__main__':
    main()
