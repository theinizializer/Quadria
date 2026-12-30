"""Wake aliases recovered from v9, shared by voice entry points without loading audio models."""
import re
import unicodedata

_WAKE_VARIANTS = {
    'quadria', 'quàdria', 'quadrìa', 'quadría', 'kwadria', 'cuadria',
    'heyquadria', 'ehiquadria', 'eiquadria', 'quadriah',
    'jarvis', 'jarvi', 'jarvs', 'jarbi', 'jarwis', 'javis', 'jarves', 'jarfis',
    'zarvis', 'garvis', 'harvis', 'giorvis', 'giorvi', 'giervi', 'giorviz',
    'jervis', 'jervi', 'yervis', 'gervis', 'gervi', 'djarvis', 'djarvi',
    # v9's complete explicit alias list, plus the truncated "jarv" heard by STT.
    'jarviz', 'jarvin', 'jarvix', 'giarvis', 'yarvis', 'sarvis', 'parvis',
    'carvis', 'arvis', 'jerbi', 'gerbi', 'jarvid', 'iarviss', 'iarviz',
    'giarviz', 'heyjarvis', 'eijarvis', 'jarv',
}
_RE_WAKE = re.compile(r'\b(?:' + '|'.join(sorted(_WAKE_VARIANTS, key=len, reverse=True)) + r'|(?:jar|gar|ger|gio|gie|jer|yer|djar)[a-z]{1,5})\b', re.I)
_RE_SLEEP = re.compile(r'\b(dormi|sleep|dors|schlaf)\b', re.I)
_GREETING = {'hey', 'ehi', 'hei', 'ei', 'hi', 'ciao', 'salut', 'ok', 'okay', 'hallo', 'bonjour', 'salve'}
_SLEEP_COMMANDS = {'dormi', 'vai a dormire', 'mettiti in standby', 'vai in standby',
                   'standby', 'sleep', 'go to sleep', 'dors', 'schlaf', 'dormir',
                   'vai dormir', 'va dormir', 'vai para a cama', 'entra em espera',
                   'modo de espera', 'ficar em espera', 'entra em standby', 'repousar',
                   'duerme', 'a dormir', 'geh schlafen', 'ga slapen',
                   'спи', 'засыпай', 'заспивай', 'schlof'}
_GREETING.update({'oi', 'ola', 'alo', 'acorda', 'acorde', 'hola', 'oye',
                  'bonjour', 'moin', 'hoi', 'привет', 'эй', 'хей', 'здравей', 'moien'})

SPEECH_LANGUAGES = {'': 'Come le risposte', 'it': 'Italiano', 'en': 'English',
                    'pt': 'Português', 'fr': 'Français', 'de': 'Deutsch', 'es': 'Español',
                    'nl': 'Nederlands', 'ru': 'Русский', 'bg': 'Български', 'lb': 'Lëtzebuergesch'}


def speech_language(config):
    lang = config.get('voice_language')
    return lang if isinstance(lang, str) and lang and lang in SPEECH_LANGUAGES else config.get('lang', 'it')


def _lev(a, b):
    previous = list(range(len(b)+1))
    for row, char in enumerate(a, 1):
        current = [row]
        for col, other in enumerate(b, 1):
            current.append(min(current[-1]+1, previous[col]+1, previous[col-1]+(char != other)))
        previous = current
    return previous[-1]


def _wake_token(token):
    return token in _WAKE_VARIANTS or (4 <= len(token) <= 8 and _lev(token, 'jarvis') <= 2)


def is_wake_word(text, extra=''):
    return _wake_prefix(text, extra)[0] or any(_wake_token(token) for token in re.findall(r'[^\W\d_]+', text.casefold()))


def is_sleep_word(text):
    return bool(_RE_SLEEP.search(text))


def strip_wake_word(text, extra=''):
    wake, remainder = _wake_prefix(text, extra)
    if wake:
        return remainder
    return re.sub(r'^[,\s!]+', '', _RE_WAKE.sub('', text).strip()).strip()


_WORD = re.compile(r'[^\W_]+')


def _fold(word):
    return ''.join(ch for ch in unicodedata.normalize('NFD', word.casefold())
                   if not unicodedata.combining(ch))


def validate_wake_word(text):
    """Only store a short spoken phrase. An empty field removes the alias."""
    value = unicodedata.normalize('NFC', ' '.join(text.split()))
    if not value:
        return ''
    words = _WORD.findall(value)
    phrase = ' '.join(_fold(w) for w in words)
    if (len(value) > 48 or not 1 <= len(words) <= 5 or not any(c.isalpha() for c in value)
            or phrase in _GREETING or phrase in _SLEEP_COMMANDS
            or not re.fullmatch(r"[^\W_]+(?:[ ’'\-]+[^\W_]+)*", value)):
        raise ValueError('Scegli un richiamo da 1 a 5 parole, massimo 48 caratteri. Evita saluti e comandi di standby.')
    return value


def _quadria_variant(token):
    # "Quadri" is also an Italian noun. Allow fuzzy names only after
    # a greeting, never in the middle of an ordinary sentence.
    token = re.sub(r'^(?:kw|qw|cu|ku|co)', 'qu', token)
    return token in {'quadri', 'quadry', 'quadrja', 'quatria'} or (
        6 <= len(token) <= 8 and token.startswith('qua') and _lev(token, 'quadria') <= 1)


def _wake_prefix(text, extra=''):
    # Use original offsets so that the command retains its spelling and case.
    matches = list(_WORD.finditer(text))[:6]
    if not matches:
        return False, text
    words = [_fold(m.group()) for m in matches]
    index = int(words[0] in _GREETING)
    # Italian speech recognition can split "ehi" into "e i". Require
    # a pause or the start of a question for the ambiguous plural noun.
    if words[:3] == ['e', 'i', 'quadri']:
        tail = text[matches[2].end():]
        if len(words) == 3 or tail.startswith((',', '!', '.')) or words[3] in {'che', 'come', 'puoi', 'dove', 'quanto'}:
            return True, tail.lstrip(' ,.!?:;–—-')
    if extra:
        custom = [_fold(w) for w in _WORD.findall(extra)]
        for start in (0, index):
            if custom and words[start:start+len(custom)] == custom:
                return True, text[matches[start+len(custom)-1].end():].lstrip(' ,.!?:;–—-')
    if index < len(words):
        token = words[index]
        end = index
        if index and len(words)>2 and token in {'qua', 'quad', 'kwa', 'cuad'} and words[2] in {'ria','dria','dri','ri'}:
            token += words[2]
            end += 1
        if (_wake_token(token) or (index and _quadria_variant(token))
                or token in {'heyquadri', 'ehiquadri', 'eiquadri'}):
            return True, text[matches[end].end():].lstrip(' ,.!?:;–—-')
    return False, text


def wake_hints(extra):
    """Bias the local recognizer only while waiting for a verified speaker."""
    try:
        phrase = validate_wake_word(extra) if isinstance(extra, str) else ''
    except ValueError:
        phrase = ''
    # Give the chosen pronunciation priority over the built-in names.
    return ', '.join(filter(None, (phrase, 'Quadria', 'Quadri', 'Jarvis')))


class VoiceDialogue:
    def __init__(self, extra=''):
        self.sleeping = False
        try:
            self.extra = validate_wake_word(extra) if isinstance(extra, str) else ''
        except ValueError:
            self.extra = ''

    def route(self, text):
        text = unicodedata.normalize('NFC', text.strip())
        wake, command = _wake_prefix(text, self.extra)
        normalized = ' '.join(_fold(w) for w in _WORD.findall(command))
        if normalized in _SLEEP_COMMANDS and (wake or not self.sleeping):
            self.sleeping = True
            return {'action': 'sleep', 'text': ''}
        if self.sleeping and not wake:
            return {'action': 'ignored', 'text': ''}
        if wake:
            self.sleeping = False
            return {'action': 'wake', 'text': command}
        return {'action': 'command', 'text': text}
