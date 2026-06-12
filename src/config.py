import os
import tomllib

DEFAULTS = {
    'model': os.environ.get('VOICEOVER_MODEL', 'small'),
    'language': os.environ.get('VOICEOVER_LANGUAGE', 'en'),
    'vad_aggressiveness': 2,
    'silence_duration': 0.45,
    'max_segment_duration': 6.0,
    'speech_start_ratio': 0.6,
    'threads': 4,
}


def load(path='/app/config/settings.toml'):
    try:
        with open(path, 'rb') as f:
            user = tomllib.load(f)
        merged = dict(DEFAULTS)
        merged.update(user)
        if 'audio' in user:
            merged.update(user['audio'])
        if 'transcriber' in user:
            merged.update(user['transcriber'])
        return merged
    except FileNotFoundError:
        return dict(DEFAULTS)
    except Exception as e:
        print(f"Config warning: {e} — using defaults")
        return dict(DEFAULTS)
