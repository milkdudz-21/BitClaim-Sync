"""Native Windows styling and compact view for the shared planner window."""
import ctypes
import sys
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QRect
from PySide6.QtGui import QIcon, QShortcut
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QLabel,
                               QComboBox, QLineEdit, QPushButton, QSlider, QVBoxLayout)

ICON = Path(__file__).resolve().parent / 'assets' / 'claim.ico'


def app_identity():
    if sys.platform=='win32':
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('BitClaim.Sync.Desktop')


def title_colors(window):
    if sys.platform!='win32':return
    from ctypes import wintypes as wt
    setter=ctypes.windll.dwmapi.DwmSetWindowAttribute
    setter.argtypes=[wt.HWND,wt.DWORD,ctypes.c_void_p,wt.DWORD]
    for attr,value in [(20,1),(34,0x473b2a),(35,0x221910),(36,0xc2e272)]:
        number=wt.DWORD(value)
        setter(int(window.winId()),attr,ctypes.byref(number),ctypes.sizeof(number))


class OverlayMode:
    def setup_overlay(self,layout,sidebar,board,header,footer):
        self.setWindowIcon(QIcon(str(ICON)))
        self.compact=False
        self.full_layout=layout
        self.board=board
        self.full_only=[sidebar,header,footer]
        self.positions={}
        self.small=QWidget()
        top=QVBoxLayout(self.small)
        top.setContentsMargins(0,0,0,0)
        line=QHBoxLayout()
        top.addLayout(line)
        self.short_title=QLabel('BitClaim Sync')
        self.short_title.setObjectName('section')
        line.addWidget(self.short_title,1)
        self.quick_mode=QComboBox()
        self.quick_mode.addItems([self.mode.itemText(i) for i in range(self.mode.count())])
        self.quick_mode.activated.connect(self.mode.setCurrentIndex)
        line.addWidget(self.quick_mode)
        for text,slot in [('Sync',self.reload),('Planner  F8',self.toggle_overlay)]:
            b=QPushButton(text)
            b.clicked.connect(slot)
            line.addWidget(b)
        layout.insertWidget(0,self.small)
        self.small.hide()
        self.quick_search=QLineEdit()
        self.quick_search.setPlaceholderText('Find item…')
        self.quick_search.setClearButtonEnabled(True)
        self.quick_search.setMaximumWidth(135)
        self.quick_search.textEdited.connect(self.filtertext.setText)
        board.itemAt(0).layout().addWidget(self.quick_search)
        self.quick_search.hide()
        self.opacity_row=QWidget()
        controls=QHBoxLayout(self.opacity_row)
        controls.setContentsMargins(0,0,0,0)
        self.hint=QLabel('Always on top')
        self.hint.setObjectName('accent')
        controls.addWidget(self.hint,1)
        controls.addWidget(QLabel('Opacity'))
        self.fade=QSlider(Qt.Horizontal)
        self.fade.setRange(45,100)
        self.fade.setValue(self.state.get('opacity',96))
        self.fade.setFixedWidth(105)
        controls.addWidget(self.fade)
        self.percent=QLabel(str(self.fade.value())+'%')
        self.percent.setMinimumWidth(40)
        controls.addWidget(self.percent)
        self.fade.valueChanged.connect(self.adjust_opacity)
        layout.addWidget(self.opacity_row)
        self.opacity_row.hide()
        QShortcut('F8',self,activated=self.toggle_overlay)
        QShortcut('F5',self,activated=self.reload)
        QTimer.singleShot(0,lambda:title_colors(self))

    def adjust_opacity(self,value):
        self.setWindowOpacity(value/100 if self.compact else 1)
        self.percent.setText(str(value)+'%')
        self.state['opacity']=value

    def refresh_overlay(self):
        self.quick_mode.setCurrentIndex(self.mode.currentIndex())
        mode=self.mode.currentText()
        timeline=mode in ('My tasks','Gather','Craft')
        if self.compact:
            name=self.title.text()
            self.short_title.setText(self.short_title.fontMetrics().elidedText(name,Qt.ElideRight,145))
            self.short_title.setToolTip(name)
            self.hint.setText('Pinned  ·  '+self.stamp.text())
        self.yields.setVisible(not self.compact)
        self.copy_button.setVisible(not self.compact)
        self.quick_search.setVisible(self.compact and (timeline or mode=='Inventory'))
        self.quick_search.setText(self.filtertext.text())
        self.summary.setObjectName('accent' if self.compact else 'section')
        self.summary.style().polish(self.summary)
        self.phase.setMinimumWidth(136 if self.compact else 185)
        self.profession.setMinimumWidth(125 if self.compact else 145)
        self.table.setColumnHidden(3,(self.compact and timeline) or mode=='Skill levels')
        if self.compact:
            widths=(61,88,66,65) if timeline else (57,63,60,65)
        else:
            widths=(79,90,78,104) if mode=='Claim plan' else (72,116,90,72)
        if mode=='Inventory':
            widths=(48,54,54,52,60) if self.compact else (64,68,68,68,84)
        for i,width in enumerate(widths,1):
            self.table.setColumnWidth(i,width)
        self.detail.setFixedHeight(72 if self.compact else 60)

    def toggle_overlay(self):
        if not self.compact and not self.data:
            self.status.setText('Select a claim first, then press F8 for the overlay.')
            return
        if self.isMaximized():self.showNormal()
        self.positions[self.compact]=self.geometry()
        self.compact=not self.compact
        for widget in self.full_only:widget.setVisible(not self.compact)
        self.small.setVisible(self.compact)
        self.opacity_row.setVisible(self.compact)
        self.status.setVisible(not self.compact)
        self.full_layout.setContentsMargins(*((10,8,10,8) if self.compact else (24,18,24,14)))
        self.board.setContentsMargins(*((9,9,9,9) if self.compact else (18,18,18,18)))
        self.main.setStyleSheet("""
            QPushButton,QComboBox,QLineEdit {padding:4px;font-size:9pt}
            QHeaderView::section {padding:4px;font-size:9pt}
            QTableWidget {font-size:9pt}
            QCheckBox {font-size:9pt}
        """ if self.compact else '')
        self.setMinimumSize(*((465,380) if self.compact else (1080,690)))
        self.refresh_overlay()
        area=self.screen().availableGeometry()
        target=self.positions.get(self.compact)
        if target is None:
            width=515 if self.compact else 1190
            height=min(620 if self.compact else 795,area.height()-65)
            target=QRect(area.right()-width-24,area.top()+50,width,height)
        self.setWindowFlag(Qt.WindowStaysOnTopHint,self.compact)
        self.setGeometry(target)
        self.show()
        self.adjust_opacity(self.fade.value())
        title_colors(self)
        self.raise_()
        self.activateWindow()
        self.describe()

    def showEvent(self,event):
        super().showEvent(event)
        title_colors(self)
