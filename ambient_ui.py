"""Artwork and controls for the desktop chat. All rasterization stays local."""
import io
from functools import lru_cache
import math
import random
from pathlib import Path
import sys
import tkinter as tk

from jarvis_hud import HudCore, CYAN, AMBER, RED, SECTORS, STATES, mix
from vector_scene import cairo
from quadria_graphics import clover, living_clover, spark

FONT = 'Segoe UI' if sys.platform == 'win32' else 'Noto Sans'
BG, PANEL, SURFACE = '#0B0E16', '#151A26', '#10141F'
INK, MUTED, LINE = '#EFF3FC', '#A0ABC1', '#2A3244'
ICE, IRIS = '#87D6FF', '#B6A1FF'


@lru_cache(maxsize=96)
def rgb(color):
    return tuple(int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))


def _photo(master, surface, previous=None):
    """Reuse the same Tk photo for animated frames."""
    w, h = surface.get_width(), surface.get_height()
    if surface.get_format() == cairo.FORMAT_ARGB32:
        stream = io.BytesIO()
        surface.write_to_png(stream)
        data, fmt = stream.getvalue(), 'png'
    else:
        surface.flush()
        # Strided memoryview copies walk one byte at a time. Contiguous
        # bytes let Python shuffle the BGRX channels in native slices.
        pixels = bytes(surface.get_data())
        buf = bytearray(w*h*3)
        for i, offset in enumerate((2, 1, 0) if sys.byteorder == 'little' else (1, 2, 3)):
            buf[i::3] = pixels[offset::4]
        data, fmt = f'P6\n{w} {h}\n255\n'.encode() + buf, 'PPM'
    if previous is None:
        return tk.PhotoImage(master=master, data=data, format=fmt)
    previous.configure(data=data, format=fmt)
    return previous


def rounded(c, x, y, w, h, r):
    c.new_sub_path()
    for i, (cx, cy) in enumerate(((x+w-r, y+r), (x+w-r, y+h-r), (x+r, y+h-r), (x+r, y+r))):
        c.arc(cx, cy, r, (i-1)*math.pi/2, i*math.pi/2)
    c.close_path()


def plate(master, w, h, fill, border, radius, previous=None):
    """Transparent rounded corners for the composer and message bubbles."""
    if cairo is None:
        return None
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    c = cairo.Context(s)
    rounded(c, .5, .5, w-1, h-1, min(w/2-1, h/2-1, radius))
    c.set_source_rgb(*rgb(fill))
    c.fill_preserve()
    c.set_line_width(1)
    c.set_source_rgb(*rgb(border))
    c.stroke()
    return _photo(master, s, previous)


def glyph(c, name, x, y, size, color):
    c.save()
    c.translate(x, y)
    c.scale(size/24, size/24)
    c.set_line_width(1.7)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.set_source_rgb(*rgb(color))

    def line(*points):
        c.move_to(*points[:2])
        for i in range(2, len(points), 2):
            c.line_to(*points[i:i+2])
        c.stroke()

    def circle(cx, cy, r):
        c.arc(cx, cy, r, 0, math.tau)
        c.stroke()

    if name == 'brand':
        c.restore()
        clover(c, x, y, size, color, IRIS)
        return
    elif name == 'archive':
        rounded(c, 2, 3.5, 20, 17, 3)
        c.stroke()
        line(9, 4, 9, 20)
        line(5, 8, 6, 8)
        line(5, 11, 6, 11)
    elif name == 'new':
        line(4, 12, 20, 12)
        line(12, 4, 12, 20)
    elif name == 'search':
        circle(10, 10, 6.8)
        line(15.2, 15.2, 20.7, 20.7)
    elif name == 'chat':
        c.move_to(4, 15)
        c.curve_to(-3, -1, 22, -1, 22, 11)
        c.curve_to(22, 18, 15, 22, 8, 19)
        c.line_to(3, 21)
        c.close_path()
        c.stroke()
    elif name == 'mail':
        rounded(c, 2, 4.5, 20, 15, 2.5)
        c.stroke()
        line(3, 6.5, 12, 13.2, 21, 6.5)
    elif name == 'settings':
        circle(12, 12, 3.1)
        for i in range(8):
            a = math.tau*i/8
            for t, r in ((-.39, 8), (-.25, 8), (-.16, 10.1), (.16, 10.1), (.25, 8)):
                c.line_to(12+r*math.cos(a+t), 12+r*math.sin(a+t))
        c.close_path()
        c.stroke()
    elif name == 'send':
        c.set_line_width(2.2)
        line(5, 11, 12, 4, 19, 11)
        line(12, 5, 12, 20)
    elif name == 'voice':
        c.set_line_width(2.2)
        for i, h in enumerate((3, 6, 10, 5, 2.5)):
            line(3+4.5*i, 12-h, 3+4.5*i, 12+h)
    elif name == 'lock':
        rounded(c, 4, 10, 16, 11, 2.4)
        c.stroke()
        c.move_to(7, 10)
        c.arc(12, 7.5, 5, math.pi, math.tau)
        c.line_to(17, 10)
        c.stroke()
        line(12, 14, 12, 16.7)
    elif name == 'logout':
        line(10, 3, 3, 3, 3, 21, 10, 21)
        line(9, 12, 21, 12)
        line(16, 7, 21, 12, 16, 17)
    elif name == 'activity':
        line(1.5, 12, 6, 12, 10, 3, 14, 21, 18, 12, 22.5, 12)
    elif name == 'modello':
        line(2, 7, 12, 2, 22, 7, 12, 12, 2, 7)
        line(2, 12, 12, 17, 22, 12)
        line(2, 17, 12, 22, 22, 17)
    elif name == 'strumenti':
        for i in (3, 13.5):
            for j in (3, 13.5):
                rounded(c, i, j, 7.5, 7.5, 1.8)
                c.stroke()
    elif name == 'guardiano':
        c.move_to(12, 2)
        c.line_to(20, 5.2)
        c.curve_to(21, 13, 19.8, 17.8, 12, 22)
        c.curve_to(4.2, 17.8, 3, 13, 4, 5.2)
        c.close_path()
        c.stroke()
        line(8.7, 11.4, 11, 14, 15.8, 9)
    c.restore()


def icon(master, name, color=MUTED, size=17, gap=7):
    if cairo is None:
        return ''
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, size+gap, size)
    glyph(cairo.Context(s), name, 0, 0, size, color)
    return _photo(master, s)


def brand_mark(label, left, right, phase=0., level=0., separation=0.):
    """Keep the original sidebar footprint and make room vertically for the vines."""
    if cairo is None:
        return
    if not hasattr(label, '_brand_surface'):
        label._brand_surface = cairo.ImageSurface(cairo.FORMAT_RGB24, 45, 54)
    surface = label._brand_surface
    ctx = cairo.Context(surface)
    ctx.set_source_rgb(*rgb(label.cget('bg')))
    ctx.paint()
    ctx.translate(19, 27)
    living_clover(ctx, 31-8*separation, rgb(left), rgb(right), phase, level, separation)
    previous = getattr(label, '_glyph', None)
    label._glyph = _photo(label, surface, previous)
    if previous is None:
        label.configure(image=label._glyph, compound='left')


@lru_cache(maxsize=3)
def _wave_masks(w, h, r, strength):
    """The shape of the stars and waves doesn't change when a colour moves."""
    masks = tuple(cairo.ImageSurface(cairo.FORMAT_A8, w, h) for _ in range(2))
    contexts = [cairo.Context(mask) for mask in masks]
    for c in contexts:
        c.translate(w//2, h//2)
    rng = random.Random(423)
    for _ in range(int(.55*w)):
        x, y = rng.uniform(-w*.5, w*.5), rng.gauss(0, r*.62)
        fade = max(0, 1-(x*2/w)**2) * max(0, 1-(y*2/h)**2)
        c = contexts[int(x >= 0)]
        c.set_source_rgba(1, 1, 1, rng.random()*.91*fade)
        c.arc(x, y, rng.uniform(.22, 1.05), 0, math.tau)
        c.fill()
    for sign, c in zip((-1, 1), contexts):
        c.save()
        c.scale(sign, sign)
        m = min(w*.5, 5*r)
        for n in range(37):
            t = n/36
            grad = cairo.LinearGradient(.58*r, 0, m, 0)
            power = (.14+.68*t**4)*(.38+strength)
            for pos, k in ((0, 0), (.17, .85), (.5, .42), (.94, 0), (1, 0)):
                grad.add_color_stop_rgba(pos, 1, 1, 1, k*power)
            c.set_source(grad)
            c.set_line_width(.75)
            c.move_to(.58*r, (.36+.45*t)*r)
            c.curve_to(.41*m, (.83-t*1.7)*r, .48*m, (-1.6+t*1.9)*r, .68*m, (-.21+.43*t)*r)
            c.curve_to(.84*m, (.72-.65*t)*r, .89*m, (.54-.83*t)*r, m, -.15*r)
            c.stroke()
        c.restore()
    return masks


class AmbientCore(HudCore):
    """An animated sphere on a cached field. Only a small centre tile changes."""

    def __init__(self, canvas, **kwargs):
        self.widget = canvas
        self.tr = getattr(canvas._root(), 'ui', lambda text: text)
        self._images = {}
        self._redraw = self._painted = None
        self._state = 'idle'
        self._hero_height = 0
        self._actions_y = 0
        self._compact = False
        super().__init__(canvas, **kwargs)

    def layout(self, hero_height, actions_y, compact):
        if (hero_height, actions_y, compact) != (self._hero_height, self._actions_y, self._compact):
            self._hero_height, self._actions_y, self._compact = hero_height, actions_y, compact
            if self.geometry:
                self.resize(*self.geometry)

    def _show(self, tag, surface, x, y):
        img = _photo(self.widget, surface, self._images.get(tag))
        self._images[tag] = img
        if not self.widget.find_withtag(tag):
            self.widget.create_image(x, y, image=img, anchor='nw', tags=('ambient', tag))
        else:
            self.widget.coords(tag, x, y)

    def hide(self):
        self._cancel_redraw()
        self._painted = None
        self.widget.delete('ambient')
        self._images.clear()

    def _cancel_redraw(self):
        if self._redraw is not None:
            self.widget.after_cancel(self._redraw)
            self._redraw = None

    def update_telemetry(self, memory_percent):
        # The sidebar owns the memory meter in text mode.
        self.memory_percent = memory_percent

    def resize(self, width, height):
        if width < 10 or height < 10:
            return
        self.geometry = (width, height)
        self.last_frame = None
        self.pressed = False
        self.highlighted = None
        self.action_boxes.clear()
        h = max(10, min(height, self._hero_height or height))
        self.labels_on = self.interactive and not self._compact and width >= 620 and h >= 232
        self.cy = h//2
        self.cx = 34 if self._compact else width//2
        self.radius = max(4, min(.32*h, 108, width*.27))
        if self.interactive:
            offset = min(158, (width-18)//3)
            center = width-1.5*offset-4 if self._compact else self.cx
            y = self.cy if self._compact else self._actions_y
            for i, key in enumerate(SECTORS):
                x = int(center + (i-1)*offset)
                self.action_boxes[key] = (x-offset//2+4, y-19, x+offset//2-4, y+19)
        self._cancel_redraw()
        key = (width, h, self._compact, self.background, self.colors, self.blue,
               self.pulse, self.glow_strength, self.palette.get('symbol'))
        if self.interactive and self._painted and key[2] == self._painted[2]:
            # Keep click targets in sync immediately, even during a drag.
            # Reuse the already painted sky while Tk settles the sidebar.
            self._actions()
            if not self._compact:
                self.widget.coords('sky', self.cx-self._painted[0]//2, self.cy-self._painted[1]//2)
                self.widget.coords('sphere', self.cx-self._side//2, self.cy-self._side//2)
            if key != self._painted:
                self._redraw = self.widget.after(38, self._finish_resize, key)
            return
        self._finish_resize(key)

    def _finish_resize(self, key):
        self._redraw = None
        if cairo is None:
            self._fallback()
        else:
            self._field(*key[:2])
            self._painted = key
        self.tick(0, self._state, 'off')

    @property
    def colors(self):
        if self._state in ('approval', 'error'):
            tone = AMBER if self._state == 'approval' else RED
            return tone, mix(tone, '#FD7047', .35)
        if self.palette:
            return self.palette['left'], self.palette['right']
        if self.accent == CYAN:
            return '#54E4FF', '#B093FF'
        return self.accent, mix(self.blue, self.accent, .62)

    def _field(self, w, h):
        s = self._base = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
        c = cairo.Context(s)
        c.set_source_rgb(*rgb(self.background))
        c.paint()
        self._side = max(10, int(self.radius*2.7)//2*2)
        self._tile = cairo.ImageSurface(cairo.FORMAT_RGB24, self._side, self._side)
        if not self._compact:
            c.translate(self.cx, self.cy)
            r = self.radius
            left, right = self.colors
            # Wide, very soft light behind the orbital paths.
            c.save()
            c.scale(1.85, 1)
            glow = cairo.RadialGradient(0, 0, 0, 0, 0, 1.52*r)
            glow.add_color_stop_rgba(0, *rgb(self.pulse), .35*self.glow_strength)
            glow.add_color_stop_rgba(1, *rgb(self.pulse), 0)
            c.set_source(glow)
            c.paint()
            c.restore()
            for color, mask in zip((left, right), _wave_masks(w, h, r, self.glow_strength)):
                c.set_source_rgb(*rgb(color))
                c.mask_surface(mask, -self.cx, -self.cy)
        self._show('sky', s, 0, 0)

    def _orb(self, phase):
        r, side = self.radius, self._side
        x, y = self.cx-side//2, self.cy-side//2
        c = cairo.Context(self._tile)
        c.set_source_surface(self._base, -x, -y)
        c.paint()
        c.translate(side/2, side/2)
        left, right = self.colors
        glow = self.glow_strength
        blue = '#5276FF' if not self.palette and self.accent == CYAN and self._state not in ('error', 'approval') else self.blue
        g = cairo.RadialGradient(0, 0, 0, 0, 0, 1.33*r)
        for pos, color, a in ((0, self.background, .94), (.46, blue, .25), (.65, blue, .6),
                              (.715, left, .74), (.763, blue, .39), (1, blue, 0)):
            g.add_color_stop_rgba(pos, *rgb(color), a if pos == 0 else a*glow)
        c.set_source(g)
        c.paint()
        colors = cairo.LinearGradient(-r, -.54*r, r, .54*r)
        for t, color in ((0, left), (.27, mix(left, '#FFFFFF', .47)), (.56, blue),
                         (.81, right), (1, mix(right, '#FFFFFF', .3))):
            colors.add_color_stop_rgb(t, *rgb(color))
        c.set_source(colors)
        # Interleaved bands on the sphere. The slow changing tilt creates depth.
        c.set_operator(cairo.OPERATOR_ADD)
        c.set_antialias(cairo.ANTIALIAS_FAST)
        count = 20 if self._compact else 56
        for i in range(count):
            u = i/(count-1)
            angle = phase*.5 + u*math.tau
            c.save()
            c.rotate(angle*.5 + .35*math.sin(angle+phase))
            c.scale(1, .77+.2*math.cos(3*angle-phase))
            c.arc(0, 0, r*(.92+.07*math.sin(4*angle+phase)), 0, math.tau)
            c.restore()
            c.set_line_width(.55 if self._compact else .84)
            c.set_source_rgba(*rgb(left if i < count/2 else right), .13)
            c.stroke()
        c.set_antialias(cairo.ANTIALIAS_DEFAULT)
        c.set_operator(cairo.OPERATOR_OVER)
        for layer in (0, 1):
            c.save()
            c.rotate(phase*.31+layer*1.65)
            c.set_source(colors)
            c.set_line_width(.85 if self._compact else 1.35)
            for i in range(3):
                c.save()
                c.rotate(i*2.094)
                c.scale(1, .79+.09*math.sin(phase+i+layer))
                c.arc(0, 0, r*(.94+.045*layer), -.87, .84)
                c.restore()
                c.stroke()
            c.restore()
        if not self._compact:
            c.set_source_rgba(*rgb(left), .18)
            c.set_line_width(.7)
            c.arc(0, 0, r*1.14, 0, math.tau)
            c.stroke()
            for key, (a, b) in SECTORS.items():
                c.set_source_rgba(*rgb(left if key != 'guardiano' else right), 1 if key == self.highlighted else .48)
                c.set_line_width(2.4 if key == self.highlighted else 1.1)
                c.arc(0, 0, r*1.14, -math.radians(b), -math.radians(a))
                c.stroke()
            for i in range(9):
                a = phase*.6+2.4*i
                d = r*(1.14 if i%2 else 1.06)
                c.set_source_rgba(*rgb(right if i%2 else left), .86)
                c.arc(d*math.cos(a), d*math.sin(a), (1 if i%3 else 1.85), 0, math.tau)
                c.fill()
        symbol = self.palette.get('symbol', 'light')
        if not getattr(self, 'signature', False) and symbol != 'clover':
            if symbol == 'light':
                spark(c, r, left, right, phase)
            self._show('sphere', self._tile, x, y)
            return
        living_clover(c, r*(1.08 if self._compact else .86), rgb(left), rgb(right), phase*2)
        self._show('sphere', self._tile, x, y)

    def _fallback(self):
        """Keep all hit areas and keyboard controls on Tk-only installations."""
        c = self.widget
        c.delete('ambient')
        r, x, y = self.radius, self.cx, self.cy
        for i in range(16):
            path = []
            for n in range(91):
                a = math.tau*n/90
                d = r*(.85+.14*math.cos(3*a+i*.27))
                path.extend((x+d*math.cos(a), y+d*math.sin(a)))
            c.create_line(*path, fill=mix(self.accent, self.blue, i/16), tags='ambient')
        if not getattr(self, 'signature', False) and self.palette.get('symbol') != 'clover':
            if self.palette.get('symbol') != 'empty':
                c.create_oval(x-r*.11,y-r*.11,x+r*.11,y+r*.11,fill=self.accent,outline='',tags='ambient')
            return
        path = Path(__file__).with_name('assets')/'icons'/'jarvis-128.png'
        self._fallback_image = tk.PhotoImage(master=c, file=str(path)).subsample(max(1, round(140/r)))
        c.create_image(x, y, image=self._fallback_image, tags='ambient')

    def _actions(self):
        c = self.widget
        c.delete('actions')
        for i, (key, (x0, y0, x1, y1)) in enumerate(self.action_boxes.items()):
            hot = self.highlighted == key
            accent = self.colors[0] if i == 0 else self.colors[1] if i == 1 else '#75DEC0'
            if key == 'guardiano' and self._state == 'approval':
                accent = AMBER
            cy = (y0+y1)//2
            label = self.tr(key.capitalize())
            tags = ('actions', 'ambient')
            if cairo is not None:
                width, height = x1-x0, y1-y0
                s = cairo.ImageSurface(cairo.FORMAT_RGB24, width, height)
                ctx = cairo.Context(s)
                ctx.set_source_rgb(*rgb(self.background))
                ctx.paint()
                if hot or not self._compact:
                    rounded(ctx, .5, .5, width-1, height-1, 11)
                    ctx.set_source_rgb(*rgb(mix(accent, self.background, (.2 if self.pressed else .11) if hot else .033)))
                    ctx.fill_preserve()
                    ctx.set_source_rgb(*rgb(accent if hot else mix(MUTED, self.background, .18)))
                    ctx.set_line_width(1)
                    ctx.stroke()
                glyph(ctx, key, width//2 - (48, 52, 54)[i], height//2-9, 18, accent)
                self._show(key, s, x0, y0)
            c.create_text((x0+x1)//2+12, cy, text=label, font=(FONT, -14),
                          fill=INK if hot else '#C5CCDE', tags=tags)
        if self._compact and self.geometry[0] >= 660:
            c.create_text(71, self.cy, text=self.tr(STATES.get(self._state, 'Quadria')), font=(FONT, -13),
                          anchor='w', fill=MUTED, tags=('ambient', 'actions'),
                          width=max(100, self.geometry[0]-558))

    def highlight(self, key, pressed=False):
        if not self.interactive or (self.highlighted, self.pressed) == (key, pressed):
            return
        self.highlighted, self.pressed = key, pressed
        self._actions()
        if self.geometry and cairo and self._redraw is None:
            self._orb(self._phase)

    def tick(self, now, state='idle', motion='full', level=0, modules=None):
        if not self.geometry or self._redraw is not None:
            return
        change = state != self._state or self.last_frame is None
        self._state = state
        if change and self.interactive:
            self._actions()
        if not change and (motion != 'full' or now-self.last_frame < .028):
            return
        phase, _ = self._motion_frame(now, .38 if state == 'idle' else 1.23, 0, motion)
        self.last_frame = now
        if cairo is not None:
            self._orb(phase)


class VoiceCore(AmbientCore):
    """Large voice dial. Redraw only the moving centre, never the entire window."""

    def __init__(self, canvas):
        super().__init__(canvas, captions=False)

    def set_theme(self, name, color=None, glow=55, background=BG, palette=None):
        self._voice_theme = (name, color, glow, background, palette or {})
        super().set_theme(name, color, glow, background, palette)

    def resize(self, width, height):
        if width < 40 or height < 40:
            return
        from quadria_graphics import Dial
        self.geometry = width, height
        self.cx, self.cy = width//2, height//2
        size = max(28, min(320, min(width, height)*3//5))
        self.radius = size/2
        self._field(width, height)
        old = getattr(self, 'dial', None)
        self.dial = Dial(size, transparent=False,
                         backdrop=(self._base, size//2-self.cx, size//2-self.cy))
        if old is not None:
            self.dial.resume(old)
        self.widget.delete('voice_caption')
        self._caption = self.widget.create_text(self.cx, min(height-13, self.cy+size//2+45),
                                                font=(FONT, -17), fill=INK,
                                                tags=('ambient', 'voice_caption'))
        self.last_frame = None
        self.tick(self.dial.last or 0, self._state, getattr(self, '_motion', 'off'), self.dial.gain)

    def tick(self, now, state='idle', motion='full', level=0, modules=None):
        if not self.geometry:
            return
        self._motion = motion
        if state != self._state or self.last_frame is None:
            self.widget.itemconfigure(self._caption, text=self.tr(STATES.get(state, '')),
                                      fill=AMBER if state == 'approval' else RED if state == 'error' else INK)
        self._state = state
        self.last_frame = now
        if self.dial.draw(now, 'voice', state, level, self._voice_theme, motion):
            self._show('voice_dial', self.dial.surface, self.cx-self.dial.size//2, self.cy-self.dial.size//2)
