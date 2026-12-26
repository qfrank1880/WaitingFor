"""Compact letter desk sharing the messenger's notification and action state."""
from html import escape

from PySide6.QtCore import Qt, Signal, QTimer, QSize, QEvent
from PySide6.QtGui import QCursor, QKeySequence, QTextOption
from PySide6.QtWidgets import (QApplication,QFrame,QWidget,QVBoxLayout,QHBoxLayout,
    QLineEdit,QSizePolicy,QStackedWidget,
    QScrollArea,QButtonGroup,QTextEdit)

from .board import (Board,_CardRow,_Photo,_Title,_scroll,_layout,_plain,_entry)
from .mail_art import Banner,Blank,MENU
from .mail_icons import ActionButton,field_mark,glyph
from .reply_watch import normalize_name
from .shortcut_row import ACTIONS, ShortcutEdit


STYLE="""
QWidget {color:#492f30;font:14px 'Microsoft YaHei UI';}
QFrame#mainPanel {background:#fffaf2;border-radius:18px;border:1px solid #e2bd92;}
QFrame#mainPanel[dropActive="true"] {border:3px solid #bc4444;}
QLabel, QStackedWidget, QScrollArea, #scrollContent, #body, #keyPanel {border:none;background:transparent;}
QLabel#status {color:#ffe3c5;font-size:12px;}
QLabel#who {color:#43282a;font-weight:600;font-size:16px;}
QLabel#what,QLabel#soft {color:#856b60;font-size:13px;}
QLabel#small {color:#96664e;font-size:12px;}
QLabel#arrival {color:#a33635;font-size:13px;font-weight:600;}
QTextEdit#letter {color:#573333;background:#fff2dc;padding:7px;border:0;border-left:2px solid #cd9158;
                  selection-background-color:#ad4641;selection-color:white;}
QLabel#keyError {color:#a53638;font-size:13px;}
QLabel#section {color:#703338;font-size:16px;font-weight:600;}
QFrame#row {border:none;border-bottom:1px solid #efdecc;}
QFrame#row:hover {background:#fff2e5;}
QLineEdit {background:#fffdf9;border:1px solid #e0c5a8;border-radius:8px;padding:5px 9px;
    color:#43282a;selection-background-color:#ad4641;selection-color:white;}
QLineEdit:focus {border:1px solid #bf6352;}
QKeySequenceEdit, QKeySequenceEdit QLineEdit, QKeySequenceEdit QLineEdit:focus {
    border:none;padding:0;background:transparent;color:transparent;selection-background-color:transparent;}
QPushButton {background:transparent;color:#795043;border:1px solid transparent;border-radius:8px;padding:4px 8px;font-size:13px;}
QPushButton:focus {border-color:#c99860;}
QPushButton:hover {color:#8f312e;background:#f3dfcb;}
QPushButton:checked {background:#efcfb9;color:#892d34;}
QPushButton:disabled {color:#b59e91;}
QPushButton#top {padding:0;color:#fff5dc;background:#47722432;border:1px solid #70ffe3bc;border-radius:14px;}
QPushButton#top:hover {background:#882e1b2b;}
QPushButton#primary {color:#fffaf1;background:#a9353a;border:none;padding:6px 14px;font-weight:600;font-size:14px;}
QPushButton#primary:hover {background:#882632;}
QPushButton#primary:pressed {background:#67232b;}
QPushButton#neutral {background:#fff8ec;border:1px solid #e4c8ac;}
QPushButton#neutral:hover {background:#fae8d5;border-color:#cd9671;}
QPushButton#tab {font-size:14px;font-weight:600;color:#8f7166;border:none;border-radius:0;padding:0 8px;border-bottom:3px solid transparent;}
QPushButton#tab:checked {background:transparent;color:#a13439;border-bottom:3px solid #b23d3b;}
QPushButton#tab:hover {background:#faebd9;}
QFrame#composer {background:#fffdf9;border:1px solid #dfbf9f;border-radius:9px;}
QFrame#composer[active="true"] {border-color:#be6353;}
QLineEdit#capture {background:transparent;border:none;padding:3px 5px;}
QPushButton#expand:focus {border-color:#b46242;}
QPushButton#mode {border:1px solid #dfc2aa;padding:0;}
QPushButton#mode:checked {color:#952f36;background:#fce2d8;border-color:#cc8a78;}
QPushButton#tool, QPushButton#neutral, QPushButton#expand, QPushButton#primary {padding:0;}
QPushButton#primary:focus, QPushButton#tab:focus, QPushButton#top:focus {border:2px solid #dc9949;}
QPushButton#expand {padding:0;color:#896454;}
QPushButton#expand[newLetter="true"] {background:#fbe4db;color:#982f33;font-weight:600;}
QPushButton#expand[newLetter="true"]:hover {background:#f5d3c8;}
QPushButton#done {border:1px solid #eac6ad;background:#fff1e4;color:#983d35;padding:0;}
QPushButton#done:hover {background:#f4d5bf;border-color:#cc9774;}
QPushButton::menu-indicator {width:0px;height:0px;}
QScrollBar:vertical {width:6px;background:transparent;margin:1px 0;}
QScrollBar::handle:vertical {background:#e2c5ac;border-radius:3px;min-height:27px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0px;}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:transparent;}
QToolTip {background:#fff7e9;color:#583731;border:1px solid #c89969;padding:4px;}
"""+MENU


class Excerpt(QTextEdit):
    def __init__(self):
        super().__init__()
        self.setObjectName("letter")
        self.setReadOnly(True)
        self.setAcceptDrops(False)
        self.setAcceptRichText(False)
        self.setUndoRedoEnabled(False)
        self.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        self.setFixedHeight(44)
        self.document().documentLayout().documentSizeChanged.connect(self.fit)

    def fit(self,size):
        self.setFixedHeight(max(44,min(148,int(size.height())+17)))


class Item(_CardRow):
    """Only the data and source-opening behavior are shared with the former row."""
    def __init__(self,board,card):
        QFrame.__init__(self)
        self.setObjectName("row")
        self.board=board
        self.open_delay=QTimer(self)
        self.open_delay.setSingleShot(True)
        self.open_delay.timeout.connect(self.open_source)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Maximum)
        self.closed=card.closed_on is not None
        self.key=None
        self.opened=False
        self.card=card
        outer=_layout(QVBoxLayout(self),(8,10,3,10),7)
        bar=_layout(QHBoxLayout(),spacing=6)
        outer.addLayout(bar)
        words=_layout(QVBoxLayout(),spacing=2)
        bar.addLayout(words,1)
        self.title=_Title()
        self.title.setObjectName("who")
        self.title.setMinimumHeight(22)
        words.addWidget(self.title)
        self.entry=_entry("","nameEntry")
        self.entry.setAccessibleName("姓名或群名，空格后为备注")
        self.entry.setVisible(not self.closed and not card.who)
        self.entry.returnPressed.connect(self.commit)
        words.addWidget(self.entry)
        self.source=_Title()
        self.source.setObjectName("what")
        self.source.setMinimumHeight(19)
        words.addWidget(self.source)
        self.photo=_Photo(board,card.id)
        bar.addWidget(self.photo)
        if self.closed:
            bar.addWidget(_plain(card.closed_on[5:].replace("-","/"),"small"))
            self.again=ActionButton("again","重新等")
            self.again.clicked.connect(lambda:board.restart.emit(card.id))
            bar.addWidget(self.again)
        else:
            self.setCursor(Qt.PointingHandCursor)
            for label in (self.title,self.source):
                label.setAttribute(Qt.WA_TransparentForMouseEvents)
            self.badge=_plain("","arrival")
            bar.addWidget(self.badge)
            self.elapsed=_plain("","small")
            bar.addWidget(self.elapsed)
            self.read=ActionButton("","详情","expand")
            self.read.setFixedWidth(50)
            self.read.installEventFilter(self)
            self.read.clicked.connect(self.expand)
            bar.addWidget(self.read)
            self.detail=QWidget()
            self.detail.setCursor(Qt.ArrowCursor)
            lower=_layout(QVBoxLayout(self.detail),(0,0,0,0),6)
            self.body=Excerpt()
            lower.addWidget(self.body)
            line=_layout(QHBoxLayout(),spacing=6)
            lower.addLayout(line)
            self.edit_btn=ActionButton("edit","编辑姓名与备注")
            self.edit_btn.clicked.connect(self.edit)
            line.addWidget(self.edit_btn)
            line.addStretch(1)
            self.keep=ActionButton("wait","继续等")
            self.keep.clicked.connect(lambda:board.keep.emit(card.id))
            line.addWidget(self.keep)
            self.jump=ActionButton("jump","查看来源")
            self.jump.clicked.connect(self.open_source)
            line.addWidget(self.jump)
            self.done=ActionButton("done","标为已回","done")
            self.done.setFixedWidth(40)
            self.done.clicked.connect(lambda:board.replied.emit(card.id))
            line.addWidget(self.done)
            self.detail.hide()
            outer.addWidget(self.detail)
        self.refresh(card)

    def refresh(self,card):
        self.card=card
        self.photo.update_image(card.thumbnail)
        if not card.who and not self.entry.isModified():
            self.entry.setText(card.candidate)
        self.title.set_caption(card.who)
        self.title.setVisible(self.entry.isHidden())
        self.title.setToolTip(escape(card.who))
        text=card.what or card.source_text
        if not self.closed and not card.who:
            text=""
            self.entry.setToolTip("回车确认" if card.candidate else "等谁")
        elif not self.closed and sum(c.isalnum() for c in normalize_name(card.who))<2:
            text="名字至少两字"
        self.source.set_caption(text)
        screenshot_label=bool(card.who and text=="屏幕截图" and not self.photo.pixmap().isNull())
        self.source.setVisible(bool(text) and not screenshot_label)
        self.source.setToolTip("<pre>"+escape(card.source_text or card.what)+"</pre>" if text else "")
        if not self.closed:
            self.update_letter()

    def mouseReleaseEvent(self,event):
        position=event.position().toPoint()
        # The thumbnail handles its press. Its release must not also toggle this row.
        if self.photo.isVisible() and self.photo.geometry().contains(position):
            event.accept()
            return
        if (not self.closed and event.button()==Qt.LeftButton and self.rect().contains(position)
                and not (self.opened and self.detail.geometry().contains(position))):
            self.expand()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def update_letter(self):
        incoming=self.board.letters.get(self.card.id)
        key=incoming[0] if incoming else None
        if key!=self.key:
            self.collapse()
            self.key=key

        self.badge.setVisible(bool(incoming))
        self.badge.setText(incoming[2] if incoming else "")
        self.update_disclosure()
        if self.card.who:
            self.done.symbol("done","标为已回","标为已回并归档")
        else:
            self.done.symbol("archive","归档")
        self.keep.setVisible(bool(incoming))
        self.jump.setVisible(bool(self.card.source_app or self.card.source_aumid or incoming))
        self.edit_btn.setVisible(bool(self.card.who))

    def expand(self):
        letter=self.board.letters.get(self.card.id)
        if self.opened:
            self.collapse()
            return
        for row in self.board._rows.values():
            if row is not self and row.opened:
                row.collapse()
        if letter and self.card.id==next(reversed(self.board.letters),None):
            self.board.pet.acknowledge_inline()
        self.body.setVisible(bool(letter))
        self.body.setPlainText((letter[1] or "请查看来源") if letter else "")
        self.detail.show()
        self.opened=True
        self.update_disclosure()
        QTimer.singleShot(0,self,lambda:self.board.active_scroll.ensureWidgetVisible(self,0,8))

    def collapse(self):
        self.opened=False
        self.detail.hide()
        self.body.clear()
        self.update_disclosure()

    def update_disclosure(self):
        # A screenshot may be the only clue for a pending, unnamed record.
        if self.card.thumbnail:
            show_photo=self.opened or not self.card.who
            self.photo.setVisible(show_photo and not self.photo.pixmap().isNull())
            if not show_photo:
                self.photo.close_preview()
        new=self.key is not None and not self.opened
        label="收起" if self.opened else "拆信" if new else "详情"
        days=self.card.days()
        age=f"{days}天" if days else ""
        self.elapsed.setText(age)
        self.elapsed.setVisible(bool(age) and self.opened and self.key is None)
        passive=not (new or self.opened or self.underMouse() or self.read.hasFocus())
        self.read.setText(age if passive else "")
        key="" if passive else "mail" if new else "up" if self.opened else "down"
        self.read.symbol(key,label)
        self.read.setAccessibleDescription(f"已等 {days} 天" if days else "今天开始等待")
        if self.read.property("newLetter")!=new:
            self.read.setProperty("newLetter",new)
            self.read.style().unpolish(self.read)
            self.read.style().polish(self.read)

    def enterEvent(self,event):
        super().enterEvent(event)
        if not self.closed:
            self.update_disclosure()

    def leaveEvent(self,event):
        super().leaveEvent(event)
        if not self.closed:
            self.update_disclosure()

    def eventFilter(self,obj,event):
        if obj is self.read and event.type() in (QEvent.FocusIn,QEvent.FocusOut):
            self.update_disclosure()
        return super().eventFilter(obj,event)

    def edit(self):
        self.open_delay.stop()
        if self.card.who:
            who=self.card.who
            self.entry.setText((f"【{who}】" if " " in who else who)+(" "+self.card.what if self.card.what else ""))
        self.entry.show()
        self.title.hide()
        self.entry.setFocus()
        self.entry.selectAll()

    def commit(self):
        value=self.entry.text().strip()
        if value:
            self.entry.hide()
            self.board.named.emit(self.card.id,value)
            self.board.focus_entry()

    def hideEvent(self,event):
        if not self.closed:
            self.collapse()
        super().hideEvent(event)


class Mailbox(Board):
    write=Signal()
    send_quick=Signal(str)
    restart=Signal(int)
    keep=Signal(int)

    def __init__(self,load_picture,pet):
        QWidget.__init__(self,None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint)
        self.pet=pet
        self.load_picture=load_picture
        self.setWindowTitle("等回音")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        self.setStyleSheet(STYLE)
        self.resize(486,486)
        self._dragging=self._positioned=False
        self._rows={}
        self._closed=[]
        self._rendered_closed=None
        self.letters={}
        self._order=[]
        self._tab=0
        self.status_provider=lambda: "正在连接通知…"
        outer=_layout(QVBoxLayout(self),(6,6,6,6))
        self.panel=QFrame()
        self.panel.setObjectName("mainPanel")
        outer.addWidget(self.panel)
        stack=_layout(QVBoxLayout(self.panel),(0,0,0,0))
        self.banner=Banner(pet)
        stack.addWidget(self.banner)
        header=_layout(QVBoxLayout(self.banner),(23,11,12,17))
        top=_layout(QHBoxLayout(),spacing=7)
        header.addLayout(top)
        top.addStretch()
        self.key_button=ActionButton("gear","设置","top",30)
        self.key_button.setToolTip("设置   Ctrl+,")
        self.key_button.clicked.connect(self.keysRequested)
        top.addWidget(self.key_button)
        hide=ActionButton("close","收起到托盘   Esc","top",30)
        hide.clicked.connect(self.hide)
        top.addWidget(hide)
        header.addStretch()
        self.status=_plain("","status")
        header.addWidget(self.status)
        self.clock=QTimer(self)
        self.clock.setInterval(1250)
        self.clock.timeout.connect(self.update_status)
        self.pages=QStackedWidget()
        stack.addWidget(self.pages,1)
        self.body=QWidget()
        self.body.setObjectName("body")
        self.pages.addWidget(self.body)
        pane=_layout(QVBoxLayout(self.body),(19,15,19,8),5)
        form=_layout(QHBoxLayout(),spacing=7)
        pane.addLayout(form)
        self.composer=QFrame()
        self.composer.setObjectName("composer")
        field=_layout(QHBoxLayout(self.composer),(10,3,3,3),2)
        form.addWidget(self.composer,1)
        self.input=_entry("","capture")
        field.addWidget(field_mark("person","等谁",self.input))
        self.input.setMinimumWidth(60)
        self.input.setFixedHeight(32)
        self.input.setAccessibleName("快速添加等待")
        self.input.setAccessibleDescription("姓名或群名，空格后为备注")
        self.input.returnPressed.connect(self._submit)
        self.input.textChanged.connect(self.sync_write)
        field.addWidget(self.input,1)
        self.write_btn=ActionButton("write","写信","primary",40)
        self.write_btn.setFixedWidth(56)
        self.write_btn.setIconSize(QSize(24,24))
        self.write_btn.clicked.connect(self.compose)
        form.addWidget(self.write_btn)
        self.nav=QWidget()
        nav=_layout(QHBoxLayout(self.nav),spacing=3)
        pane.addWidget(self.nav)
        self.group=QButtonGroup(self)
        self.tabs=[]
        for i,title in enumerate(("全部","来信","归档")):
            b=ActionButton(("inbox","letters","archive")[i],title,"tab",41)
            b.setFixedWidth(48 if i!=1 else 62)
            b.setToolTip(title+"   Ctrl+"+str(i+1))
            b.setCheckable(True)
            self.tabs.append(b)
            self.group.addButton(b,i)
            nav.addWidget(b)
        self.group.idClicked.connect(self.go)
        self.tabs[0].setChecked(True)
        nav.addStretch()
        self.search_btn=ActionButton("search","搜索姓名或备注   Ctrl+F")
        self.search_btn.clicked.connect(self.find)
        nav.addWidget(self.search_btn)
        self.search=_entry("","search")
        self.search.setAccessibleName("搜索姓名或备注")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter_rows)
        self.search.hide()
        pane.addWidget(self.search)
        self.list_pages=QStackedWidget()
        pane.addWidget(self.list_pages,1)
        self.active_scroll,self.items_layout=_scroll()
        self.archive_scroll,self.archive_layout=_scroll()
        for area in (self.active_scroll,self.archive_scroll):
            area.widget().layout().setSpacing(0)
            area.widget().setAutoFillBackground(False)
            self.list_pages.addWidget(area)
        self.empty=QWidget()
        empty=_layout(QVBoxLayout(self.empty),spacing=7)
        empty.addStretch()
        self.envelope=Blank()
        self.envelope.clicked.connect(self.write)
        empty.addWidget(self.envelope,0,Qt.AlignHCenter)
        self.nothing=_plain("","section")
        self.nothing.setAlignment(Qt.AlignCenter)
        empty.addWidget(self.nothing)
        empty.addStretch()
        self.list_pages.addWidget(self.empty)
        self.settings_page()
        self.setFocusProxy(self.input)
        QApplication.instance().installEventFilter(self)

    def quick_tools(self,line):
        self.sound=ActionButton("sound","送信提示音","mode",36)
        self.sound.setCheckable(True)
        self.sound.clicked.connect(self.pet.sound_action.trigger)
        line.addWidget(self.sound)
        self.focus=ActionButton("moon","专注模式","mode",36)
        self.focus.setCheckable(True)
        self.focus.setChecked(self.pet.focus_mode)
        self.focus.toggled.connect(self.pet.focus_action.setChecked)
        self.pet.focus_action.toggled.connect(self.focus.setChecked)
        self.pet.sound_action.toggled.connect(self.update_alert_tools)
        self.pet.focus_action.toggled.connect(self.update_alert_tools)
        self.update_alert_tools()
        line.addWidget(self.focus)
        self.pet.outfits.triggered.connect(lambda *_:self.banner.update())
        self.pet.outfits.aboutToHide.connect(self.banner.update)

    def sync_write(self):
        adding=bool(self.input.text().strip())
        label="开始等待" if adding else "写信"
        self.write_btn.symbol("plane" if adding else "write",label)
        if hasattr(self,"guide_keys"):
            self.write_btn.setToolTip("开始等待   Enter" if adding else "写信   "+self.guide_keys[0])

    def compose(self):
        if self.input.text().strip():
            self._submit()
        else:
            self.write.emit()

    def update_alert_tools(self):
        quiet=self.pet.focus_action.isChecked()
        on=self.pet.sound_action.isChecked() and not quiet
        self.focus.setAccessibleName("专注中" if quiet else "专注")
        self.focus.setToolTip("退出专注，恢复送信动画" if quiet else "开启专注，原地举信，不响铃")
        self.sound.setEnabled(not quiet)
        self.sound.symbol("sound" if on else "mute","有声" if on else "静音")
        self.sound.setChecked(on)
        self.sound.setToolTip("专注期间静音" if quiet else "关闭送信提示音" if on else "开启送信提示音")

    def settings_page(self):
        self.key_panel=QScrollArea()
        self.key_panel.setWidgetResizable(True)
        self.key_panel.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.key_panel.setFrameShape(QFrame.NoFrame)
        self.pages.addWidget(self.key_panel)
        form=QWidget()
        form.setObjectName("keyPanel")
        self.key_panel.setWidget(form)
        form.setAutoFillBackground(False)
        pane=_layout(QVBoxLayout(form),(22,14,22,10),9)
        top=_layout(QHBoxLayout(),spacing=6)
        pane.addLayout(top)
        self.quick_tools(top)
        top.addStretch()
        self.outfit=ActionButton("shirt","衣装与信纸","neutral",36)
        self.outfit.setMenu(self.pet.outfits)
        top.addWidget(self.outfit)
        shortcuts=_layout(QVBoxLayout(),spacing=3)
        pane.addLayout(shortcuts)
        self.edits=[ShortcutEdit(*action) for action in ACTIONS]
        for edit in self.edits:
            shortcuts.addWidget(edit)
        self.key_error=_plain("","keyError")
        self.key_error.setWordWrap(True)
        self.key_error.hide()
        pane.addWidget(self.key_error)
        buttons=_layout(QHBoxLayout(),spacing=8)
        pane.addLayout(buttons)
        back=ActionButton("back","返回信箱，不保存快捷键","tool",36)
        back.clicked.connect(self.keysCancelled)
        buttons.addWidget(back)
        buttons.addStretch()
        self.save=ActionButton("check","完成","primary",36)
        self.save.setFixedWidth(56)
        self.save.clicked.connect(self.save_keys)
        buttons.addWidget(self.save)
        pane.addStretch()

    def save_keys(self):
        self.messengerKeysSaved.emit(*(f.keySequence().toString(QKeySequence.PortableText) for f in self.edits))

    def shortcuts(self,keys):
        self.guide_keys=keys
        self.sync_write()

    def update_status(self):
        state=self.status_provider()
        self.status.clear()
        self.status.setAccessibleName(state)
        if state=="通知监听不可用":
            self.status.setText(state)
        elif not state.startswith("通知已连接"):
            key="offline" if state=="离线试演" else "wait"
            self.status.setPixmap(glyph(key,"#ffe3c5").pixmap(QSize(19,19),self.devicePixelRatioF()))
        self.status.setToolTip(state)

    def open_keys(self,keys):
        self.key_button.hide()
        self.fit_height(True)
        self.pages.setCurrentWidget(self.key_panel)
        super().open_keys(keys)
        self.edits[0].setFocus()

    def close_keys(self):
        self.key_button.show()
        self.pages.setCurrentWidget(self.body)
        super().close_keys()
        self.fit_height()

    def _submit(self):
        val=self.input.text().strip()
        if not val:
            self.input.setFocus()
            return
        self.send_quick.emit(val)

    def reset_filter(self):
        self.search.clear()
        self.search.hide()
        self.go(0)

    def find(self):
        if self.search.isVisible() and self.sender() is self.search_btn:
            self.search.clear()
            self.search.hide()
            self.input.setFocus()
        else:
            self.search.show()
            self.search.setFocus()
            self.search.selectAll()

    def prompt(self,card_id):
        self.close_keys()
        self.reset_filter()
        super().prompt(card_id)

    def go(self,tab):
        self._tab=tab
        self.tabs[tab].setChecked(True)
        if tab==2 and self._rendered_closed!=self._closed:
            while self.archive_layout.count():
                old=self.archive_layout.takeAt(0).widget()
                old.hide()
                old.deleteLater()
            for card in self._closed:
                self.archive_layout.addWidget(Item(self,card))
            self._rendered_closed=list(self._closed)
        self.filter_rows()

    def set_items(self,active,archived):
        self._order=[c.id for c in reversed(active)]
        for ident in self._rows.keys()-set(self._order):
            row=self._rows.pop(ident)
            self.items_layout.removeWidget(row)
            row.hide()
            row.deleteLater()
        for card in active:
            if card.id not in self._rows:
                self._rows[card.id]=Item(self,card)
            else:
                self._rows[card.id].refresh(card)
        self._closed=archived
        self.go(self._tab)

    def pending(self,letters):
        if letters==self.letters:
            return
        self.letters=dict(letters)
        for row in self._rows.values():
            row.update_letter()
        self.filter_rows()

    def filter_rows(self):
        needle=self.search.text().strip().casefold()
        count=0
        archived=self._tab==2
        pending=[k for k in reversed(self.letters) if k in self._rows]
        self.tabs[1].setText(("99+" if len(pending)>99 else str(len(pending))) if pending else "")
        self.tabs[1].setFixedWidth(76 if len(pending)>9 else 62)
        self.tabs[1].setAccessibleName(f"来信 {len(pending)}")
        self.tabs[1].setVisible(bool(pending) or self._tab==1)
        self.tabs[2].setVisible(bool(self._closed) or self._tab==2)
        self.nav.setVisible(bool(self._rows or self._closed or self._tab))
        if archived:
            rows=[self.archive_layout.itemAt(i).widget() for i in range(self.archive_layout.count())]
        else:
            rows=[self._rows[i] for i in pending+[i for i in self._order if i not in self.letters]]
        for i,row in enumerate(rows):
            if not archived and self.items_layout.indexOf(row)!=i:
                self.items_layout.insertWidget(i,row)
            c=row.card
            show=(self._tab!=1 or c.id in self.letters) and (not needle or
                  any(needle in val.casefold() for val in (c.who,c.what,c.source_text)))
            row.setVisible(show)
            count+=int(show)
        if not count:
            self.nothing.setVisible(bool(needle or self._tab))
            self.nothing.setAccessibleName("未找到" if needle else ("","暂无来信","暂无归档")[self._tab])
            self.nothing.setPixmap(glyph("none","#b77b64").pixmap(QSize(32,32),self.devicePixelRatioF()))
            self.envelope.setVisible(not needle and not self._tab)
        self.list_pages.setCurrentWidget((self.archive_scroll if archived else self.active_scroll) if count else self.empty)
        self.fit_height()

    def fit_height(self,settings=False):
        if not self.isVisible():
            return
        area=self.screen().availableGeometry()
        height=486 if settings or self.key_panel.isVisible() or self._rows or self._closed else 340
        self.resize(self.width(),min(height,area.height()))
        if self.y()+self.height()>area.bottom()+1:
            self.move(self.x(),max(area.top(),area.bottom()+1-self.height()))

    def summon(self):
        if not self.isVisible():
            self.reset_filter()
        screen=QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        area=screen.availableGeometry()
        self.resize(min(486,area.width()),min(486,area.height()))
        if not self._positioned or not area.contains(self.frameGeometry()):
            gap=148 if area.width()>self.width()+170 and self.pet.isVisible() else 16
            self.move(max(area.left(),area.right()+1-self.width()-gap),
                      area.top()+min(68,max(0,(area.height()-self.height())//2)))
            self._positioned=True
        self.banner.update()
        self.update_status()
        self.clock.start()
        self.show()
        self.fit_height()
        self.active_scroll.verticalScrollBar().setValue(0)
        self.raise_()
        self.activateWindow()
        self.input.setFocus(Qt.ShortcutFocusReason)

    def hideEvent(self,event):
        self.clock.stop()
        self.search.clear()
        self.search.hide()
        super().hideEvent(event)

    def eventFilter(self,obj,event):
        kind=event.type()
        if obj is self.input and kind in (QEvent.FocusIn,QEvent.FocusOut):
            self.composer.setProperty("active",kind==QEvent.FocusIn)
            self.composer.style().unpolish(self.composer)
            self.composer.style().polish(self.composer)
        if kind not in (QEvent.KeyPress,QEvent.MouseButtonPress) or not self.isVisible():
            return False
        if not isinstance(obj,QWidget) or obj.window() is not self:
            return False
        if kind==QEvent.KeyPress:
            k=event.key()
            if k==Qt.Key_Escape:
                if self.key_panel.isVisible():
                    self.keysCancelled.emit()
                elif self.search.isVisible():
                    self.search.clear()
                    self.search.hide()
                    self.input.setFocus()
                elif obj.objectName()=="nameEntry" and any(row.entry is obj and row.card.who for row in self._rows.values()):
                    for row in self._rows.values():
                        if row.entry is obj:
                            row.entry.hide()
                            row.title.show()
                    self.input.setFocus()
                else:
                    self.hide()
                return True
            if self.key_panel.isVisible():
                return False
            if event.modifiers()==Qt.ControlModifier:
                if k==Qt.Key_F:
                    self.find()
                elif k==Qt.Key_N:
                    self.write.emit()
                elif k==Qt.Key_Comma:
                    self.keysRequested.emit()
                elif k in (Qt.Key_1,Qt.Key_2,Qt.Key_3):
                    self.go(int(k)-int(Qt.Key_1))
                else:
                    return super().eventFilter(obj,event)
                return True
            if isinstance(obj,QTextEdit) or (obj is self.search and event.matches(QKeySequence.Paste)):
                return False
            return super().eventFilter(obj,event)
        for row in self._rows.values():
            if obj not in (row.title,row.source):
                row.open_delay.stop()
        if event.button()==Qt.LeftButton and obj in (self.banner,self.status) and self.windowHandle():
            return self.windowHandle().startSystemMove()
        return False
