"""Scrollable native conversation log with formatted and selectable text."""
import re
import time
import tkinter as tk
from tkinter import font as tkfont
from ambient_ui import FONT, INK, ICE, icon, mix, plate


class WheelScroll:
    """Accumulate wheel input in pixels and keep at most one frame queued."""
    def __init__(self, canvas, motion):
        self.canvas, self.motion = canvas, motion
        self.timer = None
        canvas.bind('<Unmap>', self.cancel, add='+')
        canvas.bind('<Destroy>', self.cancel, add='+')

    def bind_wheel(self, widget):
        for event in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
            widget.bind(event, self.wheel)

    def cancel(self, _=None):
        if self.timer is not None:
            self.canvas.after_cancel(self.timer)
            self.timer = None

    def scrollbar(self, *args):
        self.cancel()
        self.canvas.yview(*args)

    def wheel(self, event):
        number = getattr(event, 'num', None)
        steps = -1 if number == 4 else 1 if number == 5 else -event.delta / 120
        canvas = self.canvas
        first, last = canvas.yview()
        if not steps or last-first >= .99999 or last <= first:
            return 'break'
        height = canvas.winfo_height()
        span = height / (last-first)
        current = first * span
        delta = max(-height, min(height, steps * 96))
        target = current
        if self.timer is not None and (self.target-current)*delta > 0:
            target = self.target
        self.target = min(span-height, max(0, target + delta))
        if self.motion() != 'full' or abs(self.target-current) < 2:
            self.cancel()
            canvas.yview_moveto(self.target / span)
        else:
            self.span, self.start = span, current
            if self.timer is None:
                self.last = time.monotonic()
                self.timer = canvas.after(8, self._step)
            self.started = self.last
        return 'break'

    def _step(self):
        self.timer = None
        self.last = time.monotonic()
        fraction = min(1., (self.last-self.started) / .145)
        position = self.target + (self.start-self.target)*(1-fraction)**3
        if abs(self.target-position) < .5:
            position = self.target
        self.canvas.yview_moveto(position/self.span)
        if position != self.target:
            self.timer = self.canvas.after(15, self._step)


class ChatCanvas(tk.Canvas):
    def __init__(self,parent,**options):
        super().__init__(parent,bg=options.get('bg','#0E1117'),highlightthickness=0,
                         height=280,width=300,takefocus=True,cursor='xterm')
        self.body_font = options.get('font', (FONT, -17))
        self.accent = ICE
        self._brand = icon(self, 'brand', ICE, 20, 0)
        self._bubbles = []
        self.styles={};self.chunks=[];self.fonts={};self._scheduled=None;self._state='normal'
        self.bind('<Configure>',self._resize)
        self.scroll = WheelScroll(self, options.get('motion', lambda: 'full'))
        self.scroll.bind_wheel(self)
        self._resize_after = self._last_size = None
        self._widths = {}
        self.bind('<Control-c>',lambda _:self.copy())
        self.bind('<Control-a>',lambda _:self._select_all())
        self.bind('<Button-1>',self._select)
        self.bind('<B1-Motion>',self._drag)
        menu=self.menu=tk.Menu(self,tearoff=False)
        menu.add_command(label='Copia selezione',command=self.copy)
        menu.add_command(label='Copia conversazione',command=lambda:self.copy(all_text=True))
        self.bind('<Button-3>',lambda e:menu.tk_popup(e.x_root,e.y_root))
        self.translate_menu()

    def translate_menu(self):
        tr = getattr(self._root(), 'ui', lambda key: key)
        for i, label in enumerate(('Copia selezione', 'Copia conversazione')):
            self.menu.entryconfigure(i, label=tr(label))

    def configure(self,cnf=None,**kwargs):
        state_changed='state' in kwargs
        if 'state' in kwargs:self._state=kwargs.pop('state')
        result = None if state_changed and not kwargs and cnf is None else super().configure(cnf,**kwargs)
        if state_changed and self._state=='disabled':self._schedule()
        return result
    config=configure

    def get(self,first='1.0',last='end'):
        return ''.join(text for text,_ in self.chunks)

    def insert(self,index,text,tags=()):
        self.chunks.append((str(text),(tags,) if isinstance(tags,str) else tuple(tags)))

    def delete(self,first,last=None):
        if first in ('1.0',0):
            self.chunks.clear()
            self._widths.clear()
            self._schedule()
        else:super().delete(first)

    def tag_configure(self,name,**options):
        self.styles.setdefault(name,{}).update(options)
    tag_config=tag_configure

    def _schedule(self):
        if self._resize_after is not None:
            self.after_cancel(self._resize_after)
            self._resize_after = None
        if self._scheduled is None:self._scheduled=self.after_idle(self._render)

    def _font(self,tags):
        spec=self.body_font
        for tag in tags:spec=self.styles.get(tag,{}).get('font',spec)
        key=str(spec)
        if key not in self.fonts:
            font = self.fonts[key] = tkfont.Font(self, font=spec)
            font.linespace = font.metrics('linespace')
            font.ascent = font.metrics('ascent')
        return self.fonts[key]

    def _measure(self, font, word):
        key = (str(font), word)
        if key not in self._widths:
            if len(self._widths) >= 4096:
                self._widths.clear()
            self._widths[key] = font.measure(word)
        return self._widths[key]

    def _resize(self,event=None):
        if self._resize_after is not None:
            self.after_cancel(self._resize_after)
            self._resize_after = None
        if self._last_size == (self.winfo_width(), self.winfo_height()):
            return
        self._follow_tail = getattr(self, '_follow_tail', False) or self.yview()[1] >= .999
        if self._scheduled is None and self._last_size and len(self.chunks)>2:
            self._resize_after = self.after(38, self._schedule)
            return
        self._schedule()

    def see(self,index):
        self.scroll.cancel()
        # A restored conversation inserts many messages in one Tk turn.
        # Render the final layout once, after its real width is available.
        if self._scheduled is None:
            self.yview_moveto(1)
        else:
            self._follow_tail = True

    def _draw_runs(self,runs,left,right,y,user=False):
        lines=[];line=[];used=0;available=right-left
        for text,tags in runs:
            font=self._font(tags)
            color=INK
            for tag in tags:color=self.styles.get(tag,{}).get('foreground',color)
            for word in re.findall(r'\n|[^\S\n]+|[^\s]+',text):
                if word=='\n':lines.append(line);line=[];used=0;continue
                width=self._measure(font, word)
                if used+width>available and line:lines.append(line);line=[];used=0
                # Bound long unbroken paths/URLs as well as ordinary words.
                while width>available:
                    size=max(1,int(len(word)*available/max(1,width)))
                    part,word=word[:size],word[size:]
                    lines.append([(part,tags,font,color,font.measure(part))]);width=font.measure(word)
                if word:line.append((word,tags,font,color,width));used+=width
        if line:lines.append(line)
        while lines and not lines[-1]:lines.pop()
        # Place an entire right-hand bubble first, then draw its lines left-aligned.
        widths = [sum(part[4] for part in line) for line in lines]
        heights = [max((p[2].linespace for p in line), default=12)+4 for line in lines]
        if user and lines:
            width = max(widths) + 32
            height = sum(heights) + 18
            color = mix(self.accent, self.cget('bg'), .13)
            bubble = plate(self, width, height, color, color, 16) if height < 1800 else None
            if bubble:
                self._bubbles.append(bubble)
                self.create_image(right+16, y, image=bubble, anchor='ne', tags='render')
            else:
                self.create_rectangle(right+16-width, y, right+16, y+height, outline='', fill=color, tags='render')
            y += 9
            left = right - max(widths)
        for line, height in zip(lines, heights):
            ascent=max((p[2].ascent for p in line), default=14)
            x=left
            # Keep each run selectable, including spaces between adjacent words.
            runs=[]
            for word,tags,font,color,width in line:
                if runs and runs[-1][1] == tags:
                    runs[-1][0] += word
                    runs[-1][4] += width
                else:
                    runs.append([word,tags,font,color,width])
            for word,tags,font,color,width in runs:
                background=next((self.styles[t]['background'] for t in reversed(tags) if 'background' in self.styles.get(t,{})),None)
                if background:
                    self.create_rectangle(x, y+1, x+width, y+height-2, fill=background, outline='', tags='render')
                self.create_text(x,y+ascent-font.ascent,text=word,font=font,fill=color,anchor='nw',tags=('render','copytext'))
                x+=width
            y+=height
        return y + (9 if user else 0)

    def _render(self):
        self._scheduled=None
        self._last_size = self.winfo_width(), self.winfo_height()
        self.scroll.cancel()
        super().delete('render')
        self._bubbles.clear()
        width=max(240,self.winfo_width());margin=max(20,(width-760)//2)
        blocks=[]
        for text,tags in self.chunks:
            if any(t in tags for t in ('assistant_name','user_name','welcome','welcome_hint')):
                blocks.append({'kind':tags[0],'label':text.strip(),'runs':[]})
            elif blocks:blocks[-1]['runs'].append((text,tags))
        compact = self.winfo_height() < 290
        if blocks and all(b['kind'].startswith('welcome') for b in blocks):
            height = sum(self._font((b['kind'],)).metrics('linespace') for b in blocks) + 10
            y = max(4, (self.winfo_height() - height) // 2)
        else:
            y = 0 if compact else 6
        for block in blocks:
            kind=block['kind'];user=kind=='user_name'
            if kind.startswith('welcome'):
                item=self.create_text(width/2,y,text=block['label'],font=self._font((kind,)),fill=self.styles.get(kind,{}).get('foreground','#ECF1F7'),anchor='n',justify='center',width=width-50,tags=('render','copytext'))
                y=self.bbox(item)[3]+(10 if kind == 'welcome' else 0);continue
            y += 5 if compact else 9
            if not user:
                branded = self._brand and block['label'].casefold() in ('quadria', 'jarvis')
                if branded:
                    self.create_image(margin, y+10, image=self._brand, anchor='w', tags='render')
                self.create_text(margin+(28 if branded else 0),y+10,text=block['label'],font=self._font((kind,)),
                                 fill=self.styles[kind]['foreground'],anchor='w',tags=('render','copytext'))
                y += 26 if compact else 30
            # Strip only the separator inserted after the message, preserving internal newlines.
            runs=block['runs'][:]
            while runs and not runs[-1][0].strip():runs.pop()
            if runs:runs[-1]=(runs[-1][0].rstrip(),runs[-1][1])
            right = width-margin-(16 if user else 0)
            left = margin+int((width-2*margin)*.16) if user else margin
            y=self._draw_runs(runs,left,right,y,user)+(7 if compact else 14)
        self.configure(scrollregion=(0,0,width,max(y+(4 if compact else 15),self.winfo_height())))
        if getattr(self, '_follow_tail', False):
            self.yview_moveto(1)
            self._follow_tail = False

    def _select_all(self):
        self._all_selected=True;return 'break'

    def _select(self,event):
        self.focus_set();self._all_selected=False
        self.select_clear();self._selection_item=None
        items=self.find_overlapping(self.canvasx(event.x),self.canvasy(event.y),self.canvasx(event.x),self.canvasy(event.y))
        for item in reversed(items):
            if 'copytext' in self.gettags(item):
                self._selection_item=item;self.select_from(item,'@%s,%s'%(self.canvasx(event.x),self.canvasy(event.y)));break

    def _drag(self,event):
        item=getattr(self,'_selection_item',None)
        if item:self.select_to(item,'@%s,%s'%(self.canvasx(event.x),self.canvasy(event.y)))

    def copy(self,all_text=False):
        item=self.select_item()
        if item and not all_text and not getattr(self,'_all_selected',False):
            text=self.itemcget(item,'text')[self.index(item,'sel.first'):self.index(item,'sel.last')+1]
        else:text=self.get()
        self.clipboard_clear();self.clipboard_append(text)
        return 'break'
