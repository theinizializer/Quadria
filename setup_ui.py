"""Installer-only account form, shared by Linux and the portable Windows setup."""
from __future__ import annotations

import getpass
import os
from pathlib import Path
import sys
import warnings

from installation import InvalidInstallation, SetupCancelled, owner_record

# Keep setup independent from Settings, service credentials and the main application.
LANGUAGES = ('English', 'Italiano', 'Português')
TEXT = {
    'title': ('Set up Quadria', 'Installa Quadria', 'Instalar o Quadria'),
    'account': ('Create the administrator', 'Crea l’amministratore', 'Criar o administrador'),
    'intro': ('This account manages Quadria on this computer. You can add guests after signing in.',
              'Questo account gestirà Quadria su questo computer. Potrai aggiungere ospiti dopo l’accesso.',
              'Esta conta gere o Quadria neste computador. Pode adicionar convidados após iniciar sessão.'),
    'label': ('Administrator name', 'Nome amministratore', 'Nome do administrador'),
    'password': ('Password', 'Password', 'Palavra-passe'),
    'repeat': ('Confirm password', 'Conferma password', 'Confirmar palavra-passe'),
    'note': ('At least 6 characters. Use a long, unique passphrase.',
             'Almeno 6 caratteri. Scegli una frase lunga e unica.',
             'Pelo menos 6 caracteres. Use uma frase longa e única.'),
    'name': ('Enter a name.', 'Inserisci un nome.', 'Introduza um nome.'),
    'short': ('Use at least 6 characters, not just spaces.', 'Usa almeno 6 caratteri ed evita una password di soli spazi.',
              'Use pelo menos 6 caracteres e evite usar apenas espaços.'),
    'mismatch': ('Passwords do not match. Try again.', 'Le password non coincidono. Riprova.',
                 'As palavras-passe não coincidem. Tente novamente.'),
    'cancel': ('Cancel', 'Annulla', 'Cancelar'),
    'next': ('Continue installation', 'Continua installazione', 'Continuar instalação'),
    'done': ('Installation complete. Open Quadria and sign in with your password.',
             'Installazione completata. Apri Quadria e accedi con la tua password.',
             'Instalação concluída. Abra o Quadria e inicie sessão com a sua palavra-passe.'),
    'blocked': ('Setup required. Run {installer} to finish installing Quadria.',
                'Installazione incompleta. Esegui {installer} per completare la configurazione di Quadria.',
                'Instalação incompleta. Execute {installer} para concluir a configuração do Quadria.'),
    'invalid': ('The account files are missing or invalid. Restore the original installation and user files.',
                'Dati di accesso mancanti o non validi. Ripristina il registro e la conferma di installazione originali.',
                'Dados de acesso em falta ou inválidos. Restaure o registo de contas e a confirmação de instalação originais.'),
    'busy': ('Installation in progress. Try again when it finishes.',
             'Installazione in corso. Riprova al termine.', 'Instalação em curso. Tente novamente no final.'),
}


def language():
    import locale
    try:
        lang = (locale.getlocale()[0] or '').lower()[:2]
    except (ValueError, TypeError):
        lang = ''
    return {'it': 1, 'pt': 2}.get(lang, 0)


def announce_blocked(error, *, text=False, busy=False):
    key = 'busy' if busy else 'invalid' if isinstance(error, InvalidInstallation) else 'blocked'
    message = TEXT[key][language()].format(installer='Installa.cmd' if os.name == 'nt' else './install.sh')
    if not text:
        try:
            from tkinter import messagebox, TclError
        except ImportError:
            pass
        else:
            try:
                messagebox.showerror('Quadria', message)
                return
            except (TclError, RuntimeError):
                pass
    print(message, file=sys.stderr)


def terminal_owner():
    lang = language()
    if not sys.stdin or not sys.stdin.isatty():
        raise SetupCancelled('Usa un terminale interattivo per creare l’amministratore.')
    print('\nQuadria  ·  ' + TEXT['account'][lang])
    print(TEXT['note'][lang])
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', getpass.GetPassWarning)
            while True:
                name = input(TEXT['label'][lang] + ' > ')
                first = getpass.getpass(TEXT['password'][lang] + ' > ')
                second = getpass.getpass(TEXT['repeat'][lang] + ' > ')
                try:
                    return owner_record(name, first, second)
                except ValueError as exc:
                    print(TEXT[str(exc)][lang], file=sys.stderr)
    except (KeyboardInterrupt, EOFError, getpass.GetPassWarning) as exc:
        raise SetupCancelled('Configurazione annullata. Serve un terminale con inserimento protetto.') from exc


class SetupForm:
    def __init__(self, root):
        import tkinter as tk
        from tkinter import ttk
        self.root, self.record, self.lang = root, None, 0
        bg, ink, muted, accent = '#0b111c', '#edf5ff', '#adc1db', '#80e7d0'
        font = 'Segoe UI' if os.name == 'nt' else 'DejaVu Sans'
        root.configure(bg=bg)
        root.resizable(False, False)
        root.protocol('WM_DELETE_WINDOW', self.cancel)
        root.bind('<Escape>', self.cancel)
        root.bind('<Return>', self.submit)
        frame = tk.Frame(root, bg=bg, padx=32, pady=25)
        frame.pack(fill='both', expand=True)
        self.labels = {}
        top = tk.Frame(frame, bg=bg)
        top.pack(fill='x', pady=(0, 20))
        icon = Path(__file__).parent / 'assets/icons/jarvis-48.png'
        if icon.is_file():
            self.icon = tk.PhotoImage(file=str(icon))
            root.iconphoto(True, self.icon)
            tk.Label(top, image=self.icon, bg=bg).pack(side='left', padx=(0, 10))
        tk.Label(top, text='Quadria', font=(font, -22, 'bold'), fg=ink, bg=bg).pack(side='left')
        style = ttk.Style(root)
        style.theme_use('clam')
        style.configure('TCombobox', padding=5, bordercolor='#324862', arrowcolor=accent,
                        background='#172539', lightcolor='#172539', darkcolor='#172539')
        style.map('TCombobox', fieldbackground=[('readonly', '#172539')],
                  foreground=[('readonly', ink)], selectbackground=[('readonly', '#172539')],
                  selectforeground=[('readonly', ink)])
        self.picker = ttk.Combobox(top, state='readonly', values=LANGUAGES, width=12, font=(font, -14))
        self.picker.current(self.lang)
        self.picker.pack(side='right', pady=8)
        self.picker.bind('<<ComboboxSelected>>', self.translate)

        def label(key, size, color, weight='normal', pady=(0, 0)):
            widget = tk.Label(frame, bg=bg, fg=color, justify='left', anchor='w',
                              font=(font, -size, weight), wraplength=434)
            widget.pack(fill='x', pady=pady)
            self.labels[key] = widget

        label('account', 25, ink, 'bold')
        label('intro', 14, muted, pady=(6, 4))
        self.inputs = []
        for field in ('label', 'password', 'repeat'):
            label(field, 14, ink, 'bold', (13, 5))
            border = tk.Frame(frame, bg='#172539', highlightthickness=1,
                              highlightbackground='#324862', highlightcolor=accent)
            border.pack(fill='x')
            entry = tk.Entry(border, font=(font, -16), width=40, relief='flat', bd=0, highlightthickness=0, bg='#172539',
                             fg=ink, insertbackground=ink, show='' if field == 'label' else '●',
                             exportselection=False)
            entry.pack(fill='x', padx=11, pady=9)
            entry.bind('<FocusIn>', lambda event, b=border: b.configure(highlightbackground=accent))
            entry.bind('<FocusOut>', lambda event, b=border: b.configure(highlightbackground='#324862'))
            self.inputs.append(entry)
            if field == 'password':
                label('note', 13, muted, pady=(5, 0))
        self.error = tk.Label(frame, bg=bg, fg='#ffbc91', font=(font, -13), anchor='w', wraplength=434)
        self.error.pack(fill='x', pady=(8, 12))
        actions = tk.Frame(frame, bg=bg)
        actions.pack(fill='x')
        for key, command, side in [('cancel', self.cancel, 'left'), ('next', self.submit, 'right')]:
            primary = key == 'next'
            button = tk.Button(actions, command=command, highlightthickness=0, font=(font, -14, 'bold'), relief='flat',
                               padx=16, pady=9, bd=0, cursor='hand2', bg=accent if primary else '#1b2b40',
                               fg=bg if primary else ink, activebackground='#93d7fa', activeforeground=bg)
            button.pack(side=side)
            self.labels[key] = button
        self.translate()
        root.update_idletasks()
        root.geometry('+%d+%d' % (max(0,(root.winfo_screenwidth()-root.winfo_reqwidth())//2),
                                    max(0,(root.winfo_screenheight()-root.winfo_reqheight())//2)))
        self.inputs[0].focus_set()

    def translate(self, event=None):
        self.lang = self.picker.current()
        self.root.title(TEXT['title'][self.lang])
        self.error.config(text='')
        for key, widget in self.labels.items():
            widget.config(text=TEXT[key][self.lang])

    def submit(self, event=None):
        try:
            self.record = owner_record(*(field.get() for field in self.inputs))
        except ValueError as exc:
            code = str(exc)
            self.error.config(text=TEXT[code][self.lang])
            index = {'name': 0, 'short': 1, 'mismatch': 2}[code]
            for field in self.inputs[max(index, 1):]:
                field.delete(0, 'end')
            self.inputs[index].focus_set()
            return 'break'
        self.root.destroy()
        return 'break'

    def cancel(self, event=None):
        self.root.destroy()
        return 'break'


def prompt_owner(*, terminal=False):
    if terminal or (os.name != 'nt' and not os.environ.get('DISPLAY')):
        return terminal_owner()
    import tkinter as tk
    try:
        root = tk.Tk()
    except tk.TclError:
        if os.name == 'nt':
            raise
        return terminal_owner()
    form = SetupForm(root)
    root.mainloop()
    if form.record is None:
        raise SetupCancelled(TEXT['cancel'][form.lang])
    return form.record
