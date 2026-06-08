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

    def on_text(text: str):
        if window_ref:
            window_ref[0].set_status('Injecting…', 'working')
        injector.inject(text)
        if window_ref:
            GLib.timeout_add(400, lambda: window_ref[0].set_status('Listening…', 'listening') or False)

    transcriber = WhisperTranscriber(
        on_text=on_text,
        model=settings['model'],
        language=settings['language'],
        threads=settings.get('threads', 4),
    )

    audio = AudioCapture(
        on_segment=lambda path: (
            window_ref[0].set_status('Transcribing…', 'working') if window_ref else None,
            transcriber.submit(path),
        ),
        vad_aggressiveness=settings.get('vad_aggressiveness', 2),
        silence_duration=settings.get('silence_duration', 0.8),
    )

    app = Gtk.Application(application_id='com.voiceover.app')

    def on_activate(app):
        win = VoiceOverWindow(
            app=app,
            on_toggle=lambda active: audio.start() if active else audio.stop(),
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
