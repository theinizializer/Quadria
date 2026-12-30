"""Transparent, compositor-managed vector core. Communicates only UI state over private pipes."""
import json
import sys
import threading
import time
from PySide6.QtCore import Qt, QTimer, QObject, Signal
from PySide6.QtGui import QPainter, QRegion, QIcon, QImage
from pathlib import Path
from PySide6.QtWidgets import QApplication, QWidget, QMenu
from quadria_graphics import Dial
from ui_language import translate

CORE_SIZE=157


def emit(kind):
    print(json.dumps({'type':kind}),flush=True)


class Inbox(QObject):
    message = Signal(dict)


class CoreWindow(QWidget):
    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setWindowTitle('Quadria Satellite')
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedSize(CORE_SIZE,CORE_SIZE)
        self.setMask(QRegion(0,0,CORE_SIZE,CORE_SIZE,QRegion.Ellipse))
        self.setCursor(Qt.PointingHandCursor)
        self.mode, self.state, self.level = 'text', 'idle', 0.
        self.theme = ('Blu ionico', None, 55, '#0B0E16')
        self.motion = 'full'
        self.language = 'en'
        self.dial = Dial(CORE_SIZE)
        buffer = self.dial.surface
        self.image = QImage(buffer.get_data(), CORE_SIZE, CORE_SIZE, buffer.get_stride(),
                            QImage.Format_ARGB32_Premultiplied)
        self.inbox = Inbox()
        self.inbox.message.connect(self.receive)
        threading.Thread(target=self.read_pipe,daemon=True).start()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.animate)
        emit('ready')

    def read_pipe(self):
        for line in sys.stdin:
            try:
                value=json.loads(line)
                if isinstance(value,dict): self.inbox.message.emit(value)
            except ValueError: pass
        self.inbox.message.emit({'quit':True})

    def receive(self, value):
        if value.get('quit'):
            QApplication.quit();return
        if not value.get('visible', False):
            self.timer.stop()
            self.hide()
            return
        self.mode = value.get('mode', 'text')
        self.theme = tuple(value.get('theme', self.theme))
        self.state = value.get('state', 'idle')
        self.level = float(value.get('level', 0))
        self.motion = value.get('motion', 'full')
        self.language = value.get('language', 'en')
        if not self.isVisible():
            self.animate()
            area = QApplication.primaryScreen().availableGeometry()
            self.move(area.right()-self.width()-24, area.bottom()-self.height()-24)
            self.show()
        if self.motion == 'full':
            if not self.timer.isActive():
                self.timer.start(16)
        else:
            self.timer.stop()
            self.animate()

    def animate(self):
        if self.dial.draw(time.monotonic(), self.mode, self.state, self.level, self.theme, self.motion):
            self.update()

    def mouseReleaseEvent(self,event):
        if event.button()==Qt.LeftButton:
            emit('standby' if self.mode=='voice' else 'compose')
        elif event.button()==Qt.RightButton:
            menu=QMenu(self)
            menu.addAction(translate(self.language,'Apri Quadria'),lambda:emit('open'))
            menu.addAction(translate(self.language,'Zittisci'),lambda:emit('stop'))
            if self.mode=='voice':menu.addAction(translate(self.language,'Dormi / Risveglia'),lambda:emit('standby'))
            menu.exec(event.globalPosition().toPoint())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setCompositionMode(QPainter.CompositionMode_Source)
        painter.drawImage(0, 0, self.image)
        painter.end()


if __name__=='__main__':
    app=QApplication(sys.argv)
    app.setApplicationName('Quadria')
    app.setWindowIcon(QIcon(str(Path(__file__).with_name('assets')/'jarvis-icon-v2.png')))
    app.setDesktopFileName('jarvis')
    window=CoreWindow()
    sys.exit(app.exec())
