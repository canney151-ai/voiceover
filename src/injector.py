import shutil
import subprocess


class TextInjector:
    def __init__(self):
        self._backend = self._detect()
        if self._backend:
            print(f'[injector] using {self._backend}')
        else:
            print('[injector] WARNING: no injection backend found (wtype or ydotool)')

    def inject(self, text: str):
        if not text or not self._backend:
            return
        text = text.strip() + ' '
        try:
            if self._backend == 'wtype':
                result = subprocess.run(
                    ['wtype', '--', text],
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
            elif self._backend == 'ydotool':
                result = subprocess.run(
                    ['ydotool', 'type', '--key-delay=12', '--', text],
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
            else:
                return
            if result.returncode != 0:
                print(f'[injector] {self._backend} failed with exit code {result.returncode}')
                message = (result.stderr or result.stdout).strip()
                if message:
                    print(message)
        except Exception as e:
            print(f'[injector] error: {e}')

    @staticmethod
    def _detect() -> str | None:
        import os
        # ydotool communicates with the ydotoold daemon via a socket
        # (started on the host by 'make run'). Works on GNOME Wayland where
        # wtype's virtual-keyboard protocol is blocked for non-IME clients.
        socket = os.environ.get(
            'YDOTOOL_SOCKET',
            os.path.join(os.environ.get('XDG_RUNTIME_DIR', '/tmp'), '.ydotool_socket'),
        )
        if shutil.which('ydotool') and os.path.exists(socket):
            return 'ydotool'
        # wtype works on wlroots-based compositors (Sway, Hyprland, etc.)
        if shutil.which('wtype'):
            return 'wtype'
        return None
