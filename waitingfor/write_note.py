"""Editable, keyboard-first commission note. One outstanding local OCR request."""
from time import monotonic
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QCursor, QPainter
from PySide6.QtWidgets import (QApplication,QWidget,QLineEdit,QPushButton,QLabel)
from .commission import DURATION,PAGE_W,PAGE_H,paper,performance
from .reply_watch import normalize_name
from .mail_icons import ActionButton,field_mark,glyph


class Note(QWidget):
    submit=Signal(str,str)
    scan=Signal()
    dismissed=Signal()

    def __init__(self,pet):
        super().__init__(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle('等回音 · 写信')
        self.pet=pet
        self.timer=QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.mode='closed'
        self.busy=False
        self.with_fox=False
        self.candidate=''
        self.caption=''
        self.sheet=QWidget(self)
        self.sheet.setFixedSize(PAGE_W,PAGE_H)
        self.sheet.setStyleSheet("""
            QWidget {font: 14px 'Microsoft YaHei UI'; color:#683837;}
            QLabel {background:transparent;}
            QLineEdit {border:none; background:transparent; color:#452628;
                       selection-background-color:#ad4844; selection-color:white; font-size:17px;}
            QLineEdit:focus {border-bottom:2px solid #b44c46;}
            QPushButton {border:1px solid #d5ac85; border-radius:7px; background:#fff9ed;
                         font-size:13px; color:#873733;}
            QPushButton:hover {background:#ffeacb;}
            QPushButton#send {background:#ab3b39; color:white; border:none; font-weight:600;}
            QPushButton#send:hover {background:#902b30;}
            QPushButton:disabled {color:#a18074; background:#f4e5d4;}
            QPushButton#close {background:transparent; border:none; font-size:20px;}
            QPushButton#choice {font-weight:600;}
            QPushButton:focus, QPushButton#send:focus, QPushButton#close:focus {border:2px solid #d99046;}
        """)
        self.who=QLineEdit(self.sheet)
        self.what=QLineEdit(self.sheet)
        for edit,y,caption,limit in ((self.who,64,'等谁',96),(self.what,116,'备注',256)):
            label=field_mark("person" if edit is self.who else "note",caption,edit)
            label.setGeometry(22,y,34,44)
            edit.setGeometry(63,y,304,47)
            edit.setAccessibleName(caption)
            edit.setMaxLength(limit)
            edit.returnPressed.connect(self.send)
        self.who.textEdited.connect(self.edited)
        self.hint=QLabel(self.sheet)
        self.hint.setTextFormat(Qt.PlainText)
        self.hint.setGeometry(26,168,345,38)
        self.hint.setStyleSheet('color:#8b5441;font-size:13px;')
        self.hint.setWordWrap(True)
        self.choice=QPushButton(self.sheet)
        self.choice.setObjectName('choice')
        self.choice.setIcon(glyph('again'))
        self.choice.setGeometry(24,170,346,33)
        self.choice.clicked.connect(self.adopt)
        self.shot=ActionButton("scan","截图识字","shot",40,self.sheet)
        self.scan_tip="截图识字"
        self.scan_reset=QTimer(self)
        self.scan_reset.setSingleShot(True)
        self.scan_reset.timeout.connect(self.reset_scan_icon)
        self.shot.setFixedWidth(52)
        self.shot.move(24,211)
        self.shot.clicked.connect(lambda: self.scan.emit())
        self.save=ActionButton("plane","开始等待","send",40,self.sheet)
        self.save.setToolTip('开始等待   Enter')
        self.save.setFixedWidth(68)
        self.save.move(302,211)
        self.save.clicked.connect(self.send)
        cross=ActionButton("close","取消写信","close",34,self.sheet)
        cross.move(340,15)
        cross.setToolTip('取消写信  Esc')
        cross.clicked.connect(self.hide)
        self.setTabOrder(self.who,self.what)
        self.setTabOrder(self.what,self.shot)
        self.setTabOrder(self.shot,self.save)

    def message(self,value):
        self.choice.hide()
        self.hint.setText(value)
        self.hint.show()

    def edited(self):
        self.candidate=''
        self.message('')
        if not self.busy:
            self.reset_scan_icon()

    def reset_scan_icon(self):
        self.scan_reset.stop()
        self.shot.symbol("scan","截图识字",self.scan_tip)

    def confirm_scan(self):
        self.message('')
        self.shot.symbol("check","已识别，再次截图识字",self.scan_tip)
        self.scan_reset.start(1050)

    def adopt(self):
        if self.candidate:
            self.who.setText(self.candidate)
            self.edited()
            self.confirm_scan()
            self.who.setFocus()

    def focus_name(self):
        self.raise_()
        self.activateWindow()
        self.who.setFocus(Qt.ShortcutFocusReason)

    def begin(self,shortcut):
        self.mode='edit'
        self.origin=monotonic()
        self.candidate=''
        self.scan_tip='截图识字   '+shortcut
        self.shot.symbol("scan","截图识字",self.scan_tip)
        self.save.symbol("plane","开始等待","开始等待   Enter")
        self.choice.setToolTip('')
        self.set_busy(False)
        self.message('')
        self.screen_area=(QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()).availableGeometry()
        self.sheet.show()
        self.arrange()
        self.show()
        self.focus_name()
        self.update()

    def arrange(self):
        p=self.pet
        free=p.state=='eat' and p.visible_action.isChecked() and not p.focus_mode
        area=self.screen_area
        self.with_fox=free and area.width()>=710
        if self.with_fox:
            p.hide()
            p.frames.stop()
        self.x0=296 if self.with_fox else 12
        self.y0=32
        self.sheet.move(self.x0,self.y0)
        self.setFixedSize(self.x0+PAGE_W+13,PAGE_H+64)
        # Keep incoming letters readable even if the user is in mid-sentence.
        margin=16 if free else p.width()+16
        self.move(max(area.left(),area.right()-self.width()-margin),
                  max(area.top(),min(area.bottom()-self.height(),area.top()+int(area.height()*.30)-self.height()//2)))
        if self.with_fox:
            self.timer.start(25 if self.mode=='edit' else 10)
        else:
            self.timer.stop()

    def pet_changed(self):
        if self.mode=='closed':
            return
        if self.with_fox and self.pet.visible_action.isChecked():
            self.pet.show()
        if self.mode=='ack':
            self.hide()
        else:
            self.arrange()
            self.update()

    def set_busy(self,busy):
        self.scan_reset.stop()
        self.busy=busy
        self.shot.symbol("scan","识别中" if busy else "截图识字",self.scan_tip)
        self.shot.scanning(busy)
        self.shot.setEnabled(not busy)
        self.save.setEnabled(not busy)
        if busy:
            self.candidate=''
            self.message('')

    def scanned(self,name,reason):
        self.set_busy(False)
        current=self.who.text().strip()
        if not name:
            self.message(reason)
        elif not current:
            self.who.setText(name)
            self.confirm_scan()
            self.who.selectAll()
            self.who.setFocus()
        elif normalize_name(current)==normalize_name(name):
            self.confirm_scan()
        else:
            self.candidate=name
            self.hint.hide()
            short=self.choice.fontMetrics().elidedText(name,Qt.ElideRight,250)
            self.choice.setText(short.replace('&','&&'))
            self.choice.setAccessibleName('改用'+name)
            self.choice.setToolTip(name)
            self.choice.show()

    def send(self):
        if self.mode!='edit' or self.busy:
            return
        name=self.who.text().strip()
        if sum(c.isalnum() for c in normalize_name(name))<2:
            self.message('至少两个汉字、字母或数字')
            self.who.setFocus()
            return
        self.submit.emit(name,self.what.text().strip())

    def saved(self,caption):
        self.mode='ack'
        self.caption=caption
        self.started=monotonic()
        self.who.clear()
        self.what.clear()
        self.choice.setToolTip('')
        self.candidate=''
        if self.with_fox:
            self.sheet.hide()
        else:
            self.message(caption)
            self.save.symbol("check","已记录")
            self.sheet.setEnabled(False)
        self.timer.start(10 if self.with_fox else 100)
        self.update()

    def tick(self):
        if self.mode=='ack' and monotonic()-self.started >= (DURATION if self.with_fox else 1.2):
            self.hide()
        elif self.with_fox:
            self.update()

    def paintEvent(self,event):
        if self.mode=='closed':
            return
        with QPainter(self) as q:
            q.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
            now=monotonic()
            if self.sheet.isVisible():
                q.save()
                q.translate(self.x0,self.y0)
                paper(q)
                q.restore()
            if self.with_fox:
                performance(q,self.pet.skin.rig,self.x0,self.y0,now-self.origin,
                            now-self.started if self.mode=='ack' else -1,self.caption)

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(event)

    def hideEvent(self,event):
        self.timer.stop()
        self.scan_reset.stop()
        self.mode='closed'
        self.who.clear()
        self.what.clear()
        self.choice.setToolTip('')
        self.candidate=''
        self.sheet.setEnabled(True)
        if self.with_fox and self.pet.visible_action.isChecked() and self.pet.state=='eat':
            self.pet.show()
            self.pet._refresh_timer()
        self.with_fox=False
        self.dismissed.emit()
        super().hideEvent(event)
