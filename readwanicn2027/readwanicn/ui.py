# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2569 (2026) นายเวนิช ธัมมะวงษ์ วิศวกรสำรวจ — ReadWanicn2027
"""The windows: welcome screen, sign-in, and the main window."""
from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf
from PySide6.QtCore import QSettings, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QButtonGroup, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFrame,
    QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QApplication, QMainWindow, QMessageBox, QPushButton, QRadioButton, QScrollArea, QSizePolicy, QSplitter,
    QStackedWidget, QTableWidget, QTableWidgetItem, QTabWidget, QToolButton, QVBoxLayout, QWidget,
)

from . import APP_NAME, DEVELOPER, REPO, TAG_PREFIX, VERSION, auth, cadimport, license, measure, pdfedit, pdfops, themes, update, usage
from .canvas import TOOLS, PdfCanvas
from .model3d import ModelView, load_model
from .dialogs import TextDialog, UsageDialog

ASSETS = Path(__file__).resolve().parent.parent / "assets"


def asset(name: str) -> str:
    import sys
    base = Path(getattr(sys, "_MEIPASS", ASSETS.parent)) / "assets"
    return str(base / name)


def logo_pixmap(size: int) -> QPixmap:
    return QPixmap(asset("logo.png")).scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)


# -- welcome and sign-in --------------------------------------------------------------

class WelcomeScreen(QDialog):
    """The logo and a welcome, on its own for a moment while the program starts."""

    def __init__(self, user: str = "", parent=None):
        super().__init__(parent, Qt.FramelessWindowHint | Qt.Dialog)
        self.setFixedSize(560, 360)
        self.setStyleSheet("QDialog{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,"
                           "stop:0 #0F2A44, stop:1 #163B5E);} QLabel{color:#F3EEE4;background:transparent;}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(30, 26, 30, 20)
        logo = QLabel()
        logo.setPixmap(logo_pixmap(140))
        logo.setAlignment(Qt.AlignCenter)
        lay.addWidget(logo)
        title = QLabel("ยินดีต้อนรับสู่ ReadWanicn2027" + (f"\nคุณ {user}" if user else ""))
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size:20pt;font-weight:bold;")
        lay.addWidget(title)
        sub = QLabel("รวม · บีบอัด · ส่งออก · วัดพื้นที่ ความยาว นับจำนวน · โมเดล 3 มิติ")
        sub.setAlignment(Qt.AlignCenter)
        sub.setStyleSheet("color:#C9A227;font-size:10.5pt;")
        lay.addWidget(sub)
        lay.addStretch(1)
        foot = QLabel(f"รุ่น {VERSION} · พัฒนาโดย {DEVELOPER}")
        foot.setAlignment(Qt.AlignCenter)
        foot.setStyleSheet("color:#9FB3C8;font-size:9pt;")
        lay.addWidget(foot)

    def mousePressEvent(self, _e):
        self.accept()

    def show_for(self, ms: int = 2200):
        QTimer.singleShot(ms, self.accept)
        return self.exec()


class LoginDialog(QDialog):
    """เข้าใช้งาน -- no user name and password of its own any more (owner, 22 Dec «เอาชุด u และ p ออก
    เพราะมีด้านล่างแล้ว เมื่อครบกำหนด ให้ผู้ใช้ขอรหัสผ่าน เพื่อใช้ต่อ เหมือนกับ Wanicnsurver2d3d»): the
    same user box as WANICNSURVEY -- หมายเลขเครื่อง, the e-mail and the developer's password, «จำ» and
    «ลงชื่อใช้งาน»; the year runs from the first start, and when it is up the program asks the
    developer's password (check_license / ExpiredDialog)."""

    def __init__(self, parent=None, users_path=None, settings=None, fetch=True, lic=None):
        super().__init__(parent)
        self.settings = settings or QSettings("WANICNSURVEY", APP_NAME)
        try:
            self.lic = lic or license.License()
        except Exception:                             # noqa: BLE001 -- never block the start
            self.lic = None
        self.user = ""
        self.setWindowTitle(f"{APP_NAME} — เข้าใช้งาน")
        self.setWindowIcon(QIcon(asset("logo.ico")))
        self.setFixedWidth(440)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 20, 28, 18)
        logo = QLabel()
        logo.setPixmap(logo_pixmap(90))
        logo.setAlignment(Qt.AlignCenter)
        lay.addWidget(logo)
        t = QLabel(APP_NAME)
        t.setAlignment(Qt.AlignCenter)
        t.setStyleSheet("font-size:17pt;font-weight:bold;")
        lay.addWidget(t)
        s = QLabel("ใช้งานได้ 1 ปีนับจากวันที่เริ่มใช้<br>เมื่อครบกำหนด ขอรหัสผ่านจากผู้พัฒนาเพื่อใช้ต่อ")
        s.setAlignment(Qt.AlignCenter)
        s.setWordWrap(True)
        lay.addWidget(s)
        lay.addSpacing(4)
        self.box = user_box(self.lic) if self.lic is not None else None
        if self.box is not None:
            for name in ("userWho", "userNote"):          # the wrapped lines show whole
                w_ = self.box.findChild(QLabel, name)
                w_.setMinimumHeight(w_.heightForWidth(440 - 56 - 20) + 10)
            lay.addWidget(self.box)
        self.days = QLabel("")
        self.days.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.days)
        self.error = QLabel("")
        self.error.setStyleSheet("color:#DC2626;")
        self.error.setWordWrap(True)
        lay.addWidget(self.error)
        ok = QPushButton("เข้าใช้งาน")
        ok.setObjectName("Primary")
        ok.setDefault(True)
        ok.clicked.connect(self.try_login)
        lay.addWidget(ok)
        self.stats = StatsBox(self.settings)
        lay.addSpacing(6)
        lay.addWidget(self.stats)
        self._show_days()
        if fetch:
            QTimer.singleShot(200, self.stats.refresh)

    def _show_days(self):
        lic = self.lic
        if lic is None:
            return
        text, color = license_badge_text(lic)
        self.days.setText(f"<span style='color:{color}'>{text}</span>")

    def try_login(self):
        """Opens the program: signs in first when an e-mail and a password were typed but
        «ลงชื่อใช้งาน» was not pressed; the year being up is asked by check_license next."""
        lic, box = self.lic, self.box
        if box is not None and lic is not None:
            email = box.findChild(QLineEdit, "userEmail").text().strip()
            pw = box.findChild(QLineEdit, "userPassword").text().strip()
            if email and pw and (not lic.signed_in or pw != lic.saved_password):
                if box.sign_in() not in ("renewed", "signed"):
                    self.error.setText("ลงชื่อใช้งานไม่สำเร็จ — ตรวจสอบอีเมลและรหัสผ่าน หรือเว้นว่างไว้เพื่อใช้งานต่อ")
                    return
        self.user = (lic.user if lic is not None and lic.signed_in else "") or "ผู้ใช้"
        self.settings.setValue("login/user", self.user)
        self.accept()


class StatsBox(QFrame):
    """«สถิติผู้ใช้โปรแกรม»: the latest version and its date, the version in
    use, downloads in all and of the latest, computers that ever opened the
    program and the openings -- counted by GitHub on the program's releases."""

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setObjectName("Stats")
        self.setStyleSheet("QFrame#Stats { border: 1px solid #3A5876; border-radius: 10px; }"
                           "QFrame#Stats QLabel { background: transparent; }")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(2)
        head = QLabel("📊 <b>สถิติผู้ใช้โปรแกรม</b>")
        lay.addWidget(head)
        self.body = QLabel("กำลังอ่านข้อมูล…")
        self.body.setWordWrap(True)
        self.body.setTextFormat(Qt.RichText)
        lay.addWidget(self.body)
        self.download = QPushButton("⬇ ดาวน์โหลดรุ่นล่าสุด")
        self.download.setToolTip("ดาวน์โหลดตัวติดตั้งรุ่นล่าสุด แล้วติดตั้งทับได้เลย — อายุการใช้งานนับต่อจากวันที่ติดตั้งครั้งแรก")
        self.download.setStyleSheet("QPushButton { background:#1D4ED8; color:white; border:none; border-radius:6px;"
                                    " padding:6px 10px; font-weight:bold; } QPushButton:hover { background:#2563EB; }")
        self.download.clicked.connect(self.open_download)
        self.download.hide()                       # shown only when a newer version is published
        lay.addWidget(self.download)
        self._info = None
        self.link = QLabel("<a href='#' style='color:#5AA9FF'>↻ อัปเดตตัวเลข</a>")
        self.link.setAlignment(Qt.AlignRight)
        self.link.linkActivated.connect(lambda _h: self.refresh())
        lay.addWidget(self.link)
        cached = self.settings.value("stats/cache", "")
        if cached:
            try:
                self.show_info(update.ReleaseInfo(**json.loads(cached)), cached=True)
            except Exception:
                pass

    def refresh(self):
        if os.environ.get("READWANICN_OFFLINE"):
            self.body.setText(self.body.text() if self.settings.value("stats/cache") else
                              "ยังไม่มีข้อมูล (ออฟไลน์)")
            return
        result = {}

        def work():
            try:
                result["info"] = update.fetch()
                update.ping(self.settings, result["info"])
            except Exception as e:
                result["error"] = e
        th = threading.Thread(target=work, daemon=True)
        th.start()

        def poll():
            if th.is_alive():
                QTimer.singleShot(300, poll)
                return
            if "info" in result:
                self.settings.setValue("stats/cache", json.dumps(result["info"].__dict__))
                self.show_info(result["info"])
            elif not self.settings.value("stats/cache"):
                self.body.setText("ยังไม่มีข้อมูล (ออฟไลน์)")
        QTimer.singleShot(300, poll)

    def download_url(self) -> str:
        """The latest installer itself; without release data, the releases page."""
        info = self._info
        if info and getattr(info, "installer_url", ""):
            return info.installer_url
        if info and info.latest:
            return update.ASSET.format(repo=REPO, tag=f"{TAG_PREFIX}{info.latest}",
                                       name=f"readwanicn2027-setup-{info.latest}.exe")
        return f"https://github.com/{REPO}/releases/latest"

    def open_download(self):
        QDesktopServices.openUrl(QUrl(self.download_url()))

    def show_info(self, info, cached=False):
        self._info = info
        ahead = bool(info.latest) and update._key(VERSION) > update._key(info.latest)
        lines = [f"รุ่นที่ใช้อยู่: <b style='color:#5AA9FF'>v{VERSION}</b>"]
        if info.latest:
            day = f" ({info.published_th})" if getattr(info, "published_th", "") else ""
            lines.append(f"รุ่นล่าสุดที่ให้ดาวน์โหลด: <b style='color:#E7A93B'>v{info.latest}</b>{day}")
            if info.newer:
                state = "<span style='color:#FBBF24'>⬇ มีรุ่นใหม่ — กดปุ่มด้านล่างเพื่อดาวน์โหลด</span>"
            elif ahead:
                state = "<span style='color:#8FA8C2'>✓ รุ่นที่ใช้อยู่ใหม่กว่า (รุ่นทดสอบ)</span>"
            else:
                state = "<span style='color:#4ADE80'>✓ ใช้รุ่นล่าสุดอยู่แล้ว</span>"
            lines.append(state)
            self.download.setText(f"⬇ ดาวน์โหลดรุ่น v{info.latest}")
            self.download.setVisible(bool(info.newer))  # only when there is something newer to get
        lines.append(f"ดาวน์โหลดสะสม <b>{info.downloads:,}</b> ครั้ง")
        if info.latest:
            lines.append(f"รุ่นล่าสุด v{info.latest}: {info.latest_downloads:,} ครั้ง")
        lines.append(f"ผู้ใช้งานสะสม <b>{info.users:,}</b> คน (เครื่องที่เคยเปิดใช้)")
        lines.append(f"เปิดใช้งานสะสม {info.opens:,} ครั้ง")
        if info.fetched:
            lines.append(f"<span style='color:#8FA8C2'>ข้อมูล ณ {info.fetched}"
                         f"{' (ล่าสุดที่อ่านได้)' if cached else ''}</span>")
        self.body.setText("<br>".join(lines))


# -- dialogs ------------------------------------------------------------------------

class CombineDialog(QDialog):
    def __init__(self, paths: list, parent=None):
        super().__init__(parent)
        self.setWindowTitle("รวมไฟล์ PDF")
        self.resize(520, 380)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("ลำดับไฟล์ที่จะรวม (เลื่อนขึ้นลงเพื่อจัดลำดับ):"))
        self.list = QListWidget()
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        for p in paths:
            self._add(p)
        lay.addWidget(self.list)
        row = QHBoxLayout()
        for text, fn in (("+ เพิ่มไฟล์", self.add_files), ("▲ ขึ้น", lambda: self.move(-1)),
                         ("▼ ลง", lambda: self.move(1)), ("ลบออกจากรายการ", self.remove)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        lay.addLayout(row)
        box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        box.button(QDialogButtonBox.Ok).setText("รวมและบันทึก…")
        box.button(QDialogButtonBox.Cancel).setText("ยกเลิก")
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        lay.addWidget(box)

    def _add(self, path):
        it = QListWidgetItem(Path(path).name)
        it.setData(Qt.UserRole, str(path))
        it.setToolTip(str(path))
        self.list.addItem(it)

    def add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "เลือกไฟล์ PDF", "", "PDF (*.pdf)")
        for p in paths:
            self._add(p)

    def move(self, step):
        r = self.list.currentRow()
        if r < 0 or not 0 <= r + step < self.list.count():
            return
        it = self.list.takeItem(r)
        self.list.insertItem(r + step, it)
        self.list.setCurrentRow(r + step)

    def remove(self):
        r = self.list.currentRow()
        if r >= 0:
            self.list.takeItem(r)

    def paths(self) -> list:
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())]


class CompressDialog(QDialog):
    def __init__(self, parent=None, pages: int = 0, selected: int = 0, files: int = 1, on_all_pages=None):
        super().__init__(parent)
        self.setWindowTitle("บีบอัดไฟล์ PDF")
        lay = QVBoxLayout(self)
        from PySide6.QtWidgets import QCheckBox
        self.all_pages = QCheckBox(f"เลือกทุกแผ่น (ทั้ง {pages:,} หน้า)")
        self.all_pages.setChecked(True)
        self.all_pages.setToolTip("ติ๊กไว้ = บีบอัดทุกแผ่นของไฟล์ (โปรแกรมเลือกทุกหน้าให้)\n"
                                  f"ไม่ติ๊ก = บีบอัดเฉพาะหน้าที่เลือกในแผง «หน้า» ({selected:,} หน้า) เป็นไฟล์ใหม่")
        if on_all_pages:
            self.all_pages.toggled.connect(on_all_pages)
            on_all_pages(True)
        lay.addWidget(self.all_pages)
        self.all_files = QCheckBox(f"บีบอัดทุกไฟล์ที่เปิดอยู่ ({files:,} ไฟล์) — บันทึกลงโฟลเดอร์เดียวกัน")
        self.all_files.setVisible(files > 1)
        self.all_files.toggled.connect(lambda on: self.all_pages.setEnabled(not on))
        lay.addWidget(self.all_files)
        lay.addWidget(QLabel("เลือกระดับคุณภาพ:"))
        self.group = QButtonGroup(self)
        for key, (label, dpi, q) in pdfops.QUALITIES.items():
            rb = QRadioButton(f"{label}  — ภาพ {dpi} dpi, JPEG {q}%")
            rb.setProperty("level", key)
            self.group.addButton(rb)
            lay.addWidget(rb)
            if key == "medium":
                rb.setChecked(True)
        box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        box.button(QDialogButtonBox.Ok).setText("บีบอัดและบันทึก…")
        box.button(QDialogButtonBox.Cancel).setText("ยกเลิก")
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        lay.addWidget(box)

    def level(self) -> str:
        return self.group.checkedButton().property("level")


# -- the developer: photo, contact, support ------------------------------------------

BANK = "ธนาคารกรุงศรีอยุธยา สาขาโลตัส ถลาง ภูเก็ต"
ACCOUNT_NAME = "นายเวนิช ธัมมะวงษ์"
ACCOUNT_NO = "666-1-32472-1"
NAVY, ORANGE, BRASS = "#0F2A44", "#C46420", "#C9A14A"


def script_font(px: int) -> QFont:
    """Charm, a Thai calligraphic face (SIL OFL), for the contact number."""
    from PySide6.QtGui import QFontDatabase
    fid = QFontDatabase.addApplicationFont(asset("Charm-Bold.ttf"))
    families = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
    f = QFont(families[0]) if families else QFont()
    f.setPixelSize(px)
    return f


def contact_row() -> QWidget:
    w = QWidget()
    w.setStyleSheet("background: white;")
    row = QHBoxLayout(w)
    row.setContentsMargins(0, 0, 0, 0)
    qr = QLabel()
    qpix = QPixmap(asset("contact-qr.png"))
    if not qpix.isNull():
        qm = qpix.scaled(110, 110, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        qr.setPixmap(qm)
        qr.setFixedSize(qm.size())
    qr.setToolTip("สแกนด้วยมือถือเพื่อเพิ่มเพื่อนทาง LINE กับผู้พัฒนา")
    row.addWidget(qr)
    text = QLabel(f"ติดต่อผู้พัฒนาระบบ<br><span style='font-size:21px'>{license.CONTACT_PHONE}</span>"
                  "<br><span style='font-size:13px;color:#06C755'>สแกนเพิ่มเพื่อน LINE</span>")
    text.setAlignment(Qt.AlignCenter)
    text.setWordWrap(True)
    text.setTextInteractionFlags(Qt.TextSelectableByMouse)
    text.setFont(script_font(16))
    text.setStyleSheet(f"color:{NAVY}; background: white;")
    row.addWidget(text, 1)
    return w


def support_panel() -> QFrame:
    """The developer's poster, the LINE QR and number, free use and the
    account to support him -- the same as the WANICNSURVEY start page."""
    box = QFrame()
    box.setObjectName("Support")
    box.setStyleSheet("QFrame#Support { background: white; border: 1px solid #D9D4C7; border-radius: 8px; }"
                      "QFrame#Support QLabel { background: white; }")
    col = QVBoxLayout(box)
    col.setContentsMargins(12, 12, 12, 12)
    col.setSpacing(6)
    photo = QLabel()
    pix = QPixmap(asset("developer.jpg"))
    if not pix.isNull():
        pm = pix.scaledToWidth(262, Qt.SmoothTransformation)
        photo.setPixmap(pm)
        photo.setFixedSize(pm.size())
    col.addWidget(photo, 0, Qt.AlignHCenter)
    col.addWidget(contact_row())
    # «โปรแกรมใช้ได้ฟรี ไม่มีค่าลิขสิทธิ์» left out from the new version on (owner 20 Dec)
    info = QLabel(f"<div style='color:{NAVY}; font-size:12px'>สนใจสนับสนุนผู้พัฒนา สามารถทำได้ที่<br>"
                  f"<b>{BANK}</b><br>ชื่อบัญชี <b>{ACCOUNT_NAME}</b><br>"
                  f"เลขที่บัญชี <b style='font-size:15px'>{ACCOUNT_NO}</b><br>บัญชีออมทรัพย์</div>")
    info.setAlignment(Qt.AlignCenter)
    info.setWordWrap(True)
    info.setTextInteractionFlags(Qt.TextSelectableByMouse)
    col.addWidget(info)
    copy = QPushButton("คัดลอกเลขที่บัญชี")
    copy.setCursor(Qt.PointingHandCursor)
    copy.setStyleSheet(f"QPushButton {{ background:{BRASS}; color:white; border:none; border-radius:6px;"
                       " padding:6px 12px; } QPushButton:hover { background:#B08A36; }")

    def _copy():
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(ACCOUNT_NO.replace("-", ""))
        copy.setText("คัดลอกแล้ว ✓")
    copy.clicked.connect(_copy)
    col.addWidget(copy)
    thanks = QLabel("ขอบคุณที่ใช้งานและสนับสนุนครับ")
    thanks.setAlignment(Qt.AlignCenter)
    thanks.setStyleSheet("font-size:11px; color:#55657A;")
    col.addWidget(thanks)
    user = user_box()
    if user is not None:
        col.addWidget(user)
    return box


def user_box(lic: "license.License | None" = None) -> QFrame | None:
    """ผู้ใช้งานเครื่องนี้ -- the same box as under the WANICNSURVEY support panel (owner, 9 Dec
    «เพิ่มเติมจุดนี้ ให้เหมือน wanicnsurvey»): who is signed in, หมายเลขเครื่อง, the e-mail and the
    developer's password, «จำ» and «ลงชื่อใช้งาน»."""
    try:
        lic = lic or license.License()
        lic.machine
    except Exception:                                 # noqa: BLE001 -- never block the start page
        return None
    from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLineEdit
    box = QFrame()
    box.setObjectName("userBox")
    box.setStyleSheet("QFrame#userBox { background: #EFF6FF; border: 1px solid #BFDBFE; border-radius: 8px; }"
                      "QFrame#userBox QLabel { background: transparent; color: #0F2A44; }"
                      "QFrame#userBox QLineEdit { background: white; color: #0F2A44; border: 1px solid #C9CED6;"
                      " border-radius: 5px; padding: 3px 6px; font-size: 13px; }"
                      "QFrame#userBox QCheckBox { background: transparent; color: #0F2A44; font-size: 13px; }"
                      "QFrame#userBox QCheckBox::indicator { width: 14px; height: 14px; border: 1px solid #64748B;"
                      " border-radius: 3px; background: white; }"
                      "QFrame#userBox QCheckBox::indicator:checked { background: #1D4ED8; border-color: #1D4ED8; }")
    lay = QVBoxLayout(box)
    lay.setContentsMargins(10, 8, 10, 8)
    lay.setSpacing(4)
    who = QLabel()
    who.setObjectName("userWho")
    who.setAlignment(Qt.AlignCenter)
    who.setWordWrap(True)
    who.setTextInteractionFlags(Qt.TextSelectableByMouse)
    lay.addWidget(who)
    email = QLineEdit(lic.user)
    email.setObjectName("userEmail")
    email.setPlaceholderText("ผู้ใช้ (อีเมล)")
    lay.addWidget(email)
    pw = QLineEdit(lic.saved_password)
    pw.setObjectName("userPassword")
    pw.setEchoMode(QLineEdit.Password)
    pw.setPlaceholderText("รหัสผ่าน (จากผู้พัฒนา)")
    lay.addWidget(pw)
    row = QHBoxLayout()
    keep = QCheckBox("จำ")
    keep.setObjectName("userKeep")
    keep.setChecked(lic.remember or not lic.user)
    row.addWidget(keep)
    row.addStretch(1)
    go = QPushButton("ลงชื่อใช้งาน")
    go.setObjectName("userSignIn")
    go.setCursor(Qt.PointingHandCursor)
    go.setStyleSheet(f"QPushButton {{ background: {BRASS}; color: white; border: none; border-radius: 6px;"
                     " padding: 0 10px; min-height: 28px; font-size: 13px; }")
    row.addWidget(go)
    lay.addLayout(row)
    note = QLabel()
    note.setObjectName("userNote")
    note.setWordWrap(True)
    note.setAlignment(Qt.AlignCenter)
    lay.addWidget(note)

    def show(msg: str = "", bad: bool = False) -> None:
        mark = "✓ " if lic.signed_in else ""
        who.setText(f"<b style='font-size:14px; color:{'#15803D' if lic.signed_in else '#B45309'}'>"
                    f"{mark}{license.user_text(lic)}</b><br>"
                    f"<span style='font-size:12px'>หมายเลขเครื่อง <b>{lic.machine}</b></span>")
        n = lic.request_n
        note.setText(msg or "แจ้งอีเมลและหมายเลขเครื่องแก่ผู้พัฒนา เพื่อขอรหัสผ่าน "
                            + (f"(ต่ออายุครั้งที่ {n})" if n else "(ลงทะเบียน ครั้งที่ 0)")
                            + " — ใช้ได้กับเครื่องนี้เครื่องเดียว")
        note.setStyleSheet(f"font-size: 11px; color: {'#DC2626' if bad else '#55657A'};")

    def sign() -> str:
        res = lic.sign_in(email.text(), pw.text(), keep.isChecked())
        if res == "renewed":
            show(f"ต่ออายุแล้ว ใช้ได้ถึง {license.thai_date(lic.until)}")
        elif res == "signed":
            show(f"ลงทะเบียนผู้ใช้บนเครื่องนี้แล้ว · ใช้ได้ถึง {license.thai_date(lic.until)}")
        else:
            show(license.SIGN_IN_ERRORS[res], True)
        return res

    def keep_changed(on) -> None:
        if not on and lic.remember:
            lic.forget()
    go.clicked.connect(sign)
    pw.returnPressed.connect(sign)
    keep.toggled.connect(keep_changed)
    box.sign_in = sign
    show()
    return box


class ExpiredDialog(QDialog):
    """A year is up (or 30 days before): the same window as WANICNSURVEY 2D/3D (owner, 9 Dec «เมื่อครบ 1 ปี
    ให้แจ้งผู้ใช้ทราบและขอรหัสผ่านจากเวนิช เหมือนกับ Wanicnsurvey ทุกประการ») -- the e-mail and
    หมายเลขเครื่อง to send the developer, his password, «จำ»."""

    def __init__(self, lic: "license.License", parent=None, warning: bool = False):
        super().__init__(parent)
        self.lic = lic
        self.setWindowTitle(f"{APP_NAME} — " + ("ใกล้หมดอายุการใช้งาน" if warning else "หมดอายุการใช้งาน"))
        self.setWindowIcon(QIcon(asset("logo.ico")))
        self.setFixedWidth(540)
        self.setStyleSheet("QDialog, QLabel, QCheckBox { background: white; color: #0F2A44; font-size: 11pt; }"
                           "QLineEdit { background:white; color:#0F2A44; border:1px solid #C9CED6;"
                           " border-radius:5px; padding:5px; font-size:13pt; }")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 18)
        logo = QLabel()
        logo.setPixmap(logo_pixmap(64))
        logo.setAlignment(Qt.AlignCenter)
        lay.addWidget(logo)
        head = (f"อายุการใช้งานจะหมดในอีก {lic.days_left} วัน (วันที่ {license.thai_date(lic.until)})"
                if warning else "ใช้ได้เฉพาะเครื่องที่ลงทะเบียนไว้" if lic.elsewhere else "หมดอายุการใช้งาน")
        title = QLabel(head)
        title.setAlignment(Qt.AlignCenter)
        title.setWordWrap(True)
        title.setStyleSheet(f"font-size:17pt; font-weight:bold; color:{'#B45309' if warning else '#DC2626'};")
        title.ensurePolished()
        title.setMinimumHeight(int(title.heightForWidth(540 - 48) * 1.2) + 8)
        lay.addWidget(title)
        msg = QLabel(f"โปรแกรม {APP_NAME} ใช้งานได้ครั้งละ 1 ปี นับจากวันที่เริ่มใช้งาน "
                     "(ติดตั้งทับหรือติดตั้งใหม่ ยังนับต่อเนื่อง) "
                     + ("เมื่อครบกำหนด โปรแกรมจะหยุดทำงาน " if warning else "")
                     + "หากต้องการใช้งานต่อ กรุณาแจ้ง<b>อีเมล</b>และ<b>หมายเลขเครื่อง</b>ด้านล่างแก่ผู้พัฒนา "
                     "เพื่อขอ<b>รหัสผ่าน</b> — อีเมล หมายเลขเครื่อง และรหัสผ่าน ใช้ได้กับเครื่องนี้เครื่องเดียว "
                     "รหัสผ่านใช้ได้ 1 ปี (ต่ออายุได้ปีละ 1 ครั้ง) เมื่อครบกำหนดต้องขอใหม่ทุกปี")
        msg.setWordWrap(True)
        msg.setAlignment(Qt.AlignCenter)
        msg.ensurePolished()
        msg.setMinimumHeight(int(msg.heightForWidth(540 - 48) * 1.3) + 16)
        lay.addWidget(msg)
        idl = QLabel(f"หมายเลขเครื่อง<br><b style='font-size:20pt; color:#1D4ED8'>{lic.machine}</b><br>"
                     f"ครั้งที่ต่ออายุ <b>{lic.request_n}</b>")
        idl.setObjectName("machineLabel")
        idl.setAlignment(Qt.AlignCenter)
        idl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        idl.setStyleSheet("background:#EFF6FF; border:1px solid #BFDBFE; border-radius:8px; padding:8px;")
        lay.addWidget(idl)
        mrow = QHBoxLayout()
        mrow.addStretch(1)
        cp = QPushButton("📋 คัดลอก")
        cp.setToolTip("คัดลอกอีเมล หมายเลขเครื่อง และครั้งที่ต่ออายุ เพื่อส่งให้ผู้พัฒนาทาง LINE")

        def _copy():
            QApplication.clipboard().setText(license.request_text(lic, self.user.text()))
            cp.setText("✓ คัดลอกแล้ว")
        cp.clicked.connect(_copy)
        mrow.addWidget(cp)
        mrow.addStretch(1)
        lay.addLayout(mrow)
        lay.addWidget(contact_row())
        lay.addWidget(QLabel("ผู้ใช้ (อีเมล):"))
        self.user = QLineEdit(lic.user)
        self.user.setPlaceholderText("name@example.com")
        lay.addWidget(self.user)
        lay.addWidget(QLabel("รหัสผ่าน (จากผู้พัฒนา):"))
        self.code = QLineEdit(lic.saved_password)
        self.code.setEchoMode(QLineEdit.Password)
        self.code.setPlaceholderText("รหัสผ่านที่ได้รับ")
        lay.addWidget(self.code)
        from PySide6.QtWidgets import QCheckBox
        self.keep = QCheckBox("จำผู้ใช้และรหัสผ่าน")
        self.keep.setChecked(lic.remember or not lic.user)
        lay.addWidget(self.keep)
        self.error = QLabel("")
        self.error.setWordWrap(True)
        self.error.setStyleSheet("color:#DC2626;")
        lay.addWidget(self.error)
        row = QHBoxLayout()
        ok = QPushButton("ยืนยันรหัสผ่าน")
        ok.setStyleSheet("background:#C9A14A; color:white; border:none; border-radius:6px; padding:7px 14px;")
        ok.clicked.connect(self.try_code)
        row.addWidget(ok)
        later = QPushButton("ใช้งานต่อ" if warning else "ปิดโปรแกรม")
        later.clicked.connect(self.reject)
        row.addWidget(later)
        lay.addLayout(row)
        self.code.returnPressed.connect(self.try_code)

    def try_code(self):
        lic = self.lic
        if not self.user.text().strip() and lic.renew(self.code.text()):     # the older code of 2027.4.x
            QMessageBox.information(self, APP_NAME, f"ต่ออายุแล้ว ใช้งานได้ถึงวันที่ {license.thai_date(lic.until)}")
            self.accept()
            return
        res = lic.sign_in(self.user.text(), self.code.text(), self.keep.isChecked())
        if res in ("renewed", "signed") and not lic.expired:
            QMessageBox.information(self, APP_NAME, (
                f"ต่ออายุแล้ว ใช้งานได้ถึงวันที่ {license.thai_date(lic.until)}"
                " — เมื่อครบกำหนด กรุณาขอรหัสผ่านใหม่สำหรับปีถัดไป") if res == "renewed" else
                f"ลงทะเบียนผู้ใช้ {lic.user} บนเครื่องนี้แล้ว ใช้งานได้ถึงวันที่ {license.thai_date(lic.until)}")
            self.accept()
        elif res in ("renewed", "signed"):
            self.error.setText(f"รหัสผ่านนี้เป็นของปีปัจจุบัน — กรุณาขอรหัสผ่านต่ออายุ ครั้งที่ {lic.request_n}")
        else:
            self.error.setText(license.SIGN_IN_ERRORS[res])


class LicenseDialog(QDialog):
    """อายุการใช้งาน: everything about this installation's year, and the place to type a renewal code
    at any time (before the year is up the new year starts from the old end — no day is lost)."""

    def __init__(self, lic: "license.License", parent=None):
        super().__init__(parent)
        self.lic = lic
        self.setWindowTitle(f"{APP_NAME} — อายุการใช้งาน")
        self.setWindowIcon(QIcon(asset("logo.ico")))
        self.setMinimumWidth(500)
        self.setStyleSheet("QDialog, QLabel { background: white; color: #0F2A44; }"
                           "QLineEdit { background:white; color:#0F2A44; border:1px solid #C9CED6; border-radius:5px;"
                           " padding:5px; font-size:13pt; }"
                           "QPushButton { background:#EEF2F8; color:#0F2A44; border:1px solid #C9CED6;"
                           " border-radius:6px; padding:6px 12px; }")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 18, 24, 16)
        logo = QLabel()
        logo.setPixmap(logo_pixmap(64))
        logo.setAlignment(Qt.AlignCenter)
        lay.addWidget(logo)
        self.head = QLabel()
        self.head.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.head)
        from PySide6.QtWidgets import QGridLayout
        box = QWidget()
        self.grid = QGridLayout(box)
        self.grid.setContentsMargins(4, 6, 4, 6)
        self.grid.setVerticalSpacing(6)
        self.values = {}
        for r, key in enumerate(("หมายเลขเครื่อง", "ผู้ใช้", "เริ่มใช้งาน", "ใช้งานได้ถึง", "ต่ออายุแล้ว", "ครั้งที่ต่ออายุถัดไป",
                                 "รหัสติดตั้ง", "รุ่นโปรแกรม")):
            k = QLabel(key)
            k.setStyleSheet("color:#555;")
            v = QLabel()
            v.setTextInteractionFlags(Qt.TextSelectableByMouse)
            for w_ in (k, v):
                w_.setMinimumHeight(34 if key == "หมายเลขเครื่อง" else 26)
            self.grid.addWidget(k, r, 0)
            self.grid.addWidget(QLabel(":"), r, 1)
            self.grid.addWidget(v, r, 2)
            self.values[key] = v
        self.grid.setColumnStretch(2, 1)
        lay.addWidget(box)
        copy = QPushButton("📋 คัดลอกอีเมลและหมายเลขเครื่อง")
        copy.clicked.connect(self._copy)
        lay.addWidget(copy, 0, Qt.AlignLeft)
        note = QLabel("โปรแกรมใช้งานได้ครั้งละ 1 ปี (365 วัน) · เตือนล่วงหน้า 30 วัน · ต่ออายุครั้งละ 1 ปี "
                      "ต่อก่อนหมดอายุได้โดยไม่เสียวันที่เหลือ — แจ้งอีเมลและหมายเลขเครื่องแก่ผู้พัฒนา เพื่อขอรหัสผ่าน "
                      "ใช้ได้กับเครื่องนี้เครื่องเดียว")
        note.setWordWrap(True)
        note.setStyleSheet("color:#555;")
        lay.addWidget(note)
        lay.addWidget(contact_row())
        lay.addWidget(QLabel("ผู้ใช้ (อีเมล):"))
        self.user = QLineEdit(lic.user)
        self.user.setPlaceholderText("name@example.com")
        lay.addWidget(self.user)
        lay.addWidget(QLabel("รหัสผ่าน (จากผู้พัฒนา):"))
        self.code = QLineEdit()
        self.code.setEchoMode(QLineEdit.Password)
        self.code.setPlaceholderText("รหัสผ่านที่ได้รับ")
        self.code.returnPressed.connect(self.try_code)
        lay.addWidget(self.code)
        self.error = QLabel("")
        self.error.setStyleSheet("color:#DC2626;")
        lay.addWidget(self.error)
        row = QHBoxLayout()
        ok = QPushButton("ยืนยันรหัสผ่าน")
        ok.setStyleSheet("background:#C9A14A; color:white; border:none; border-radius:6px; padding:7px 14px;")
        ok.clicked.connect(self.try_code)
        row.addWidget(ok)
        row.addStretch(1)
        close = QPushButton("ปิด")
        close.clicked.connect(self.accept)
        row.addWidget(close)
        lay.addLayout(row)
        self.refresh()

    def refresh(self):
        lic = self.lic
        color = {"ใช้งานได้": "#15803D", "ใกล้หมดอายุ": "#B45309"}.get(lic.status, "#DC2626")
        left = f"เหลือ {lic.days_left:,} วัน" if not lic.expired else f"เกินกำหนด {-lic.days_left:,} วัน"
        self.head.setText(f"<span style='font-size:17pt; font-weight:bold; color:{color}'>{lic.status}</span>"
                          f"<br><span style='font-size:13pt'>{left}</span>")
        vals = {"หมายเลขเครื่อง": f"<b style='font-size:14pt'>{lic.machine}</b>",
                "ผู้ใช้": (f"✓ {lic.user}" if lic.signed_in else license.user_text(lic)),
                "เริ่มใช้งาน": license.thai_date(lic.start),
                "ใช้งานได้ถึง": f"<b>{license.thai_date(lic.until)}</b>",
                "ต่ออายุแล้ว": f"{lic.renewals} ครั้ง",
                "ครั้งที่ต่ออายุถัดไป": f"<b>{lic.renewals + 1}</b>",
                "รหัสติดตั้ง": lic.install_id,
                "รุ่นโปรแกรม": VERSION}
        for k, v in vals.items():
            self.values[k].setText(v)

    def text(self) -> str:
        return " ".join(v.text() for v in self.values.values())

    def _copy(self):
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(license.request_text(self.lic, self.user.text()))
        self.error.setStyleSheet("color:#15803D;")
        self.error.setText("คัดลอกอีเมลและหมายเลขเครื่องแล้ว")

    def try_code(self):
        lic = self.lic
        if not self.user.text().strip():
            res = "renewed" if lic.renew(self.code.text()) else "email"     # the older code of 2027.4.x
        else:
            res = lic.sign_in(self.user.text(), self.code.text(), True)
        if res in ("renewed", "signed"):
            self.code.clear()
            self.error.setStyleSheet("color:#15803D;")
            self.error.setText(f"ต่ออายุแล้ว ใช้งานได้ถึง {license.thai_date(lic.until)}" if res == "renewed" else
                               f"ลงทะเบียนผู้ใช้บนเครื่องนี้แล้ว · ใช้ได้ถึง {license.thai_date(lic.until)}")
            self.refresh()
        else:
            self.error.setStyleSheet("color:#DC2626;")
            self.error.setText(license.SIGN_IN_ERRORS[res])


class UpdateDialog(QDialog):
    """มีเวอร์ชันใหม่: what is new, a direct download of the installer, and the promise that the
    year of use carries on from the first installation (an update never starts a new year)."""

    def __init__(self, info, lic: "license.License", parent=None):
        super().__init__(parent)
        self.info = info
        self.setWindowTitle(f"{APP_NAME} — มีเวอร์ชันใหม่")
        self.setWindowIcon(QIcon(asset("logo.ico")))
        self.setMinimumWidth(480)
        self.setStyleSheet("QDialog, QLabel, QCheckBox { background: white; color: #0F2A44; }"
                           "QTextBrowser { background:#F6F8FB; color:#0F2A44; border:1px solid #DDE3EA; }"
                           "QPushButton { background:#EEF2F8; color:#0F2A44; border:1px solid #C9CED6;"
                           " border-radius:6px; padding:7px 14px; }")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 18, 24, 16)
        logo = QLabel()
        logo.setPixmap(logo_pixmap(64))
        logo.setAlignment(Qt.AlignCenter)
        lay.addWidget(logo)
        head = QLabel(f"<span style='font-size:17pt; font-weight:bold; color:#1D4ED8'>มีเวอร์ชันใหม่ "
                      f"v{info.latest}</span><br>รุ่นที่ใช้อยู่ v{VERSION}"
                      + (f" · ออกเมื่อ {info.published_th}" if info.published_th else ""))
        head.setAlignment(Qt.AlignCenter)
        lay.addWidget(head)
        if info.notes.strip():
            from PySide6.QtWidgets import QTextBrowser
            notes = QTextBrowser()
            notes.setMarkdown(info.notes)
            notes.setMaximumHeight(170)
            lay.addWidget(notes)
        keep = QLabel(f"✔ อัปเดตแล้วยังใช้งานได้ถึง <b>{license.thai_date(lic.until)}</b> เหมือนเดิม "
                      f"(นับ 1 ปีจากวันที่ติดตั้งครั้งแรก {license.thai_date(lic.start)} ไม่เริ่มนับใหม่) "
                      "· งานและการตั้งค่าที่บันทึกไว้อยู่ครบ")
        keep.setWordWrap(True)
        keep.setStyleSheet("background:#ECFDF5; color:#065F46; border-radius:6px; padding:8px;")
        lay.addWidget(keep)
        how = QLabel("วิธีอัปเดต: กด «ดาวน์โหลดตัวติดตั้ง» → ปิดโปรแกรม → เปิดไฟล์ที่ดาวน์โหลดแล้วกดติดตั้งทับได้เลย")
        how.setWordWrap(True)
        lay.addWidget(how)
        from PySide6.QtWidgets import QCheckBox
        self.skip = QCheckBox(f"ไม่ต้องเตือนรุ่น v{info.latest} อีก")
        lay.addWidget(self.skip)
        row = QHBoxLayout()
        go = QPushButton("⬇ ดาวน์โหลดตัวติดตั้ง")
        go.setStyleSheet("background:#C9A14A; color:white; border:none; border-radius:6px; padding:8px 16px;"
                         " font-weight:bold;")
        go.clicked.connect(self.download)
        row.addWidget(go)
        page = QPushButton("หน้ารายละเอียด")
        page.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(info.url)) if info.url else None)
        row.addWidget(page)
        row.addStretch(1)
        later = QPushButton("ภายหลัง")
        later.clicked.connect(self.reject)
        row.addWidget(later)
        lay.addLayout(row)

    def download(self):
        url = self.info.installer_url or self.info.url
        if url:
            QDesktopServices.openUrl(QUrl(url))
        self.accept()


def license_badge_text(lic: "license.License") -> tuple:
    """(text, colour) of the badge in the top bar."""
    if lic.elsewhere:
        return "🔑 ใช้ได้เฉพาะเครื่องที่ลงทะเบียน", "#DC2626"
    if lic.expired:
        return "🔑 หมดอายุการใช้งาน", "#DC2626"
    color = "#B45309" if lic.days_left <= license.WARN_DAYS else "#15803D"
    return f"🔑 ใช้ได้ถึง {license.thai_date(lic.until, short=True)} · เหลือ {lic.days_left:,} วัน", color


def check_license(parent=None, lic: "license.License | None" = None) -> bool:
    """False when the year is up and no renewal code was given."""
    lic = lic or license.License()
    if lic.expired:
        return ExpiredDialog(lic, parent).exec() == QDialog.Accepted
    if lic.days_left <= license.WARN_DAYS:
        ExpiredDialog(lic, parent, warning=True).exec()
    return True


# -- the main window ----------------------------------------------------------------

@dataclass
class OpenFile:
    path: str
    doc: "pymupdf.Document"
    dirty: bool = False
    page: int = 0
    measurements: list = field(default_factory=list)

    @property
    def name(self) -> str:
        return Path(self.path).name


def _swatch(color: str) -> QIcon:
    """A round dot of the theme's colour for its button."""
    from PySide6.QtGui import QColor, QPainter
    pm = QPixmap(28, 28)
    pm.fill(Qt.transparent)
    g = QPainter(pm)
    g.setRenderHint(QPainter.Antialiasing)
    g.setPen(QColor("#ffffff"))
    g.setBrush(QColor(color))
    g.drawEllipse(3, 3, 22, 22)
    g.end()
    return QIcon(pm)


def _pills(pills: dict, on: str) -> None:
    for key, b in pills.items():
        b.setProperty("on", key == on)
        b.style().unpolish(b)
        b.style().polish(b)


def _button(text: str, icon: str, tip: str, checkable=False) -> QToolButton:
    b = QToolButton()
    b.setText(f"{icon}\n{text}")
    b.setToolTip(tip)
    b.setCheckable(checkable)
    b.setToolButtonStyle(Qt.ToolButtonTextOnly)
    b.setMinimumHeight(52)
    return b


class MainWindow(QMainWindow):
    def __init__(self, user: str = "Wanicn"):
        super().__init__()
        self.user = user
        self.files: list[OpenFile] = []
        self.current: OpenFile | None = None
        self.scale = measure.Scale.ratio(100)
        self.settings = QSettings("WANICNSURVEY", APP_NAME)
        self.usage = usage.Usage(user=user)
        self.usage.record("เข้าสู่ระบบ")
        self.setWindowTitle(f"{APP_NAME} — {VERSION}")
        self.setWindowIcon(QIcon(asset("logo.ico")))
        self.resize(1360, 860)
        self.setAcceptDrops(True)
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._top_bar())
        self.tool_rows = QWidget()
        rows = QVBoxLayout(self.tool_rows)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(0)
        rows.addWidget(self._file_row())
        rows.addWidget(self._measure_row())
        root.addWidget(self.tool_rows)
        split = QSplitter()
        self.left = self._left_panel()
        self.right = self._right_panel()
        split.addWidget(self.left)
        split.addWidget(self._centre())
        split.addWidget(self.right)
        split.setSizes([250, 820, 300])
        split.setStretchFactor(1, 1)
        root.addWidget(split, 1)
        self.setCentralWidget(central)
        self.status = self.statusBar()
        self.set_tool("pan")
        self.apply_theme(themes.from_launcher() or self.settings.value("theme", themes.DEFAULT))
        from . import lang
        self.set_lang(lang.current())
        self.status.showMessage(f"ยินดีต้อนรับ คุณ {user} · {TOOLS['pan']}")
        QTimer.singleShot(400, self.check_updates)
        from PySide6.QtGui import QKeySequence, QShortcut
        QShortcut(QKeySequence.Print, self, activated=lambda: self._safe(self.print_current))

    # -- building
    def _top_bar(self):
        from .fit import FlowLayout
        bar = QFrame()
        bar.setObjectName("TopBar")
        lay = FlowLayout(bar, 0, 6, 4)
        lay.setContentsMargins(10, 6, 10, 6)
        self.menu_btn = QPushButton("☰ เมนู")
        self.menu_btn.setToolTip("ซ่อน/แสดงแถบเครื่องมือ")
        self.menu_btn.clicked.connect(lambda: self.tool_rows.setVisible(not self.tool_rows.isVisible()))
        lay.addWidget(self.menu_btn)
        logo = QLabel()
        logo.setPixmap(logo_pixmap(44))
        lay.addWidget(logo)
        titles = QWidget()
        titles.setStyleSheet("background:transparent;")
        col = QVBoxLayout(titles)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        t = QLabel(APP_NAME)
        t.setObjectName("Title")
        col.addWidget(t)
        self.subtitle = QLabel("ยังไม่ได้เปิดไฟล์")
        self.subtitle.setObjectName("Subtitle")
        col.addWidget(self.subtitle)
        lay.addWidget(titles)
        self.lic_btn = QPushButton()
        self.lic_btn.setToolTip("อายุการใช้งาน หมายเลขเครื่อง และต่ออายุการใช้งาน")
        self.lic_btn.clicked.connect(self.open_license)
        lay.addWidget(self.lic_btn)
        self._show_license()
        self.stats = QLabel("📊 ดาวน์โหลดสะสม — ")
        self.stats.setToolTip("จำนวนครั้งที่ดาวน์โหลดตัวติดตั้งจากหน้า Releases")
        lay.addWidget(self.stats)
        self.update_btn = QPushButton("⬇ มีเวอร์ชันใหม่")
        self.update_btn.setObjectName("Primary")
        self.update_btn.hide()
        self.update_btn.clicked.connect(self.open_update)
        lay.addWidget(self.update_btn)
        pb = QPushButton("🏗 ปรับลดราคา ว651 · ว124 · ว78")
        pb.setToolTip("รับใบแจ้งปริมาณงาน (ตารางคำนวณ / เอกสาร / PDF) → ราคากลาง ราคาเสนอ → "
                      "รายงาน ว651 ปรับลดราคา · ว124 แผนการทำงาน · ว78 แผนการใช้พัสดุในประเทศ")
        pb.clicked.connect(lambda: self._safe(self.open_procure, "ปรับลดราคา ว651/ว124/ว78"))
        lay.addWidget(pb)
        cb = QPushButton("📜 หนังสือรับรองผลงาน")
        cb.setToolTip("ออกหนังสือรับรองผลงานก่อสร้าง ตามแบบที่กรมบัญชีกลางกำหนด — กรอกเอง หรือดึงข้อมูลจากงาน ว651 "
                      "แล้วบันทึก PDF / Word / พิมพ์")
        cb.clicked.connect(lambda: self._safe(self.open_certify, "หนังสือรับรองผลงานก่อสร้าง"))
        lay.addWidget(cb)
        bq = QPushButton("📐 ถอดแบบตาม BOQ")
        bq.setToolTip("อ่านแบบ PDF ที่เปิดอยู่ทั้งชุด (สถาปัตย์ โครงสร้าง ไฟฟ้า สุขาภิบาล …) → CSV แบบ ปร.1 "
                      "แยกงานอาคาร งานทาง งานชลประทาน พร้อมรายงานแผ่นที่อ่านไม่ได้/ไม่ชัด")
        bq.clicked.connect(lambda: self._safe(self.open_boq, "ถอดแบบตาม BOQ"))
        lay.addWidget(bq)
        ub = QPushButton("📊 สถิติการใช้งาน")
        ub.setToolTip("สถิติการใช้งานทุกเมนู รายวัน รายสัปดาห์ รายเดือน รายปี และออกรายงาน")
        ub.clicked.connect(lambda: self._safe(lambda: UsageDialog(self, self.usage).exec()))
        lay.addWidget(ub)
        for text, fn in (("▤ แผงไฟล์", lambda: self.left.setVisible(not self.left.isVisible())),
                         ("▥ แผงวัด", lambda: self.right.setVisible(not self.right.isVisible()))):
            b = QPushButton(text)
            b.clicked.connect(fn)
            lay.addWidget(b)
        # ธีม 5 แบบ และ ไทย/EN เป็นปุ่มกลม แบบหน้าเริ่มต้น WANICNSURVEY
        lay.addWidget(QLabel("ธีม"))
        self.theme_pills = {}
        for name, c in themes.THEMES.items():
            b = QPushButton(name)
            b.setObjectName("pill")
            b.setCursor(Qt.PointingHandCursor)
            b.setIcon(_swatch(c["accent"]))
            b.clicked.connect(lambda _=False, n=name: self.apply_theme(n))
            self.theme_pills[name] = b
            lay.addWidget(b)
        from . import lang
        self.lang_pills = {}
        for code, label in lang.LANGS:
            b = QPushButton(label)
            b.setObjectName("pill")
            b.setProperty("_th_text", label)             # never translated
            b.setMinimumWidth(54)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=code: self.set_lang(k))
            self.lang_pills[code] = b
            lay.addWidget(b)
        who = QLabel(f"👤 {self.user}")
        lay.addWidget(who)
        return bar

    def _row(self, buttons):
        """A tool row that wraps onto a second line when the window is narrow (never past its edge)."""
        from .fit import FlowLayout
        row = QFrame()
        row.setObjectName("ToolRow")
        lay = FlowLayout(row, 0, 2, 2)
        lay.setContentsMargins(8, 2, 8, 2)
        for b in buttons:
            if b is None:
                sep = QFrame()
                sep.setFrameShape(QFrame.VLine)
                sep.setFixedHeight(40)
                lay.addWidget(sep)
            else:
                lay.addWidget(b)
        return row

    def _file_row(self):
        spec = [("เปิดไฟล์", "📂", "เปิดไฟล์ PDF, ไฟล์เขียนแบบ (.dxf .dwg .svg) รูปภาพแบบ หรืองานวัด .json", self.open_files),
                ("นำเข้าแบบ", "📐", "นำเข้าไฟล์เขียนแบบ .dxf / .dwg / .svg หรือรูปภาพแบบ แล้ววัดได้ทันทีตามสเกล",
                 self.import_cad),
                ("พิมพ์", "🖨", "พิมพ์เอกสารไปที่เครื่องพิมพ์ (Ctrl+P)", self.print_current),
                ("บันทึก", "💾", "บันทึกไฟล์ PDF ที่แก้ไข (ลบ/หมุนหน้า)", self.save_file),
                ("บันทึกเป็น", "🗂", "บันทึก PDF เป็นไฟล์ใหม่", self.save_as),
                ("บันทึกงานวัด", "📝", "บันทึกรายการวัดทั้งหมดเป็นไฟล์ .json", self.save_measurements),
                None,
                ("รวมไฟล์", "🧩", "รวมหลายไฟล์ PDF เป็นไฟล์เดียว", self.combine),
                ("บีบอัด", "🗜", "บีบอัด PDF: คุณภาพสูง / กลาง / ต่ำ", self.compress),
                ("ลบหน้า", "✂", "ลบหน้าที่เลือก", self.delete_pages),
                ("หมุนหน้า", "⟳", "หมุนหน้า 90°", self.rotate_page),
                ("ลบไฟล์", "🗑", "ปิดไฟล์ออกจากรายการ หรือลบไฟล์ทิ้ง", self.delete_file),
                None,
                ("ส่งออกตารางคำนวณ", "📊", "ข้อความและตารางในเอกสารเป็นไฟล์ตารางคำนวณ (.xlsx)", lambda: self.export("xlsx")),
                ("ส่งออกตารางข้อมูล", "🧾", "ข้อความและตารางในเอกสารเป็นไฟล์ข้อมูลคั่นด้วยจุลภาค (.csv)", lambda: self.export("csv")),
                ("ส่งออกเอกสาร", "📄", "ข้อความและตารางในเอกสารเป็นไฟล์เอกสาร (.docx)", lambda: self.export("docx"))]
        buttons = []
        for item in spec:
            if item is None:
                buttons.append(None)
                continue
            text, icon, tip, fn = item
            b = _button(text, icon, tip)
            b.clicked.connect(lambda _=False, f=fn, t=text: self._safe(f, t))
            buttons.append(b)
        return self._row(buttons)

    def _measure_row(self):
        self.tool_buttons = {}
        buttons = []
        for key, text, icon in (("pan", "เลื่อน", "✋"), ("scale", "ตั้งสเกล", "📏"),
                                ("length", "วัดความยาว", "↔"), ("area", "คิดพื้นที่", "⬠"),
                                ("count", "นับจำนวน", "✔"), ("edit", "แก้ไขข้อความและรูปภาพ", "✎")):
            b = _button(text, icon, TOOLS[key], checkable=True)
            b.clicked.connect(lambda _=False, k=key: self.set_tool(k))
            self.tool_buttons[key] = b
            buttons.append(b)
        from PySide6.QtWidgets import QMenu
        self.shape_btn = _button("รูปทรง ▾", "⬚", "เมนูรูปทรงยึดตามเส้นแบบ: สี่เหลี่ยม · วงกลม · สามเหลี่ยม · "
                                 "อ่านรูปทรงจากแบบ (คลิกในรูปแล้วอ่านขนาดให้ทันที)", checkable=True)
        menu = QMenu(self.shape_btn)
        self.shape_names = {"auto": ("อ่านรูปทรงจากแบบ (คลิกในรูป)", "🎯"), "rect": ("สี่เหลี่ยม", "▭"),
                            "circle": ("วงกลม", "◯"), "tri": ("สามเหลี่ยม", "△")}
        for key, (name, icon) in self.shape_names.items():
            act = menu.addAction(f"{icon}  {name}")
            act.setToolTip(TOOLS[key])
            act.triggered.connect(lambda _=False, k=key: self.set_tool(k))
        self.shape_btn.setMenu(menu)
        self.shape_btn.setPopupMode(QToolButton.InstantPopup)
        buttons.append(self.shape_btn)
        self.snap_btn = _button("ยึดจุด", "🧲", "ยึดจุดปลาย จุดกึ่งกลาง จุดตัด จุดศูนย์กลาง และบนเส้นของแบบ\n"
                                "เปิด/ปิด: F3 · กด Shift ค้างไว้ = คลิกอิสระชั่วคราว", checkable=True)
        self.snap_btn.setChecked(True)
        self.snap_btn.clicked.connect(self.toggle_snap)
        buttons.append(self.snap_btn)
        rep = _button("รายงานงานวัด", "📈", "รายงานงานวัดเป็นไฟล์ตารางคำนวณ (.xlsx) หรือ .csv")
        rep.clicked.connect(lambda: self._safe(self.report, "รายงานงานวัด"))
        buttons += [rep, None]
        for text, icon, fn in (("ย่อ", "➖", lambda: self.zoom_by(1 / 1.25)),):
            b = _button(text, icon, "ย่อ")
            b.clicked.connect(fn)
            buttons.append(b)
        self.zoom_label = QLabel("100%")
        self.zoom_label.setMinimumWidth(52)
        self.zoom_label.setAlignment(Qt.AlignCenter)
        self.zoom_label.setStyleSheet("font-weight:bold;font-size:11pt;background:transparent;")
        buttons.append(self.zoom_label)
        for text, icon, tip, fn in (("ขยาย", "➕", "ขยาย", lambda: self.zoom_by(1.25)),
                                    ("พอดีจอ", "⛶", "ย่อ/ขยายให้พอดีหน้าจอ", self.fit),
                                    ("โมเดล 3 มิติ", "🧊", "ดูและหมุนโมเดล 3 มิติ", self.show_3d)):
            b = _button(text, icon, tip)
            b.clicked.connect(fn)
            buttons.append(b)
        return self._row(buttons)

    def _left_panel(self):
        w = QFrame()
        w.setObjectName("Side")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(6, 6, 6, 6)
        head = QHBoxLayout()
        h = QLabel("ไฟล์ที่เปิดอยู่")
        h.setObjectName("Head")
        head.addWidget(h)
        head.addStretch(1)
        add = QPushButton("+ เพิ่ม")
        add.clicked.connect(lambda: self._safe(self.open_files))
        head.addWidget(add)
        lay.addLayout(head)
        self.file_list = QListWidget()
        self.file_list.currentRowChanged.connect(self.select_file)
        lay.addWidget(self.file_list, 1)
        h = QLabel("หน้า")
        h.setObjectName("Head")
        lay.addWidget(h)
        self.page_list = QListWidget()
        self.page_list.setViewMode(QListWidget.IconMode)
        self.page_list.setIconSize(QSize(96, 120))
        self.page_list.setResizeMode(QListWidget.Adjust)
        self.page_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.page_list.currentRowChanged.connect(self.select_page)
        lay.addWidget(self.page_list, 2)
        return w

    def _centre(self):
        self.tabs = QTabWidget()
        # PDF tab: an empty state until a file is open
        self.pdf_stack = QStackedWidget()
        empty = QWidget()
        e = QVBoxLayout(empty)
        e.addStretch(1)
        logo = QLabel()
        logo.setPixmap(logo_pixmap(110))
        logo.setAlignment(Qt.AlignCenter)
        e.addWidget(logo)
        t = QLabel("ลากไฟล์ PDF มาวางที่นี่")
        t.setAlignment(Qt.AlignCenter)
        t.setStyleSheet("font-size:16pt;font-weight:bold;background:transparent;")
        e.addWidget(t)
        s = QLabel("หรือกดปุ่มด้านล่างเพื่อเปิดไฟล์ (เปิดได้หลายไฟล์พร้อมกัน)")
        s.setAlignment(Qt.AlignCenter)
        s.setStyleSheet("background:transparent;")
        e.addWidget(s)
        b = QPushButton("📂 เปิดไฟล์ PDF")
        b.setObjectName("Primary")
        b.setFixedWidth(200)
        b.clicked.connect(lambda: self._safe(self.open_files))
        e.addWidget(b, 0, Qt.AlignCenter)
        e.addStretch(2)
        self.pdf_stack.addWidget(empty)
        self.scroll = QScrollArea()
        self.scroll.setAlignment(Qt.AlignCenter)
        self.canvas = PdfCanvas()
        self.canvas.finished.connect(self.add_measurement)
        self.canvas.shapeFinished.connect(self.add_shape)
        self.canvas.shapeMissed.connect(lambda: self.status.showMessage(
            "ไม่พบรูปปิดรอบจุดที่คลิก — ลองคลิกให้อยู่ภายในเส้นขอบ หรือใช้ สี่เหลี่ยม/วงกลม/สามเหลี่ยม", 6000))
        self.canvas.calibrate.connect(self.calibrate)
        self.canvas.zoomRequested.connect(self.zoom_by)
        self.canvas.panBy.connect(self._pan)
        self.canvas.editAt.connect(lambda x, y: self._safe(lambda: self.edit_at((x, y))))
        self.canvas.probe = self.probe
        self.canvas.snapChanged = lambda on: (self.snap_btn.setChecked(on),
                                              self.status.showMessage("ยึดจุด: เปิด" if on else "ยึดจุด: ปิด", 3000))
        self.scroll.setWidget(self.canvas)
        self.pdf_stack.addWidget(self.scroll)
        self.tabs.addTab(self.pdf_stack, "เอกสาร PDF")
        # 3D tab
        w3 = QWidget()
        l3 = QVBoxLayout(w3)
        l3.setContentsMargins(0, 0, 0, 0)
        from .fit import FlowLayout
        row = FlowLayout(None, 0, 4, 4)
        for text, fn in (("📂 เปิดโมเดล (.stl .obj)", self.open_model), ("⟲ หมุนซ้าย", lambda: self.model.rotate(-15)),
                         ("⟳ หมุนขวา", lambda: self.model.rotate(15)), ("⏯ หมุนอัตโนมัติ", self.toggle_spin),
                         ("⌂ มุมมองเริ่มต้น", lambda: self.model.reset_view())):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, f=fn: self._safe(f))
            row.addWidget(b)
        row.addStretch(1)
        l3.addLayout(row)
        self.model = ModelView()
        l3.addWidget(self.model, 1)
        self.spin = QTimer(self)
        self.spin.timeout.connect(lambda: self.model.rotate(1.5))
        self.tabs.addTab(w3, "โมเดล 3 มิติ")
        from .docedit import DocEditor
        from .sheet import SheetEditor
        self.doc_editor = DocEditor(asset, self.usage.record)
        self.sheet = SheetEditor(self.doc_editor.family, self.usage.record)
        self.office_tabs = []
        for widget, name in ((self.doc_editor, "สร้างเอกสาร"), (self.sheet, "ตารางคำนวณ")):
            wrap = QScrollArea()                    # a small screen scrolls the tab, not past the window
            wrap.setWidgetResizable(True)
            wrap.setFrameShape(QFrame.NoFrame)
            wrap.setWidget(widget)
            self.office_tabs.append(wrap)
            self.tabs.addTab(wrap, name)
        self.tabs.currentChanged.connect(self._tab_changed)
        return self.tabs

    def _right_panel(self):
        w = QFrame()
        w.setObjectName("RightSide")
        outer = QScrollArea()
        outer.setWidgetResizable(True)
        outer.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.setMinimumWidth(240)
        outer.setWidget(w)
        lay = QVBoxLayout(w)
        lay.setContentsMargins(8, 6, 8, 6)
        h = QLabel("สเกลแบบ")
        h.setObjectName("Head")
        lay.addWidget(h)
        self.scale_label = QLabel()
        lay.addWidget(self.scale_label)
        row = QHBoxLayout()
        self.scale_combo = QComboBox()
        self.scale_combo.addItem("— เลือกสเกลมาตรฐาน —", 0)
        for n in measure.STANDARD_SCALES:
            self.scale_combo.addItem(f"1:{n}", n)
        row.addWidget(self.scale_combo, 1)
        use = QPushButton("ใช้")
        use.clicked.connect(self.use_scale)
        row.addWidget(use)
        lay.addLayout(row)
        hint = QLabel("สเกล 1:N ใช้ได้เมื่อพิมพ์แบบขนาดจริงของกระดาษ หากแบบถูกย่อ ให้ใช้ปุ่ม "
                      "«ตั้งสเกล» คลิก 2 จุดบนระยะที่รู้ค่า")
        hint.setWordWrap(True)
        hint.setStyleSheet("font-size:8.5pt;background:transparent;")
        lay.addWidget(hint)
        lay.addWidget(QLabel("ชื่อรายการวัดถัดไป (เช่น ผนังก่ออิฐ, พื้นห้องนอน):"))
        self.item_name = QLineEdit()
        self.item_name.setPlaceholderText("ไม่ใส่ก็ได้")
        lay.addWidget(self.item_name)
        h = QLabel("ผลรวม")
        h.setObjectName("Head")
        lay.addWidget(h)
        self.total_label = QLabel("ยังไม่มีรายการวัด")
        self.total_label.setWordWrap(True)
        lay.addWidget(self.total_label)
        head = QHBoxLayout()
        h = QLabel("รายการวัด")
        h.setObjectName("Head")
        head.addWidget(h)
        head.addStretch(1)
        for text, fn in (("ลบรายการ", self.delete_measurement), ("ล้างหน้านี้", self.clear_page)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            head.addWidget(b)
        lay.addLayout(head)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["หน้า", "ประเภท", "รายการ", "ปริมาณ"])
        hh = self.table.horizontalHeader()
        for c in (0, 1, 3):
            hh.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setMinimumHeight(190)
        lay.addWidget(self.table, 1)
        lay.addWidget(support_panel())
        self._show_scale()
        return outer

    def _tab_changed(self, i):
        """The office tabs want the width: the file and measuring panels and the PDF tool rows go away there."""
        self.usage.record(f"เปิดแท็บ {self.tabs.tabText(i)}")
        office = self.tabs.widget(i) in getattr(self, "office_tabs", [])
        for w in (self.left, self.right, self.tool_rows):
            w.setVisible(not office)

    # -- helpers
    def _safe(self, fn, name: str = ""):
        if name:
            self.usage.record(name)
        try:
            fn()
        except Exception as e:                   # shown, never swallowed
            import traceback
            traceback.print_exc()
            QMessageBox.critical(self, APP_NAME, f"ทำงานไม่สำเร็จ:\n{type(e).__name__}: {e}")

    def _show_license(self):
        try:
            text, color = license_badge_text(license.License())
        except OSError:
            text, color = "🔑 อายุการใช้งาน", "#555555"
        self.lic_btn.setText(text)
        self.lic_btn.setStyleSheet(f"QPushButton {{ color:white; background:{color}; border:none; "
                                   f"border-radius:12px; padding:4px 12px; font-weight:bold; }}")

    def open_license(self):
        LicenseDialog(license.License(), self).exec()
        self._show_license()

    def open_procure(self):
        from .procure_view import ProcureDialog
        dlg = ProcureDialog(self.doc_editor.family, self.usage.record, self)
        dlg.exec()

    def open_certify(self, project=None, parent=None):
        from .certify_view import CertDialog
        dlg = CertDialog(project, self.doc_editor.garuda_path, self.usage.record, parent or self,
                         open_in_editor=self.cert_to_editor, family=self.doc_editor.family)
        dlg.exec()
        return dlg.sent

    def cert_to_editor(self, html: str):
        """The certificate on the document tab, to change like any letter and print."""
        ed = self.doc_editor
        ed.page.reset()
        ed._load_garuda()
        ed.page.setHtml(html)
        ed.page.reset()
        ed._load_garuda()
        self.tabs.setCurrentWidget(self.office_tabs[0])

    def open_boq(self):
        f = self._need()
        if not f:
            return
        if not str(f.path).lower().endswith(".pdf"):
            QMessageBox.information(self, APP_NAME, "ถอดแบบตาม BOQ ใช้กับไฟล์แบบ PDF")
            return
        from .boqread_view import BoqDialog
        BoqDialog(f.path, self.usage.record, self).exec()

    def _pan(self, dx, dy):
        h, v = self.scroll.horizontalScrollBar(), self.scroll.verticalScrollBar()
        h.setValue(int(h.value() + dx))
        v.setValue(int(v.value() + dy))

    def _save_path(self, title, name, flt):
        path, _ = QFileDialog.getSaveFileName(self, title, str(Path(self._dir()) / name), flt)
        return path

    def _dir(self):
        return self.settings.value("dir", str(Path.home() / "Documents"))

    def apply_theme(self, name):
        if name not in themes.THEMES:
            name = themes.DEFAULT
        self.setStyleSheet(themes.stylesheet(name))
        c = themes.colors(name)
        self.zoom_label.setStyleSheet(f"font-weight:bold;font-size:11pt;background:transparent;"
                                      f"color:{c['bar_text']};")
        self.model.set_colors(c["canvas"], "#D8E2EC" if name != "ทองเวนิช" else "#E9DDBF", c["border"])
        _pills(self.theme_pills, name)
        for ed in (getattr(self, "doc_editor", None), getattr(self, "sheet", None)):   # the toolbar icons in the toolbar's text colour
            if hasattr(ed, "set_icon_color"):
                ed.set_icon_color(c["bar_text"])
        self.settings.setValue("theme", name)

    def set_lang(self, code: str):
        """ไทย / EN for the program's screens (the official forms and reports stay in Thai)."""
        from . import lang
        lang.set_current(code)
        _pills(self.lang_pills, code)
        lang.apply(self)
        self._show_scale()
        self.status.showMessage(lang.tr(TOOLS[self.canvas.tool]))

    # -- files
    def open_files(self, paths=None):
        if not paths:
            paths, _ = QFileDialog.getOpenFileNames(
                self, "เปิดไฟล์", self._dir(),
                "ไฟล์ที่เปิดได้ (*.pdf *.json *.dxf *.dwg *.svg *.xps *.png *.jpg *.jpeg *.tif *.tiff);;"
                "PDF (*.pdf);;ไฟล์เขียนแบบ (*.dxf *.dwg);;ภาพเวกเตอร์ (*.svg *.xps);;"
                "รูปภาพแบบ (*.png *.jpg *.jpeg *.tif *.tiff *.bmp);;งานวัด (*.json)")
        for p in paths or []:
            if p.lower().endswith(".json"):
                self.load_measurements(p)
                continue
            if p.lower().endswith(cadimport.ALL_EXT):
                self.import_cad([p])
                continue
            doc = pymupdf.open(p)
            f = OpenFile(p, doc)
            self.files.append(f)
            it = QListWidgetItem(f"📄 {f.name}")
            it.setToolTip(p)
            self.file_list.addItem(it)
            self.settings.setValue("dir", str(Path(p).parent))
        if self.files:
            self.file_list.setCurrentRow(self.file_list.count() - 1)

    def select_file(self, row):
        if not 0 <= row < len(self.files):
            self.current = None
            self.canvas.set_document(None)
            self.pdf_stack.setCurrentIndex(0)
            self.page_list.clear()
            self.subtitle.setText("ยังไม่ได้เปิดไฟล์")
            self.refresh_table()
            return
        self.current = self.files[row]
        self.pdf_stack.setCurrentIndex(1)
        self.tabs.setCurrentIndex(0)
        self.canvas.measurements = self.current.measurements
        self.canvas.set_document(self.current.doc, self.current.page)
        self.fill_pages()
        self._title()
        self.refresh_table()

    def _title(self):
        f = self.current
        if f:
            self.subtitle.setText(f"{f.name}{' *' if f.dirty else ''} · {f.doc.page_count} หน้า · "
                                  f"หน้า {f.page + 1}")

    def fill_pages(self):
        self.page_list.blockSignals(True)
        self.page_list.clear()
        doc = self.current.doc
        for i in range(doc.page_count):
            pix = doc[i].get_pixmap(matrix=pymupdf.Matrix(0.18, 0.18), alpha=False)
            from PySide6.QtGui import QImage
            img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
            it = QListWidgetItem(QIcon(QPixmap.fromImage(img)), f"หน้า {i + 1}")
            self.page_list.addItem(it)
        self.page_list.setCurrentRow(self.current.page)
        self.page_list.blockSignals(False)

    def select_page(self, row):
        if self.current and 0 <= row < self.current.doc.page_count:
            self.current.page = row
            self.canvas.page_no = row
            self.canvas.points = []
            self.canvas.render()
            self._title()

    def save_file(self):
        f = self._need()
        if not f:
            return
        tmp = f.path + ".tmp"
        f.doc.save(tmp, garbage=3, deflate=True)
        f.doc.close()
        os.replace(tmp, f.path)
        f.doc = pymupdf.open(f.path)
        f.dirty = False
        self.select_file(self.files.index(f))
        self.status.showMessage(f"บันทึก {f.path} แล้ว", 5000)

    def save_as(self):
        f = self._need()
        if not f:
            return
        path = self._save_path("บันทึกเป็น", Path(f.path).stem + "-แก้ไข.pdf", "PDF (*.pdf)")
        if path:
            f.doc.save(path, garbage=3, deflate=True)
            self.status.showMessage(f"บันทึก {path} แล้ว", 5000)

    def delete_file(self):
        f = self._need()
        if not f:
            return
        box = QMessageBox(self)
        box.setWindowTitle("ลบไฟล์")
        box.setText(f"«{f.name}»\nต้องการทำอย่างไร?")
        close = box.addButton("ปิดออกจากรายการ", QMessageBox.AcceptRole)
        trash = box.addButton("ลบไฟล์ทิ้งจากเครื่อง", QMessageBox.DestructiveRole)
        box.addButton("ยกเลิก", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() not in (close, trash):
            return
        if box.clickedButton() is trash:
            sure = QMessageBox.question(self, "ยืนยันการลบ",
                                        f"ลบไฟล์นี้ออกจากเครื่องถาวร?\n{f.path}")
            if sure != QMessageBox.Yes:
                return
        row = self.files.index(f)
        f.doc.close()
        if box.clickedButton() is trash:
            os.remove(f.path)
        self.files.pop(row)
        self.file_list.takeItem(row)
        self.select_file(min(row, len(self.files) - 1))

    def _need(self):
        if self.current is None:
            QMessageBox.information(self, APP_NAME, "ยังไม่ได้เปิดไฟล์ PDF")
        return self.current

    # -- pdf tools
    def combine(self):
        dlg = CombineDialog([f.path for f in self.files], self)
        if dlg.exec() != QDialog.Accepted or not dlg.paths():
            return
        path = self._save_path("บันทึกไฟล์ที่รวมแล้ว", "รวมไฟล์.pdf", "PDF (*.pdf)")
        if not path:
            return
        n = pdfops.combine(dlg.paths(), path)
        self.open_files([path])
        QMessageBox.information(self, "รวมไฟล์", f"รวม {len(dlg.paths())} ไฟล์ ได้ {n} หน้า\n{path}")

    def compress(self):
        f = self._need()
        if not f:
            return
        pdfs = [x for x in self.files if x.doc is not None]
        selected = sorted({i.row() for i in self.page_list.selectedIndexes()}) or [f.page]

        def all_pages(on):                          # the «หน้า» panel shows what will be compressed
            self.page_list.clearSelection()
            if on:
                self.page_list.selectAll()
            else:
                for r in selected:
                    it = self.page_list.item(r)
                    if it:
                        it.setSelected(True)
        dlg = CompressDialog(self, f.doc.page_count, len(selected), len(pdfs), all_pages)
        if dlg.exec() != QDialog.Accepted:
            return
        level = dlg.level()
        name = {"high": "สูง", "medium": "กลาง", "low": "ต่ำ"}[level]
        if dlg.all_files.isChecked():
            folder = QFileDialog.getExistingDirectory(self, "เลือกโฟลเดอร์สำหรับไฟล์ที่บีบอัด", self._dir())
            if not folder:
                return
            lines, before, after = [], 0, 0
            for x in pdfs:
                out = str(Path(folder) / f"{Path(x.path).stem}-บีบอัด{name}.pdf")
                r = self._compress_one(x, out, level, None)
                before, after = before + r.before, after + r.after
                lines.append(f"{Path(out).name}: {r.before / 1024:,.0f} → {r.after / 1024:,.0f} KB")
            saved = (1 - after / before) * 100 if before else 0
            QMessageBox.information(self, "บีบอัดไฟล์", f"บีบอัด {len(pdfs)} ไฟล์ · รวม {before / 1024:,.0f} KB → "
                                    f"{after / 1024:,.0f} KB (เล็กลง {saved:.1f}%)\n\n" + "\n".join(lines))
            return
        pages = None if dlg.all_pages.isChecked() else selected
        suffix = "" if pages is None else f"-{len(pages)}หน้า"
        path = self._save_path("บันทึกไฟล์ที่บีบอัด", f"{Path(f.path).stem}-บีบอัด{name}{suffix}.pdf", "PDF (*.pdf)")
        if not path:
            return
        r = self._compress_one(f, path, level, pages)
        QMessageBox.information(self, "บีบอัดไฟล์", f"ก่อน {r.before / 1024:,.0f} KB → หลัง {r.after / 1024:,.0f} KB "
                                f"(เล็กลง {r.saved_percent:.1f}%)\n{path}")

    def _compress_one(self, f, path, level, pages):
        src = f.path
        if f.dirty or pages is not None or not str(f.path).lower().endswith(".pdf"):
            src = path + ".src.pdf"
            if pages is None:
                f.doc.save(src)
            else:                                   # only the pages chosen in the «หน้า» panel
                import pymupdf
                part = pymupdf.open()
                for p in pages:
                    part.insert_pdf(f.doc, from_page=p, to_page=p)
                part.save(src)
                part.close()
        r = pdfops.compress(src, path, level)
        if src != f.path:
            os.remove(src)
        return r

    def delete_pages(self):
        f = self._need()
        if not f:
            return
        rows = sorted({i.row() for i in self.page_list.selectedIndexes()}) or [f.page]
        if len(rows) >= f.doc.page_count:
            QMessageBox.information(self, "ลบหน้า", "ต้องเหลืออย่างน้อย 1 หน้า")
            return
        if QMessageBox.question(self, "ลบหน้า", f"ลบหน้า {', '.join(str(r + 1) for r in rows)}?") != QMessageBox.Yes:
            return
        pdfops.delete_pages(f.doc, rows)
        self.canvas.invalidate_snap()
        f.measurements[:] = [m for m in f.measurements if m.page not in rows]
        for m in f.measurements:
            m.page -= sum(1 for r in rows if r < m.page)
        f.page = min(f.page, f.doc.page_count - 1)
        f.dirty = True
        self.select_file(self.files.index(f))

    def rotate_page(self):
        f = self._need()
        if not f:
            return
        pdfops.rotate_page(f.doc, f.page, 90)
        f.dirty = True
        self.canvas.render()
        self.fill_pages()
        self._title()

    def export(self, kind):
        f = self._need()
        if not f:
            return
        flt = {"xlsx": "ตารางคำนวณ (*.xlsx)", "csv": "ตารางข้อมูล (*.csv)", "docx": "เอกสาร (*.docx)"}[kind]
        path = self._save_path("ส่งออก", f"{Path(f.path).stem}.{kind}", flt)
        if not path:
            return
        if kind == "xlsx":
            n = pdfops.export_excel(f.doc, path, f.name)
        elif kind == "csv":
            n = pdfops.export_csv(f.doc, path)
        else:
            n = pdfops.export_word(f.doc, path, f.name)
        self.status.showMessage(f"ส่งออก {path} แล้ว ({n:,} รายการ)", 6000)
        self._offer_open(path)

    def _offer_open(self, path):
        if QMessageBox.question(self, APP_NAME, f"บันทึกแล้ว\n{path}\n\nเปิดไฟล์เลยไหม?") == QMessageBox.Yes:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    # -- view
    def zoom_by(self, factor):
        self.canvas.zoom = max(0.1, min(8.0, self.canvas.zoom * factor))
        self.canvas.render()
        self.zoom_label.setText(f"{self.canvas.zoom * 100:.0f}%")

    def fit(self):
        if not self.current:
            return
        from .canvas import PX_PER_PT
        w, h = self.canvas.page_size()
        vw = self.scroll.viewport().width() - 50
        vh = self.scroll.viewport().height() - 50
        self.canvas.zoom = max(0.1, min(vw / (w * PX_PER_PT), vh / (h * PX_PER_PT)))
        self.canvas.render()
        self.zoom_label.setText(f"{self.canvas.zoom * 100:.0f}%")

    def show_3d(self):
        self.tabs.setCurrentIndex(1)

    def open_model(self):
        path, _ = QFileDialog.getOpenFileName(self, "เปิดโมเดล 3 มิติ", self._dir(), "โมเดล (*.stl *.obj)")
        if path:
            self.model.set_triangles(load_model(path), Path(path).name)
            self.model.reset_view()

    def toggle_spin(self):
        if self.spin.isActive():
            self.spin.stop()
        else:
            self.spin.start(30)

    # -- measuring
    def set_tool(self, key):
        if key != getattr(self.canvas, "tool", None) and hasattr(self, "usage") and key != "pan":
            self.usage.record({"scale": "ตั้งสเกล", "length": "วัดความยาว", "area": "คิดพื้นที่",
                               "count": "นับจำนวน", "edit": "แก้ไขข้อความและรูปภาพ", "rect": "รูปทรงสี่เหลี่ยม",
                               "circle": "รูปทรงวงกลม", "tri": "รูปทรงสามเหลี่ยม",
                               "auto": "อ่านรูปทรงจากแบบ"}.get(key, key))
        for k, b in self.tool_buttons.items():
            b.setChecked(k == key)
        if hasattr(self, "shape_btn"):
            self.shape_btn.setChecked(key in self.shape_names)
            name, icon = self.shape_names.get(key, ("รูปทรง", "⬚"))
            self.shape_btn.setText(f"{icon}\n{name.split(' (')[0]} ▾" if key in self.shape_names else "⬚\nรูปทรง ▾")
        self.canvas.set_tool(key)
        from . import lang
        if getattr(self, "lang_pills", None) and lang.current() != "th":
            lang.apply(self.shape_btn) if hasattr(self, "shape_btn") else None
        self.status.showMessage(lang.tr(TOOLS[key]))
        self.canvas.setFocus()

    def _show_scale(self):
        from . import lang
        word = lang.scale_word()
        self.scale_label.setText(f"{word}: <b>{self.scale.label}</b>")
        self.scale_label.setProperty("_th_text", None)

    def use_scale(self):
        n = self.scale_combo.currentData()
        if n:
            self.scale = measure.Scale.ratio(n)
            self._show_scale()

    def calibrate(self, pt_distance):
        metres, ok = QInputDialog.getDouble(self, "ตั้งสเกล", "ระยะจริงระหว่าง 2 จุด (เมตร):", 1.0, 0.001, 1e6, 3)
        if ok:
            self.scale = measure.Scale.calibrated(pt_distance, metres)
            self._show_scale()
            self.status.showMessage(f"ตั้งสเกลแล้ว: {self.scale.label}", 6000)

    def add_measurement(self, kind, points):
        if not self.current:
            return
        m = measure.Measurement(kind, self.current.page, points, self.scale,
                                self.item_name.text().strip(), self.current.name)
        self.current.measurements.append(m)
        self.canvas.update()
        self.refresh_table()
        self.status.showMessage(f"{measure.KINDS[kind]}: {m.text()}", 6000)

    def add_shape(self, shape, points):
        """A shape from the «รูปทรง» menu: an area with its size (กว้าง × ยาว, Ø, sides)."""
        if not self.current:
            return
        m = measure.Measurement("area", self.current.page, [tuple(p) for p in points], self.scale,
                                self.item_name.text().strip(), self.current.name, shape=shape)
        self.current.measurements.append(m)
        self.canvas.update()
        self.refresh_table()
        self.status.showMessage(f"{measure.SHAPES.get(shape, 'รูปทรง')}: {m.text()}", 10000)

    def all_measurements(self):
        return [m for f in self.files for m in f.measurements]

    def refresh_table(self):
        items = self.current.measurements if self.current else []
        self.table.setRowCount(len(items))
        for r, m in enumerate(items):
            kind = measure.SHAPES.get(m.shape, measure.KINDS[m.kind])
            for c, v in enumerate((str(m.page + 1), kind, m.name or "-", m.text())):
                self.table.setItem(r, c, QTableWidgetItem(v))
        t = measure.totals(self.all_measurements())
        if any(t.values()):
            self.total_label.setText(f"ความยาวรวม <b>{t['length']:,.3f}</b> ม.<br>"
                                     f"พื้นที่รวม <b>{t['area']:,.3f}</b> ตร.ม.<br>"
                                     f"นับได้ <b>{int(t['count']):,}</b> จุด")
        else:
            self.total_label.setText("ยังไม่มีรายการวัด")

    def delete_measurement(self):
        if not self.current:
            return
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        for r in rows:
            self.current.measurements.pop(r)
        self.canvas.update()
        self.refresh_table()

    def clear_page(self):
        if self.current:
            self.current.measurements[:] = [m for m in self.current.measurements
                                            if m.page != self.current.page]
            self.canvas.update()
            self.refresh_table()

    def report(self):
        items = self.all_measurements()
        if not items:
            QMessageBox.information(self, "รายงาน", "ยังไม่มีรายการวัด")
            return
        path, flt = QFileDialog.getSaveFileName(self, "รายงานงานวัด", str(Path(self._dir()) / "รายงานงานวัด.xlsx"),
                                                "ตารางคำนวณ (*.xlsx);;ตารางข้อมูล (*.csv)")
        if not path:
            return
        if path.lower().endswith(".csv"):
            measure.report_csv(items, path)
        else:
            measure.report_excel(items, path, "รายงานงานวัด ReadWanicn2027", f"จัดทำโดย {self.user}")
        self._offer_open(path)

    def save_measurements(self):
        items = self.all_measurements()
        if not items:
            QMessageBox.information(self, "บันทึกงานวัด", "ยังไม่มีรายการวัด")
            return
        path = self._save_path("บันทึกงานวัด", "งานวัด.json", "งานวัด (*.json)")
        if not path:
            return
        data = {"app": APP_NAME, "version": VERSION, "files": [
            {"path": f.path, "measurements": [
                {"kind": m.kind, "page": m.page, "points": m.points, "name": m.name, "shape": m.shape,
                 "m_per_pt": m.scale.m_per_pt, "scale": m.scale.label} for m in f.measurements]}
            for f in self.files if f.measurements]}
        Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        self.status.showMessage(f"บันทึกงานวัด {path} แล้ว", 5000)

    def load_measurements(self, path):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        for entry in data.get("files", []):
            if not Path(entry["path"]).exists():
                continue
            self.open_files([entry["path"]])
            f = self.files[-1]
            for m in entry["measurements"]:
                f.measurements.append(measure.Measurement(
                    m["kind"], m["page"], [tuple(p) for p in m["points"]],
                    measure.Scale(m["m_per_pt"], m["scale"]), m.get("name", ""), f.name, m.get("shape", "")))
        self.select_file(self.file_list.currentRow())

    # -- snapping, drawings from CAD, printing
    def toggle_snap(self):
        self.canvas.snap_on = self.snap_btn.isChecked()
        self.canvas.snap_hit = None
        self.canvas.update()
        self.status.showMessage("ยึดจุด: เปิด" if self.canvas.snap_on else "ยึดจุด: ปิด", 3000)

    def import_cad(self, paths=None):
        if not paths:
            paths, _ = QFileDialog.getOpenFileNames(
                self, "นำเข้าไฟล์เขียนแบบ", self._dir(),
                "ไฟล์เขียนแบบ (*.dxf *.dwg *.svg *.xps *.png *.jpg *.jpeg *.tif *.tiff *.bmp)")
        for p in paths or []:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                result = cadimport.import_file(p)
            except cadimport.CadError as e:
                QApplication.restoreOverrideCursor()
                if str(e) == "dwg":
                    self._need_oda(p)
                else:
                    QMessageBox.warning(self, "นำเข้าแบบ", f"{Path(p).name}\n{e}")
                continue
            finally:
                if QApplication.overrideCursor():
                    QApplication.restoreOverrideCursor()
            self.usage.record("นำเข้าไฟล์เขียนแบบ " + Path(p).suffix.lower())
            if isinstance(result, cadimport.Imported):
                self.open_files([result.pdf])
                self.scale = measure.Scale.ratio(result.ratio)
                self._show_scale()
                note = (f"นำเข้า {Path(p).name} เป็นแบบมาตราส่วน 1:{result.ratio} "
                        f"(1 หน่วยในแบบ = 1 {result.units}{' — เดาจากขนาดแบบ' if result.guessed else ''}) "
                        f"ตั้งสเกลให้แล้ว วัดได้ทันที")
                self.status.showMessage(note, 12000)
                if result.guessed:
                    QMessageBox.information(self, "นำเข้าแบบ", note + "\n\nไฟล์ไม่ได้ระบุหน่วย หากระยะที่วัดไม่ตรง "
                                            "ให้ใช้ «ตั้งสเกล» คลิก 2 จุดบนระยะที่รู้ค่า")
            else:
                self.open_files([result])
                self.status.showMessage(f"นำเข้า {Path(p).name} แล้ว · ใช้ «ตั้งสเกล» ก่อนวัด", 10000)

    def _need_oda(self, path):
        box = QMessageBox(self)
        box.setWindowTitle("เปิดไฟล์ .dwg")
        box.setText("การเปิดไฟล์ .dwg ต้องมีโปรแกรมแปลงไฟล์ฟรี «ODA File Converter» ในเครื่องก่อน\n\n"
                    "1. ดาวน์โหลดและติดตั้ง ODA File Converter สำหรับ Windows (ฟรี)\n"
                    "2. กลับมาเปิดไฟล์ .dwg นี้อีกครั้ง โปรแกรมจะแปลงให้เอง\n\n"
                    "หรือใช้โปรแกรมเขียนแบบที่มีอยู่ บันทึกเป็น .dxf แล้วนำเข้าได้เลย")
        go = box.addButton("เปิดหน้าดาวน์โหลด", QMessageBox.AcceptRole)
        box.addButton("ปิด", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is go:
            QDesktopServices.openUrl(QUrl("https://www.opendesign.com/guestfiles/oda_file_converter"))

    def print_current(self):
        """Ctrl+P: whatever the open tab shows."""
        w = self.tabs.currentWidget()
        if w is self.doc_editor:
            return self.doc_editor.print_doc()
        if w is self.sheet:
            return self.sheet.print_sheet()
        f = self._need()
        if not f:
            return
        from . import printing
        printing.print_pdf(self, f.doc, f.page, f.name)
        self.usage.record("พิมพ์เอกสาร PDF")

    # -- editing text and pictures
    def probe(self, pt):
        f = self.current
        if not f:
            return None
        page = f.doc[f.page]
        span = pdfedit.line_at(page, pt)
        rect = span.rect if span else (pdfedit.image_at(page, pt) or (None, None))[1]
        if rect is None:
            return None
        r = pdfedit.to_display(page, rect)
        return (r.x0, r.y0, r.x1, r.y1)

    def _edited(self, what):
        f = self.current
        f.dirty = True
        self.canvas.invalidate_snap()
        self.canvas.render()
        self.fill_pages()
        self._title()
        self.usage.record(what)
        self.status.showMessage(f"{what} แล้ว · กด «บันทึก» เพื่อเก็บลงไฟล์", 6000)

    def edit_at(self, pt):
        f = self._need()
        if not f:
            return
        page = f.doc[f.page]
        fonts = pdfedit.font_dir_of(asset)
        family = self.doc_editor.family
        span = pdfedit.line_at(page, pt)
        if span:
            dlg = TextDialog(self, "แก้ไขข้อความ", span.text, span.size, span.color, span.bold, family, True)
            if dlg.exec() != QDialog.Accepted:
                return
            if dlg.deleted:
                pdfedit.replace_line(page, span, "", fonts)
                return self._edited("ลบข้อความใน PDF")
            if dlg.text() == span.text and abs(dlg.size.value() - span.size) < 0.05 and dlg.rgb == span.color \
                    and dlg.bold.isChecked() == span.bold:
                return
            pdfedit.replace_line(page, span, dlg.text(), fonts, dlg.size.value(), dlg.rgb, dlg.bold.isChecked())
            return self._edited("แก้ไขข้อความใน PDF")
        hit = pdfedit.image_at(page, pt)
        from PySide6.QtWidgets import QMenu
        from PySide6.QtGui import QCursor
        menu = QMenu(self)
        if hit:
            xref, _ = hit
            rep_ = menu.addAction("🖼 เปลี่ยนรูปภาพนี้…")
            del_ = menu.addAction("🗑 ลบรูปภาพนี้")
            act = menu.exec(QCursor.pos())
            if act is rep_:
                path, _ = QFileDialog.getOpenFileName(self, "เลือกรูปใหม่", self._dir(), "รูปภาพ (*.png *.jpg *.jpeg)")
                if path:
                    pdfedit.replace_image(page, xref, path)
                    self._edited("เปลี่ยนรูปภาพใน PDF")
            elif act is del_:
                pdfedit.delete_image(page, xref)
                self._edited("ลบรูปภาพใน PDF")
            return
        add_t = menu.addAction("✎ เพิ่มข้อความที่นี่…")
        add_i = menu.addAction("🖼 เพิ่มรูปภาพที่นี่…")
        act = menu.exec(QCursor.pos())
        if act is add_t:
            dlg = TextDialog(self, "เพิ่มข้อความ", "", 16.0, 0, False, family)
            if dlg.exec() == QDialog.Accepted and dlg.text().strip():
                pdfedit.add_text(page, pt, dlg.text(), fonts, dlg.size.value(), dlg.rgb, dlg.bold.isChecked())
                self._edited("เพิ่มข้อความใน PDF")
        elif act is add_i:
            path, _ = QFileDialog.getOpenFileName(self, "เลือกรูปภาพ", self._dir(), "รูปภาพ (*.png *.jpg *.jpeg)")
            if path:
                w, ok = QInputDialog.getDouble(self, "เพิ่มรูปภาพ", "ความกว้างของรูป (มม.):", 50, 5, 1000, 1)
                if ok:
                    pdfedit.insert_image(page, pt, path, w * 72 / 25.4)
                    self._edited("เพิ่มรูปภาพใน PDF")

    # -- updates and download count
    def check_updates(self):
        if os.environ.get("READWANICN_OFFLINE"):
            self.stats.setText("📊 ดาวน์โหลดสะสม — (ออฟไลน์)")
            return
        result = {}

        def work():
            try:
                result["info"] = update.fetch()
            except Exception as e:
                result["error"] = e
        th = threading.Thread(target=work, daemon=True)
        th.start()

        def poll():
            if th.is_alive():
                QTimer.singleShot(300, poll)
                return
            self.show_release(result.get("info"))
        QTimer.singleShot(300, poll)

    def show_release(self, info):
        if info is None:
            self.stats.setText("📊 ดาวน์โหลดสะสม — (ออฟไลน์)")
            return
        self.stats.setText(f"📊 ดาวน์โหลดสะสม {info.downloads:,} ครั้ง")
        self._release = info
        if info.newer:
            self.update_btn.setText(f"⬇ มีเวอร์ชันใหม่ {info.latest}")
            self.update_btn.show()
            if str(self.settings.value("update/skip", "")) != info.latest:
                QTimer.singleShot(800, lambda: self.open_update(auto=True))

    def open_update(self, auto: bool = False):
        info = getattr(self, "_release", None)
        if not info or not info.newer:
            return
        dlg = UpdateDialog(info, license.License(), self)
        dlg.exec()
        if dlg.skip.isChecked():
            self.settings.setValue("update/skip", info.latest)

    # -- drag and drop
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls()
                 if u.toLocalFile().lower().endswith((".pdf", ".json", ".stl", ".obj") + cadimport.ALL_EXT)]
        models = [p for p in paths if p.lower().endswith((".stl", ".obj"))]
        if models:
            self.model.set_triangles(load_model(models[-1]), Path(models[-1]).name)
            self.show_3d()
        self._safe(lambda: self.open_files([p for p in paths if p not in models]))

    def closeEvent(self, e):
        dirty = [f.name for f in self.files if f.dirty]
        if dirty and QMessageBox.question(
                self, APP_NAME, "ไฟล์ต่อไปนี้ยังไม่ได้บันทึก:\n" + "\n".join(dirty) + "\n\nปิดโปรแกรมเลยไหม?"
        ) != QMessageBox.Yes:
            e.ignore()
            return
        e.accept()
