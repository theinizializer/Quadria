"""Animate the four leaves and the two branching vines in Quadria's own SVG."""
from functools import lru_cache
import math
from pathlib import Path
import re
from xml.etree import ElementTree

from vector_scene import cairo


@lru_cache(maxsize=1)
def _drawing():
    # The source contains four rotated groups and a final "radici" group.
    # Only the absolute M/L/C/Z commands in this drawing are needed.
    root = ElementTree.parse(Path(__file__).with_name('assets') / 'quadrifoglio.svg').getroot()
    def commands(path):
        return [(op, tuple(map(float, coords.split())))
                for op, coords in re.findall(r'([MLCZ])([^MLCZ]*)', path.attrib['d'])]
    def shapes(node, mirror=1):
        for part in node:
            if part.tag.endswith('circle'):
                yield 'O', (mirror*float(part.get('cx', 0)), float(part.get('cy', 0)), float(part.get('r')))
            elif part.tag.endswith('path'):
                for op, points in commands(part):
                    yield op, tuple(v*mirror if i%2 == 0 else v for i, v in enumerate(points))
            else:
                yield from shapes(part, -1 if part.get('transform') == 'scale(-1 1)' else mirror)
    group = root.find('{*}g')
    leaves = [(tuple(shapes(g[:-1])), tuple(shapes(g[-1]))) for g in group[:4]]
    return leaves, [commands(path) for path in group.find("*[@id='radici']")]


def _path(c, commands):
    for op, values in commands:
        if op == 'C':
            c.curve_to(*values)
        elif op == 'M':
            c.move_to(*values)
        elif op == 'L':
            c.line_to(*values)
        elif op == 'O':
            c.new_sub_path()
            c.arc(*values, 0, math.tau)
        else:
            c.close_path()


@lru_cache(maxsize=12)
def _masks(pixels):
    """Reuse antialiased leaf masks across frames, colour changes and displays."""
    resolution = max(72, pixels*2)
    scale = resolution/680
    result = []
    for outline, veins in _drawing()[0]:
        surface = cairo.ImageSurface(cairo.FORMAT_A8, math.ceil(260*scale), math.ceil(390*scale))
        c = cairo.Context(surface)
        c.scale(scale, scale)
        c.translate(130, 360)
        c.set_line_join(cairo.LINE_JOIN_ROUND)
        # In the joined mark each leaf borrows its right edge from the
        # neighbouring leaf. Keep that edge when the leaves drift apart.
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        c.set_line_width(max(9, 1.5*680/pixels))
        c.move_to(0, 0)
        c.curve_to(30, -30, 76, -73, 99, -99)
        c.stroke()
        for lines, thickness in ((outline, 10), (veins, 5)):
            if lines is veins and pixels < 42:
                # A single central vein is legible even on the sidebar.
                if pixels < 32:
                    continue
                lines = lines[:next(i+1 for i,(op,_) in enumerate(lines) if op == 'Z')]
            _path(c, lines)
            extra = max(0, (1.55 if lines is outline else .9)*680/pixels - thickness)
            if extra:
                c.set_line_width(extra)
                c.stroke_preserve()
            c.fill()
        mask = cairo.SurfacePattern(surface)
        mask.set_matrix(cairo.Matrix(scale, 0, 0, scale, 130*scale, 360*scale))
        mask.set_filter(cairo.FILTER_GOOD)
        result.append(mask)
    return result


def _smooth(x):
    x = max(0., min(x, 1.))
    return x*x*(3-2*x)


def _vines(c, pixels, t, level, fold, left, right):
    """Bend each original Bézier control point, keeping the attachment still."""
    reach = 1-_smooth(fold/.72)
    if not reach:
        return
    c.save()
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.set_line_width(max(1, 680/pixels-6))
    for n, branches in enumerate(_drawing()[1]):
        sign = 1 if n == 0 else -1
        def bend(x, y):
            u = max(0., (y-125)/595)
            wave = math.sin(2.4*t - 4.6*u + n*1.7)
            dx = (54+46*level)*wave*u + 19*u*math.sin(1.6*t+n)
            return (sign*95 + (x-sign*95+dx)*reach, 102+(y-102)*reach)
        for cmd, pts in branches:
            if cmd == 'M':
                c.move_to(*bend(*pts))
            elif cmd == 'C':
                c.curve_to(*bend(*pts[:2]), *bend(*pts[2:4]), *bend(*pts[4:]))
            else:
                c.close_path()
        gradient = cairo.LinearGradient(0, 102, 0, 102+620*reach)
        gradient.add_color_stop_rgba(0, *left, reach)
        gradient.add_color_stop_rgba(.75, *right, reach)
        gradient.add_color_stop_rgba(1, *left, .86*reach)
        c.set_source(gradient)
        c.stroke_preserve()
        c.fill()
    c.restore()


def draw(c, span, left, right, t=0., level=0., separation=0.):
    """Draw around the visual centre. Distances below use the signature's SVG units."""
    pixels = max(12, round(math.hypot(*c.user_to_device_distance(span, 0))))
    s = _smooth(separation)
    breath = math.sin(2.4*t)
    scale = span/680 * (1 + (.032*breath + .055*level)*(1-s))
    c.save()
    c.scale(scale, scale)
    c.translate(0, (-186+9*breath)*(1-s))
    c.rotate(.038*math.sin(1.6*t))
    for i, mask in enumerate(_masks(pixels)):
        # Open opposite leaves in pairs with a slight delay. The same progress
        # parameter drives the return, even if a wake interrupts the split.
        p = _smooth((separation-(i%2)*.12)/.88)
        sway = math.sin(2*t+i*math.pi/2)
        c.save()
        c.rotate(i*math.pi/2)
        c.translate(p*9*sway, -p*(191+9*math.sin(2*t+i)))
        c.rotate(.024*sway + p*(.25 if i%2 else -.25))
        c.scale(1-.09*p, 1-.09*p+.022*sway)
        if i == 2:
            c.save()
            c.rotate(math.pi)
            _vines(c, pixels, t, level, separation, left, right)
            c.restore()
        light = cairo.LinearGradient(0, 0, 0, -343)
        light.add_color_stop_rgb(0, .98, 1, 1)
        light.add_color_stop_rgb(.54+.2*sway, *(0.57+v*.43 for v in (left if i%2 else right)))
        light.add_color_stop_rgb(1, *(0.14+v*.86 for v in (right if i%2 else left)))
        c.set_source(light)
        c.mask(mask)
        c.restore()
    c.restore()
