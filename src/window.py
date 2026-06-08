import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk, Gdk, GLib
import sounddevice as sd

# python-xlib EWMH: used to set _NET_WM_STATE_ABOVE on X11/XWayland windows
# (GTK4 removed gtk_window_set_keep_above)
_HAS_XLIB = False
try:
    from Xlib import display as _xdisplay
    from Xlib.ext import ewmh as _xewmh
    _HAS_XLIB = True
except ImportError:
    pass

# gtk4-layer-shell — the only reliable always-on-top for GNOME Wayland
_HAS_LAYER_SHELL = False
try:
    gi.require_version('Gtk4LayerShell', '1.0')
    from gi.repository import Gtk4LayerShell
    _HAS_LAYER_SHELL = True
except (ValueError, ImportError) as _e:
    print(f'[window] gtk4-layer-shell unavailable: {_e}')

_CSS = """
window {
    background-color: rgba(22, 22, 30, 0.93);
    border: 1px solid rgba(255, 255, 255, 0.28);
    border-radius: 10px;
}
.bar {
    padding: 6px 8px;
}
button {
    min-width: 30px;
    min-height: 30px;
    padding: 4px;
    background: none;
    border: none;
    color: rgba(220, 220, 240, 0.85);
    border-radius: 7px;
}
button:hover {
    background-color: rgba(255, 255, 255, 0.09);
}
button:checked, button.active {
    color: #ef5350;
    background-color: rgba(239, 83, 80, 0.12);
}
button.pinned {
    color: #42a5f5;
    background-color: rgba(66, 165, 245, 0.12);
}
.status {
    color: rgba(200, 200, 220, 0.65);
    font-size: 11px;
    min-width: 80px;
}
.status.listening {
    color: #ef5350;
}
.status.working {
    color: #ffa726;
}

/* mic device popover */
popover.background {
    background-color: #1c1c2a;
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 8px;
}
popover > contents {
    background-color: #1c1c2a;
    padding: 0;
    border-radius: 8px;
}
.device-popover {
    background-color: transparent;
}
.device-popover entry {
    background-color: rgba(40, 40, 58, 0.98);
    color: rgba(220, 220, 240, 0.9);
    caret-color: rgba(220, 220, 240, 0.85);
    border: none;
    border-bottom: 1px solid rgba(255,255,255,0.1);
    border-radius: 6px 6px 0 0;
    padding: 6px 10px;
    min-width: 210px;
    box-shadow: none;
}
.device-popover entry > text {
    color: rgba(220, 220, 240, 0.9);
}
.device-popover entry placeholder {
    color: rgba(180, 180, 200, 0.45);
}
.device-popover scrolledwindow {
    background-color: transparent;
}
.device-popover listbox {
    background-color: transparent;
    color: rgba(220, 220, 240, 0.85);
    border-radius: 0 0 6px 6px;
}
.device-popover listboxrow {
    background-color: transparent;
    padding: 0;
    border-radius: 0;
}
.device-popover listboxrow:hover {
    background-color: rgba(255, 255, 255, 0.07);
}
.device-popover listboxrow:selected {
    background-color: rgba(66, 165, 245, 0.18);
}
.device-popover listboxrow > label {
    color: rgba(220, 220, 240, 0.85);
    font-size: 12px;
    padding: 6px 12px;
}
.device-popover listboxrow:selected > label {
    color: #42a5f5;
}
"""


class VoiceOverWindow(Gtk.ApplicationWindow):
    def __init__(self, app, on_toggle, on_device_change=None):
        super().__init__(application=app)
        self._on_toggle = on_toggle
        self._on_device_change = on_device_change
        self._recording = False
        self._devices = []
        self._row_device = {}

        self._apply_css()
        self._setup_window()
        self._build_ui()

    # ------------------------------------------------------------------ public

    def set_status(self, text: str, style: str = ''):
        GLib.idle_add(self._update_status, text, style)

    # ----------------------------------------------------------------- private

    def _apply_css(self):
        provider = Gtk.CssProvider()
        provider.load_from_data(_CSS.encode())
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(),
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

    def _setup_window(self):
        self.set_title('VoiceOver')

        # is_supported() checks if the compositor advertises zwlr_layer_shell_v1.
        # Guard with a Wayland display check first — calling it on an X11
        # display fires a C assertion inside the C library.
        display = Gdk.Display.get_default()
        _is_wayland = 'Wayland' in type(display).__name__
        self._use_layer = _HAS_LAYER_SHELL and _is_wayland and Gtk4LayerShell.is_supported()
        print(f'[window] layer_shell={_HAS_LAYER_SHELL} supported={self._use_layer}')

        if self._use_layer:
            # Must be called before the window is realized / presented
            Gtk4LayerShell.init_for_window(self)
            Gtk4LayerShell.set_layer(self, Gtk4LayerShell.Layer.OVERLAY)
            Gtk4LayerShell.set_namespace(self, 'voiceover')
            Gtk4LayerShell.set_anchor(self, Gtk4LayerShell.Edge.TOP, True)
            Gtk4LayerShell.set_anchor(self, Gtk4LayerShell.Edge.RIGHT, True)
            Gtk4LayerShell.set_margin(self, Gtk4LayerShell.Edge.TOP, 16)
            Gtk4LayerShell.set_margin(self, Gtk4LayerShell.Edge.RIGHT, 16)
            Gtk4LayerShell.set_keyboard_mode(
                self, Gtk4LayerShell.KeyboardMode.ON_DEMAND
            )
        else:
            # X11 / non-layer-shell: set _NET_WM_STATE_ABOVE after realize
            self.connect('realize', lambda w: GLib.timeout_add(200, self._set_above, True))

        self.set_default_size(320, 56)
        self.set_resizable(False)
        self.set_decorated(False)

    def _build_ui(self):
        handle = Gtk.WindowHandle()

        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        bar.add_css_class('bar')
        handle.set_child(bar)
        self.set_child(handle)

        # Microphone toggle
        self.mic_btn = Gtk.ToggleButton()
        self.mic_btn.set_icon_name('audio-input-microphone-symbolic')
        self.mic_btn.set_tooltip_text('Toggle dictation')
        self.mic_btn.connect('toggled', self._on_mic_toggled)
        bar.append(self.mic_btn)

        # Status label (centre)
        self.status_lbl = Gtk.Label(label='Idle')
        self.status_lbl.add_css_class('status')
        self.status_lbl.set_hexpand(True)
        self.status_lbl.set_halign(Gtk.Align.CENTER)
        bar.append(self.status_lbl)

        # Microphone device selector
        self._build_device_btn(bar)

        # Pin / always-on-top toggle — starts active (OVERLAY layer)
        self.pin_btn = Gtk.ToggleButton()
        self.pin_btn.set_icon_name('view-pin-symbolic')
        tip = ('Pinned: above all windows  |  Unpinned: above normal windows'
               if _HAS_LAYER_SHELL else 'Keep on top (compositor-dependent)')
        self.pin_btn.set_tooltip_text(tip)
        self.pin_btn.connect('toggled', self._on_pin_toggled)
        self.pin_btn.set_active(True)   # start pinned (OVERLAY)
        bar.append(self.pin_btn)

        # Close
        close_btn = Gtk.Button()
        close_btn.set_icon_name('window-close-symbolic')
        close_btn.set_tooltip_text('Quit')
        close_btn.connect('clicked', lambda _: self.get_application().quit())
        bar.append(close_btn)

    def _build_device_btn(self, bar):
        self._devices = self._query_devices()

        self.device_btn = Gtk.MenuButton()
        self.device_btn.set_icon_name('audio-card-symbolic')
        self.device_btn.set_tooltip_text('Select microphone')
        self.device_btn.set_always_show_arrow(False)

        # ── popover ──────────────────────────────────────────────────────────
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        box.add_css_class('device-popover')

        self._search = Gtk.SearchEntry()
        self._search.set_placeholder_text('Search microphones…')
        self._search.connect('search-changed',
                              lambda _: self._device_list.invalidate_filter())
        box.append(self._search)

        self._device_list = Gtk.ListBox()
        self._device_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self._device_list.set_filter_func(self._filter_row)
        self._device_list.connect('row-activated', self._on_device_activated)

        for idx, name in self._devices:
            row = Gtk.ListBoxRow()
            lbl = Gtk.Label(label=name)
            lbl.set_xalign(0)
            lbl.set_ellipsize(3)  # Pango.EllipsizeMode.END
            row.set_child(lbl)
            self._row_device[row] = idx
            self._device_list.append(row)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_min_content_width(220)
        scroll.set_min_content_height(80)
        scroll.set_max_content_height(220)
        scroll.set_child(self._device_list)
        box.append(scroll)

        popover = Gtk.Popover()
        popover.set_child(box)
        popover.set_has_arrow(False)
        popover.connect('show', lambda _: self._search.grab_focus())
        self.device_btn.set_popover(popover)

        bar.append(self.device_btn)

        # Auto-select PulseAudio device on startup
        pulse_idx = next(
            (idx for idx, name in self._devices
             if idx is not None and 'pulse' in name.lower()),
            None,
        )
        if pulse_idx is not None and self._on_device_change:
            self._on_device_change(pulse_idx)
            pulse_name = next(n for i, n in self._devices if i == pulse_idx)
            self.device_btn.set_tooltip_text(f'Microphone: {pulse_name}')

    def _set_above(self, active: bool) -> bool:
        """Set or clear _NET_WM_STATE_ABOVE via EWMH (X11/XWayland only).
        Also marks WM_HINTS.input=False so this window never steals keyboard
        focus from the app the user is dictating into."""
        if not _HAS_XLIB:
            return False
        try:
            from gi.repository import GdkX11
            surface = self.get_surface()
            if not surface:
                return False
            xid = GdkX11.X11Surface.cast_from(surface).get_xid()
            d = _xdisplay.Display()
            ewmh = _xewmh.EWMH(d)
            win = d.create_resource_object('window', xid)
            ewmh.setWmState(win, 1 if active else 0, '_NET_WM_STATE_ABOVE')
            # WM_HINTS: flags=InputHint(1), input=False(0) — tell the WM this
            # window does not accept keyboard focus; prevents mic-button clicks
            # from stealing focus away from the target application.
            WM_HINTS = d.intern_atom('WM_HINTS')
            win.change_property(WM_HINTS, WM_HINTS, 32, [1, 0, 1, 0, 0, 0, 0, 0, 0])
            d.flush()
        except Exception as e:
            print(f'[window] _set_above failed: {e}')
        return False  # GLib.timeout_add one-shot

    def _query_devices(self):
        result = [(None, 'Default')]
        try:
            for i, d in enumerate(sd.query_devices()):
                if d['max_input_channels'] > 0:
                    result.append((i, d['name']))
        except Exception as e:
            print(f'[window] device query failed: {e}')
        return result

    def _filter_row(self, row):
        query = self._search.get_text().strip().lower()
        if not query:
            return True
        lbl = row.get_child()
        return bool(lbl and query in lbl.get_label().lower())

    # ----------------------------------------------------------------- events

    def _on_mic_toggled(self, btn):
        self._recording = btn.get_active()
        if self._recording:
            self.mic_btn.add_css_class('active')
            self._update_status('Listening…', 'listening')
        else:
            self.mic_btn.remove_css_class('active')
            self._update_status('Idle', '')
        try:
            self._on_toggle(self._recording)
        except Exception as e:
            print(f'[window] audio error: {e}')
            if self._recording:
                self.mic_btn.set_active(False)

    def _on_pin_toggled(self, btn):
        active = btn.get_active()
        if active:
            btn.add_css_class('pinned')
        else:
            btn.remove_css_class('pinned')

        if self._use_layer:
            # OVERLAY: above fullscreen/maximised windows
            # TOP:     above normal windows only
            layer = (Gtk4LayerShell.Layer.OVERLAY if active
                     else Gtk4LayerShell.Layer.TOP)
            Gtk4LayerShell.set_layer(self, layer)
        else:
            self._set_above(active)

    def _on_device_activated(self, _listbox, row):
        idx = self._row_device.get(row)
        if self._on_device_change:
            self._on_device_change(idx)
        self.device_btn.get_popover().popdown()
        name = next((n for i, n in self._devices if i == idx), 'Default')
        self.device_btn.set_tooltip_text(f'Microphone: {name}')

    def _update_status(self, text: str, style: str = '') -> bool:
        self.status_lbl.set_label(text)
        for cls in ('listening', 'working'):
            self.status_lbl.remove_css_class(cls)
        if style:
            self.status_lbl.add_css_class(style)
        return False
