"""One palette for the main window, quick chat and both floating controls."""
from __future__ import annotations
import re
from jarvis_hud import HUD_THEMES, mix

ROLES = {
    'left': 'Luce sinistra', 'middle': 'Nucleo', 'right': 'Luce destra', 'voice': 'Voce',
    'accent': 'Comandi', 'background': 'Sfondo', 'panel': 'Pannelli', 'sidebar': 'Barra laterale',
}
DARK = {'background', 'panel', 'sidebar'}
CENTERS = {'light': 'Scintilla', 'clover': 'Quadrifoglio', 'empty': 'Vuoto'}
PRESETS = {name: dict(zip(ROLES, row.split(), strict=True)) for name, row in {
    'Blu ionico':  '#54E4FF #5276FF #B093FF #57F8D9 #68DBFF #0B0E16 #151A26 #10141F',
    'Medievale':   '#FFCD77 #B34824 #FF6849 #F8B250 #F1C06F #150F0D #2A1D18 #1D1613',
    'Cyberpunk':   '#00F9DD #5D40FF #FF33AC #FCFF54 #58F7DC #08091A #1A1734 #100D26',
    'Vittoriano':  '#75E4B8 #238879 #EFC691 #97E2C3 #E5BE8A #0B1819 #192E2C #112320',
    'Gotico':      '#FC416B #92207F #AC79FF #F06FAB #E7A8F5 #100B17 #251628 #1A101F',
    'Minimalista': '#E3E6EB #788491 #B4BCCA #D2DAE3 #E0E5EB #111214 #202225 #18191B',
}.items()}


def valid_hex(value):
    return isinstance(value, str) and re.fullmatch(r'#[\da-fA-F]{6}', value, re.ASCII) is not None


def normalize(role, value):
    """Keep enough contrast with the existing light type and dark button labels."""
    if not valid_hex(value):
        return PRESETS['Blu ionico'][role]
    channels = [int(value[i:i+2],16) for i in (1,3,5)]
    peak = max(channels)
    if role in DARK and peak > 82:
        return '#%02X%02X%02X' % tuple(round(ch*82/peak) for ch in channels)
    if role == 'accent':
        def readable(color):
            vals = [int(color[i:i+2],16)/255 for i in (1,3,5)]
            return sum(w*(v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4)
                       for v,w in zip(vals,(.2126,.7152,.0722))) >= .36
        for i in range(21):
            candidate = mix('#FFFFFF', value, i/20)
            if readable(candidate):
                return candidate
    return value.upper()


def colors_for(config):
    name = config.get('hud_theme', 'Blu ionico')
    if not isinstance(name, str):
        name = 'Blu ionico'
    colors = PRESETS.get(name, PRESETS['Blu ionico']).copy()
    if name not in PRESETS:
        if name == 'Personalizzato' and valid_hex(config.get('hud_color')):
            left = config['hud_color']
            right = mix('#FFFFFF', left, .39)
        else:
            left, right, _ = HUD_THEMES.get(name, HUD_THEMES['Blu ionico'])
        colors.update(accent=normalize('accent', left), left=left, middle=right,
                      right=mix(left, right, .48), voice=left)
    if name == 'Blu ionico' or name not in PRESETS:
        bg = normalize('background', config.get('ui_background'))
        if bg != colors['background']:
            colors.update(background=bg, panel=mix('#839DB8', bg, .09), sidebar=mix('#839DB8', bg, .14))
    custom = config.get('ui_palette')
    if isinstance(custom, dict) and config.get('palette_source') == name:
        for role in ROLES:
            if valid_hex(custom.get(role)):
                colors[role] = normalize(role, custom[role])
    return colors


def theme_for(config):
    name = config.get('hud_theme', 'Blu ionico')
    palette = colors_for(config)
    center = config.get('core_center', 'light')
    palette['symbol'] = center if isinstance(center, str) and center in CENTERS else 'light'
    voice = config.get('voice_center', 'clover')
    palette['voice_symbol'] = voice if isinstance(voice, str) and voice in CENTERS else 'clover'
    return (name if isinstance(name, str) else 'Blu ionico', palette['accent'],
            config.get('hud_glow', 55), palette['background'], palette)
