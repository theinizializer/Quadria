"""Appearance editor with a live local preview and explicit save."""
import colorsys
import time
import tkinter as tk
from tkinter import ttk

from ambient_ui import AmbientCore, VoiceCore, FONT, INK, MUTED, cairo, _photo, rgb
from jarvis_hud import mix
from quadria_theme import CENTERS, DARK, PRESETS, ROLES, normalize, theme_for, valid_hex

MOTION = {'full': 'Completo', 'reduced': 'Ridotto', 'off': 'Disattivato'}


def _dots(master, colors):
    width = 24 + 11*(len(colors)-1)
    if not cairo:
        image = tk.PhotoImage(master=master, width=width, height=18)
        for i, color in enumerate(colors):
            image.put(color, to=(2+i*11, 3, 14+i*11, 15))
        return image
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, 18)
    c = cairo.Context(surface)
    for i, color in enumerate(colors):
        c.arc(9+11*i, 9, 7.7, 0, 6.284)
        c.set_source_rgb(*rgb(color))
        c.fill_preserve()
        c.set_source_rgba(1,1,1,.38)
        c.set_line_width(.9)
        c.stroke()
    return _photo(master, surface)


class Appearance:
    def __init__(self, app, wheel_type):
        self.app, self.host = app, app.content
        self.pending = self.animation = None
        self.preview = None
        self._preview_theme = None
        self.demo = 'Chat'
        self.role = 'left'
        self.center = tk.StringVar()
        self.voice_center = tk.StringVar()
        self.motion = tk.StringVar()
        self.glow = tk.DoubleVar()
        self.brightness = tk.DoubleVar()
        self.hex = tk.StringVar()
        self.hint = app.tr.var()
        self.schemes, self.chips = {}, {}

        header = ttk.Frame(self.host)
        header.pack(fill='x', pady=(0, 12))
        ttk.Label(header, text='Aspetto', style='Title.TLabel').pack(side='left')
        ttk.Button(header, text='Salva aspetto', style='Primary.TButton',
                   command=self.save).pack(side='right')
        ttk.Button(header, text='Annulla modifiche', style='Subtle.TButton',
                   command=self.restore).pack(side='right', padx=8)

        grid = ttk.Frame(self.host)
        grid.pack(fill='x', pady=(0, 12))
        for index, (name, palette) in enumerate(PRESETS.items()):
            button = self._button(grid, name, lambda item=name: self.select(item))
            button.grid(row=index//3, column=index%3, sticky='ew', padx=3, pady=3)
            self._paint(button, [palette[key] for key in ('left','middle','right')], False)
            self.schemes[name] = button
            grid.columnconfigure(index%3, weight=1, uniform='presets')

        self.canvas = tk.Canvas(self.host, height=156, width=120, highlightthickness=0)
        self.canvas.pack(fill='x')
        self.canvas.bind('<Configure>', self._resize)
        self.canvas.bind('<Map>', self._resize)
        self.canvas.bind('<Unmap>', self._pause)
        self.canvas.bind('<Destroy>', self._pause)
        row = ttk.Frame(self.host)
        row.pack(fill='x', pady=(6, 12))
        self.caption = ttk.Label(row, font=(FONT, -14, 'bold'))
        self.caption.pack(side='left', padx=5)
        self.switches = {}
        for label in ('Standby', 'Voce', 'Chat'):
            btn = ttk.Button(row, text=label, style='Nav.TButton',
                             command=lambda name=label: self.scenario(name))
            btn.pack(side='right', padx=2)
            self.switches[label] = btn

        design = ttk.Frame(self.host)
        design.pack(fill='x')
        design.columnconfigure(1, weight=1)
        self.wheel = wheel_type(design, self.pick)
        self.wheel.grid(row=0, column=0, rowspan=2, sticky='n', padx=(3,14))
        self.wheel.configure(bg=app.bg, highlightbackground=app.bg)
        fields = ttk.Frame(design)
        fields.grid(row=0, column=1, sticky='ew')
        for index, (role, label) in enumerate(ROLES.items()):
            btn = self._button(fields, label, lambda key=role: self.focus_color(key))
            self.chips[role] = btn
        fields.bind('<Configure>', self._fit_colors)
        self._columns = None
        self._fit_colors()
        adjust = ttk.Frame(design)
        adjust.grid(row=1, column=1, sticky='ew', pady=(6, 3))
        self.bright_label = ttk.Label(adjust, width=17, style='Hint.TLabel')
        self.bright_label.pack(side='left')
        self.scale = ttk.Scale(adjust, from_=0, to=100, variable=self.brightness,
                               style='Prism.Horizontal.TScale', command=self._light)
        self.scale.pack(side='left', fill='x', expand=True)
        code = ttk.Entry(design, textvariable=self.hex, font=(FONT, -14), width=10,
                         justify='center', style='Search.TEntry')
        code.grid(row=2, column=0, sticky='ew', padx=(3,14), pady=4)
        code.bind('<Return>', self.enter_hex)
        code.bind('<FocusOut>', self.enter_hex)
        halo = ttk.Frame(design)
        halo.grid(row=2, column=1, sticky='ew')
        self.glow_label = ttk.Label(halo, width=17, style='Hint.TLabel')
        self.glow_label.pack(side='left')
        ttk.Scale(halo, from_=0, to=100, variable=self.glow, style='Prism.Horizontal.TScale',
                  command=lambda _: self.refresh()).pack(side='left', fill='x', expand=True)

        options = ttk.Frame(self.host)
        options.pack(fill='x', pady=(8, 0))
        for col, (text, values, variable) in enumerate((
            ('Centro chat', CENTERS, self.center), ('Centro vocale', CENTERS, self.voice_center),
            ('Movimento', MOTION, self.motion)
        )):
            options.columnconfigure(col, weight=1, uniform='choice')
            ttk.Label(options, text=text, style='Hint.TLabel').grid(row=0, column=col, sticky='w', padx=4)
            box = ttk.Combobox(options, state='readonly', width=14)
            variable.set(next(iter(values.values())))
            app.tr.choices(box, variable, values.values())
            box.grid(row=1, column=col, sticky='ew', padx=4, pady=4)
            box.bind('<<ComboboxSelected>>', lambda _: self.refresh(), add='+')
        info = ttk.Label(self.host, textvariable=self.hint, style='Hint.TLabel', wraplength=500)
        info.pack(fill='x', padx=4, pady=(8, 10))
        info.bind('<Configure>', lambda e: info.configure(wraplength=max(200,e.width)))
        self.restore()

    def _button(self, parent, text, action):
        return tk.Button(parent, text=text, compound='left', anchor='w', font=(FONT, -14),
                         padx=11, pady=9, relief='flat', borderwidth=0, highlightthickness=1,
                         highlightcolor=INK, cursor='hand2', command=action)

    def _paint(self, btn, colors, active):
        accent = colors[0] if colors else INK
        base = self.app.panel
        key = (tuple(colors), base, active)
        old = getattr(btn, '_paint_key', None)
        if old == key:
            return
        if not old or old[0] != key[0]:
            btn.sample = _dots(btn, colors)
        btn._paint_key = key
        btn.configure(image=btn.sample, fg=INK, activeforeground=INK,
                      bg=mix(accent, base, .12) if active else base,
                      activebackground=mix(INK, base, .1),
                      highlightbackground=mix(INK, accent, .22) if active else base)

    def _fit_colors(self, event=None):
        cols = 4 if event is None or event.width >= 590 else 2
        if cols == self._columns:
            return
        self._columns = cols
        parent = self.chips['left'].master
        for col in range(4):
            parent.columnconfigure(col, weight=int(col<cols), uniform='colors' if col<cols else '')
        for i, btn in enumerate(self.chips.values()):
            btn.grid(row=i//cols, column=i%cols, sticky='ew', padx=3, pady=3)

    def restore(self):
        config = self.app.jarvis._cfg
        name, _, glow, _, colors = theme_for(config)
        self.center.set(CENTERS[colors.pop('symbol')])
        self.voice_center.set(CENTERS[colors.pop('voice_symbol')])
        self.motion.set(MOTION.get(config.get('motion'),'Completo'))
        self.glow.set(glow if isinstance(glow, (int,float)) else 55)
        self.name, self.colors = name, colors
        self.hint.set('Scegli un colore e usa la ruota o inserisci un codice esadecimale. Il Guardiano mantiene gli avvisi ambra e rossi.')
        self.focus_color(self.role)
        self.scenario(self.demo)
        self.refresh()

    def select(self, name):
        self.name = name
        self.colors = PRESETS[name].copy()
        self.focus_color(self.role)

    def focus_color(self, role):
        self.role = role
        color = self.colors[role]
        self.hue, self.sat, value = colorsys.rgb_to_hsv(*rgb(color))
        self.brightness.set(value*100)
        self.scale.configure(to=32 if role in DARK else 100)
        self.wheel.show_position(self.hue, self.sat)
        self.refresh()

    def _light(self, _):
        self.pick(self.hue, self.sat)

    def pick(self, hue, saturation):
        self.hue, self.sat = hue, saturation
        value = self.wheel.hex_color(hue, saturation, self.brightness.get()/100)
        self.colors[self.role] = normalize(self.role, value)
        self.refresh()

    def enter_hex(self, _=None):
        text = self.hex.get().strip()
        if not text.startswith('#'):
            text = '#'+text
        if not valid_hex(text):
            self.hint.set('Inserisci sei cifre esadecimali, per esempio #F5AF72.')
            return 'break'
        value = normalize(self.role, text)
        if value != self.colors[self.role] or text.upper() != value:
            self.hint.set('Luminosità adattata per mantenere leggibili i testi.' if value != text.upper()
                          else 'Colore aggiornato in anteprima. Salva per applicarlo.')
            self.colors[self.role] = value
            self.focus_color(self.role)
        return 'break'

    def refresh(self):
        self.hex.set(self.colors[self.role])
        self.glow_label.configure(text=self.app.tr('Alone   ') + f'{round(self.glow.get())}%')
        self.bright_label.configure(text=self.app.tr('Luminosità   ') + f'{round(self.brightness.get())}%')
        self._queue_render()

    def _queue_render(self):
        if self.pending is None:
            self.pending = self.canvas.after(16, self._render)

    def _render(self):
        self.pending = None
        if not self.canvas.winfo_viewable():
            return
        for name, button in self.schemes.items():
            palette = PRESETS[name]
            self._paint(button,[palette[key] for key in ('left','middle','right')], name == self.name)
        for key, button in self.chips.items():
            self._paint(button,[self.colors[key]], key == self.role)
        label = self.app.tr(self.name if self.name in PRESETS else 'Personalizzato')
        if self.name in PRESETS and self.colors != PRESETS[self.name]:
            label += self.app.tr('  ·  Modificato')
        if self.caption.cget('text') != label:
            self.caption.configure(text=label)
        theme = theme_for(self.updates())
        if self._preview_theme != theme:
            self._preview_theme = theme
            self.preview.set_theme(*theme)
        size = self.canvas.winfo_width(), self.canvas.winfo_height()
        if size != self.preview.geometry:
            self.preview.resize(*size)
        self._run()

    def updates(self):
        return dict(hud_theme=self.name, palette_source=self.name, ui_palette=self.colors.copy(),
                    hud_color=self.colors['accent'], ui_background=self.colors['background'],
                    core_center=next(k for k,v in CENTERS.items() if v == self.center.get()),
                    voice_center=next(k for k,v in CENTERS.items() if v == self.voice_center.get()),
                    motion=next(k for k,v in MOTION.items() if v == self.motion.get()),
                    hud_glow=round(self.glow.get()))

    def scenario(self, name):
        old = self.demo
        self.demo = name
        for key, btn in self.switches.items():
            btn.state(['selected'] if name == key else ['!selected'])
        if not self.preview or (old == 'Chat') != (name == 'Chat'):
            self._pause()
            if self.preview:
                self.preview.hide()
            self.preview = (VoiceCore(self.canvas) if name != 'Chat' and cairo
                            else AmbientCore(self.canvas, captions=False))
            self._preview_theme = None
            self.refresh()
        else:
            self._run()

    def _resize(self, _=None):
        # A freshly mapped page typically gets several intermediate widths.
        self._queue_render()

    def _pause(self, _=None):
        for token in (self.animation, self.pending):
            if token is not None:
                self.canvas.after_cancel(token)
        self.animation = self.pending = None

    def _run(self, _=None):
        if self.animation is not None or not self.canvas.winfo_viewable():
            return
        mode = next(k for k, v in MOTION.items() if v == self.motion.get())
        state = {'Voce':'listening', 'Chat':'idle', 'Standby':'sleeping'}[self.demo]
        now = time.monotonic()
        self.preview.tick(now, state, mode, .45)
        if mode == 'full':
            self.animation = self.canvas.after(max(5, 40-round((time.monotonic()-now)*1000)), self._animate)

    def _animate(self):
        self.animation = None
        self._run()

    def save(self):
        if not valid_hex('#'+self.hex.get().strip().removeprefix('#')):
            self.enter_hex()
            return
        self.enter_hex()
        updates = self.updates()
        def applied(_):
            self.app._apply_hud_theme()
            self.app._saved()
            if self.canvas.winfo_exists():
                self.refresh()
        self.app.submit(lambda: self.app.jarvis.settings.save(updates=updates), applied)
