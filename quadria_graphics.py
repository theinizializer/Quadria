"""Small shared Cairo renderer for the two floating Quadria controls."""
from functools import lru_cache
import math
from pathlib import Path
import re

from vector_scene import cairo
from living_clover import draw as living_clover
from jarvis_hud import AMBER, RED, CYAN, HUD_THEMES, mix


@lru_cache(maxsize=3)
def _artwork(name):
    asset = Path(__file__).with_name('assets') / (name+'.png')
    return cairo.ImageSurface.create_from_png(str(asset))


def clover(ctx, x, y, width, color='#ECFAFF', secondary='#A8D9FF', *, roots=False):
    """Use the original drawing at large sizes and a bolder leaf outline in small icons."""
    art = _artwork('clover-full' if roots else 'clover-small' if width < 46 else 'clover')
    ctx.save()
    ctx.translate(x, y)
    scale = width / art.get_width()
    ctx.scale(scale, scale)
    gradient = cairo.LinearGradient(0, 0, art.get_width(), art.get_height())
    gradient.add_color_stop_rgb(0, *rgb(color))
    gradient.add_color_stop_rgb(1, *rgb(secondary))
    ctx.set_source(gradient)
    mask = cairo.SurfacePattern(art)
    mask.set_filter(cairo.FILTER_BEST)
    ctx.mask(mask)
    ctx.restore()


@lru_cache(maxsize=64)
def rgb(value):
    return tuple(int(value[i:i+2],16)/255 for i in (1,3,5))


def _circle(c, r, color, alpha, width=1):
    c.arc(0, 0, r, 0, math.tau)
    c.set_source_rgba(*rgb(color), alpha)
    c.set_line_width(width)
    c.stroke()


def spark(c, r, left, right, phase=0):
    """Two off-centre gleams orbit a small bright core."""
    c.save()
    c.rotate(phase*.52)
    for sign, color in ((1, left), (-1, right)):
        x = sign*.11*r
        glow = cairo.RadialGradient(x, 0, 0, x, 0, .64*r)
        for t, alpha in ((0, .94), (.23, .6), (.55, .14), (1, 0)):
            glow.add_color_stop_rgba(t, *rgb(color), alpha)
        c.set_source(glow)
        c.paint()
    c.set_line_width(max(1, r*.019))
    for angle, color in ((0, left), (math.pi, right)):
        c.set_source_rgb(*rgb(color))
        c.arc(0, 0, .32*r, angle, angle+2.35)
        c.stroke()
    c.set_source_rgb(.95,.99,1)
    c.arc(0,0,r*(.067+.012*math.sin(phase*3)),0,math.tau)
    c.fill()
    c.restore()


class Dial:
    """Cache the badge and logo. Interpolate the latest amplitude at display cadence."""

    def __init__(self, size=157, transparent=True, backdrop=None, color_key=None):
        self.size = size
        self.backdrop = backdrop
        self.color_key = color_key
        self.transparent = transparent
        self.surface = cairo.ImageSurface(cairo.FORMAT_ARGB32 if transparent else cairo.FORMAT_RGB24,
                                          size, size)
        self.base = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
        self.pieces = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
        self.separation = 0.0
        self.last = self.style = self._frame = None
        self.gain = self.phase = self.speed = 0.0

    def resume(self, previous):
        """Preserve the playhead if the window was resized during a transition."""
        self.last, self.phase, self.speed = previous.last, previous.phase, previous.speed
        self.gain, self.separation = previous.gain, previous.separation

    def _context(self, surface):
        c = cairo.Context(surface)
        c.scale(self.size/160, self.size/160)
        c.translate(80, 80)
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        c.set_line_join(cairo.LINE_JOIN_ROUND)
        return c

    def _background(self, voice, state, theme):
        name, custom, glow, bg = theme[:4]
        self.bg = bg
        palette = theme[4] if len(theme) > 4 else {}
        accent, blue, _ = HUD_THEMES.get(name, HUD_THEMES['Blu ionico'])
        if name == 'Personalizzato' and isinstance(custom, str) and re.fullmatch(r'#[0-9A-Fa-f]{6}', custom):
            accent, blue = mix('#FFFFFF', custom, .29), custom
        self.left, self.right = accent, mix(blue, accent, .72)
        if accent == CYAN:
            self.left, self.right = ('#57F8D9', '#77ABFF') if voice else ('#72DEFF', '#B4A3FF')
        if palette:
            self.left = palette['voice' if voice else 'left']
            self.right = palette['right']
        mid = palette.get('middle', '#ECFAFF')
        if state in ('error', 'approval'):
            self.left = AMBER if state == 'approval' else RED
            self.right = mix(self.left, '#FF7650', .44)
            mid = mix('#FFFFFF', self.left, .58)
        strength = min(1, max(0, glow/100)) if isinstance(glow, (int, float)) else .55
        c = self._context(self.base)
        c.set_operator(cairo.OPERATOR_SOURCE)
        c.set_source_rgba(0, 0, 0, 0)
        c.paint()
        c.set_operator(cairo.OPERATOR_OVER)
        g = cairo.RadialGradient(0, 0, 0, 0, 0, 79)
        for pos, k in ((0, .28), (.47, .08), (.8, .25), (.98, .04), (1, 0)):
            g.add_color_stop_rgb(pos, *rgb(mix(self.left, bg, k*strength)))
        c.arc(0, 0, 77, 0, math.tau)
        c.set_source(g)
        c.fill()
        _circle(c, 76.5, self.left, .28)
        _circle(c, 72, self.right, .18, .8)
        _circle(c, 45, self.left, .21, .75)
        self.beam = cairo.LinearGradient(-56, -28, 54, 44)
        for pos, color in ((0, self.left), (.55, mix('#FFFFFF', mid, .46)), (1, self.right)):
            self.beam.add_color_stop_rgb(pos, *rgb(color))
        symbol = palette.get('voice_symbol' if voice else 'symbol', palette.get('symbol', 'light'))
        self.has_clover = symbol == 'clover'
        if symbol == 'light':
            spark(c, 56, self.left, self.right)
        if not voice:
            # Four paired light trails echo the four leaves.
            for i in range(4):
                a = math.pi*i/2
                c.arc(0, 0, 66, a+.18, a+1.39)
                c.set_line_width(1)
                c.set_source_rgba(*rgb(self.left if i%2 else self.right), .45)
                c.stroke()
            c.set_source_rgb(*rgb('#18253D'))
            c.arc(0, 59, 12, 0, math.tau)
            c.fill()
            c.set_source_rgb(*rgb(self.left))
            c.set_line_width(1.45)
            c.move_to(-5, 62)
            c.curve_to(-12, 50, 9, 49, 7, 59)
            c.curve_to(6, 63, 2, 65, -2, 63)
            c.line_to(-6, 65)
            c.close_path()
            c.stroke()

    def draw(self, now, mode, state, level, theme, motion='full'):
        voice = mode == 'voice'
        style = (voice, state if state in ('approval', 'error') else 'normal', tuple(theme))
        changed = style != self.style
        if changed:
            self._background(voice, state, theme)
            self.style = style
        dt = min(.075, max(0, now-self.last)) if self.last is not None else .016
        self.last = now
        target = min(1., max(0., level)) if voice and state in ('listening','speaking') else 0
        if motion == 'full':
            speed = .24 if state == 'sleeping' else .74 if state == 'idle' else 1.22
            self.speed += (speed-self.speed) * (1-math.exp(-dt*7))
            self.phase += self.speed*dt
            self.gain += (target-self.gain) * (1-math.exp(-dt*(19 if target > self.gain else 8)))
        else:
            self.gain = target if motion == 'reduced' else 0.
        # Reverse in place on an early wake, without restarting the motion.
        sleep = 1. if voice and state == 'sleeping' else 0.
        if motion == 'full':
            delta = dt/.72
            self.separation += max(-delta, min(delta, sleep-self.separation))
        else:
            self.separation = sleep
        frame = (motion, state, round(self.gain, 2))
        if motion != 'full' and not changed and frame == self._frame:
            return False
        self._frame = frame
        out = cairo.Context(self.surface)
        out.set_operator(cairo.OPERATOR_SOURCE)
        if self.backdrop is not None:
            out.set_source_surface(*self.backdrop)
        elif self.transparent:
            out.set_source_rgba(0, 0, 0, 0)
        else:
            out.set_source_rgb(*rgb(self.color_key or self.bg))
        out.paint()
        out.set_operator(cairo.OPERATOR_OVER)
        split_dial = self.separation and not self.has_clover
        layer = self.pieces if split_dial else self.surface
        c = cairo.Context(layer)
        if split_dial:
            c.set_operator(cairo.OPERATOR_SOURCE)
        c.set_source_surface(self.base, 0, 0)
        c.paint()
        c = self._context(layer)
        phase = self.phase if motion == 'full' else 0
        if voice:
            self._voice(c, phase)
        else:
            self._text(c, phase)
        if self.has_clover:
            living_clover(c, 53, rgb(self.left), rgb(self.right), phase, self.gain, self.separation)
            if self.separation:
                p = self.separation
                ease = p*p*(3-2*p)
                c.translate(0, -14.5*(1-ease))
                self._moon(c, .83*ease)
        elif split_dial:
            self._unfold(self._context(self.surface), phase)
        self.surface.flush()
        return True

    def _unfold(self, c, phase):
        # Split the actual dial into four rigid sectors. The gaps reveal the
        # transparent desktop (or the cached main-window waves) and a crescent.
        p = self.separation
        p = p*p*(3-2*p)
        scale = 1-.34*p
        for i in range(4):
            angle = i*math.pi/2
            direction = angle+math.pi/4
            distance = (23 + 1.1*math.sin(phase*2+i*math.pi))*p
            c.save()
            c.translate(math.cos(direction)*distance, math.sin(direction)*distance)
            c.rotate(p*.25*(1 if i%2 else -1))
            c.scale(scale, scale)
            c.move_to(0, 0)
            c.arc(0, 0, 80, angle, angle+math.pi/2)
            c.close_path()
            c.clip()
            c.translate(-80,-80)
            c.scale(160/self.size,160/self.size)
            c.set_source_surface(self.pieces,0,0)
            c.paint_with_alpha(1-.24*p)
            c.restore()
        self._moon(c, p)

    def _moon(self, c, p):
        c.save()
        c.scale(p, p)
        c.set_source_rgba(*rgb(self.left), .97)
        c.arc(0,0,12, .43, 4.3)
        c.curve_to(-9, 0, 3, 10, 12*math.cos(.43),12*math.sin(.43))
        c.close_path()
        c.fill()
        c.arc(6,-6,1.8,0,math.tau)
        c.fill()
        c.restore()

    def _voice(self, c, t):
        # A continuous envelope, independent of how often the microphone reports.
        level = self.gain
        c.set_source(self.beam)
        c.set_line_width(2)
        for i in range(72):
            a = math.tau*i/72
            k = .50+.30*math.sin(4*a-3*t)+.20*math.cos(7*a+2*t)
            r = 51 + 4*math.sin(3*a+1.8*t)
            length = 2.5+(4+12*level)*k
            if self.has_clover:
                length *= 1-.64*self.separation
            dx, dy = math.cos(a), math.sin(a)
            c.move_to(dx*r, dy*r)
            c.line_to(dx*(r+length), dy*(r+length))
        c.stroke()
        c.set_line_width(2.6)
        for i, amplitude in enumerate((.3,.65,1,.65,.3)):
            x = 5*(i-2)
            h = amplitude*(4+4*level)
            c.move_to(x, 65-h)
            c.line_to(x, 65+h)
        c.stroke()
        for i in range(2):
            c.arc(0, 0, 71, t+i*math.pi, t+i*math.pi+.52+level*.75)
            c.set_line_width(1.6)
            c.stroke()

    def _text(self, c, t):
        for i in range(5):
            c.save()
            c.rotate(t*.46+i*.31)
            c.scale(1, .83+.045*math.sin(t*1.5+i))
            c.arc(0, 0, 60, 0, math.tau)
            c.restore()
            c.set_line_width(.9)
            c.set_source_rgba(*rgb(self.left if i%2 else self.right), .32)
            c.stroke()
        c.set_source(self.beam)
        for i in range(2):
            a = t+i*math.pi
            c.arc(0, 0, 66, a-.67, a)
            c.set_line_width(1.9)
            c.stroke()
            c.arc(66*math.cos(a),66*math.sin(a),2.7,0,math.tau)
            c.fill()
