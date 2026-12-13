"""Fönstret. Starta med:  uppladdare/.venv/bin/python uppladdare/gui.py"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QDate, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QImageReader, QIntValidator, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDateEdit, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit,
    QProgressBar, QPushButton, QStackedWidget, QVBoxLayout, QWidget)

import core

PAGE_NEW, PAGE_ADD, PAGE_SETTINGS = range(3)

STYLE = """
QWidget { background: #0f1912; color: #eaf0ec; font-size: 13px; }
QListWidget#nav { background: #0a130d; border: none; border-right: 1px solid #233228; padding: 8px; }
QListWidget#nav::item { padding: 9px 10px; border-radius: 6px; }
QListWidget#nav::item:selected { background: #e28b45; color: #0e1611; }
QLineEdit, QComboBox, QDateEdit, QPlainTextEdit {
  background: #16231b; border: 1px solid #2b3a31; border-radius: 4px; padding: 5px 7px;
  selection-background-color: #e28b45; selection-color: #0e1611; }
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QPlainTextEdit:focus { border-color: #e28b45; }
QListWidget#grid, QListWidget#posts {
  background: #0a130d; border: 1px solid #2b3a31; border-radius: 6px; }
QListWidget#grid::item { border: 2px solid transparent; border-radius: 6px; padding: 2px; }
QListWidget#grid::item:selected { border-color: #8a958d; color: #eaf0ec; }
QListWidget#posts::item { padding: 6px 8px; }
QListWidget#posts::item:selected { background: #e28b45; color: #0e1611; }
QPushButton { background: transparent; border: 1px solid #2b3a31; border-radius: 16px; padding: 6px 16px; }
QPushButton:hover { border-color: #e28b45; }
QPushButton#primary { background: #e28b45; color: #0e1611; border: none; font-weight: 600; padding: 9px 22px; }
QPushButton#primary:disabled { background: #5a4430; color: #b0bab3; }
QProgressBar { background: #16231b; border: none; border-radius: 3px; max-height: 6px; }
QProgressBar::chunk { background: #e28b45; border-radius: 3px; }
QLabel#muted { color: #8a958d; }
QLabel#title { font-size: 18px; font-weight: 600; }
"""


def muted(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("muted")
    label.setWordWrap(True)
    return label


class PhotoGrid(QListWidget):
    changed = Signal()
    dropped_folder = Signal(Path)

    def __init__(self):
        super().__init__()
        self.setObjectName("grid")
        self.setViewMode(QListWidget.IconMode)
        self.setResizeMode(QListWidget.Adjust)
        self.setMovement(QListWidget.Static)
        self.setSelectionMode(QListWidget.ExtendedSelection)
        self.setIconSize(QSize(104, 78))
        self.setSpacing(4)
        self.setAcceptDrops(True)
        self.photos: list = []
        self.cover = None
        self.show_cover = True
        self._pending: list = []
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._load_next)
        self.itemClicked.connect(self._clicked)
        for key in (QKeySequence.Delete, QKeySequence(Qt.Key_Backspace)):
            shortcut = QShortcut(key, self)
            shortcut.setContext(Qt.WidgetShortcut)
            shortcut.activated.connect(self.remove_selected)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    dragMoveEvent = dragEnterEvent

    def dropEvent(self, event):
        self.add([Path(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()])
        event.acceptProposedAction()

    def add(self, paths):
        new = [p for p in core.collect_photos(paths) if p not in self.photos]
        if not new:
            return
        first = not self.photos
        for photo in new:
            self.photos.append(photo)
            item = QListWidgetItem(photo.name)
            item.setData(Qt.UserRole, str(photo))
            item.setSizeHint(QSize(124, 108))
            self.addItem(item)
            self._pending.append(item)
        if self.cover is None:
            self.cover = self.photos[0]
        self._label()
        self._timer.start(0)
        if first:
            folder = paths[0] if paths[0].is_dir() else paths[0].parent
            self.dropped_folder.emit(folder)
        self.changed.emit()

    def _load_next(self):
        if not self._pending:
            self._timer.stop()
            return
        item = self._pending.pop(0)
        reader = QImageReader(item.data(Qt.UserRole))
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isValid():
            reader.setScaledSize(size.scaled(208, 208, Qt.KeepAspectRatio))
        image = reader.read()
        if not image.isNull():
            item.setIcon(QIcon(QPixmap.fromImage(image)))

    def _clicked(self, item):
        if self.show_cover and not QApplication.keyboardModifiers() & (Qt.ShiftModifier | Qt.ControlModifier):
            self.cover = Path(item.data(Qt.UserRole))
            self._label()

    def _label(self):
        for row in range(self.count()):
            item = self.item(row)
            path = Path(item.data(Qt.UserRole))
            cover = self.show_cover and path == self.cover
            item.setText("★ Omslag" if cover else path.name)
            item.setForeground(QColor("#e28b45" if cover else "#eaf0ec"))

    def set_show_cover(self, show: bool):
        self.show_cover = show
        self._label()

    def remove_selected(self):
        for item in self.selectedItems():
            path = Path(item.data(Qt.UserRole))
            self.photos.remove(path)
            if item in self._pending:
                self._pending.remove(item)
            self.takeItem(self.row(item))
        if self.cover not in self.photos:
            self.cover = self.photos[0] if self.photos else None
        self._label()
        self.changed.emit()

    def clear_photos(self):
        self._pending.clear()
        self.photos.clear()
        self.cover = None
        self.clear()
        self.changed.emit()


class Publisher(QThread):
    """Hämtar senaste versionen, laddar upp och skriver posten."""

    progress = Signal(int, int, str)
    succeeded = Signal(str)
    failed = Signal(str)

    def __init__(self, photos, cover, meta=None, post=None):
        super().__init__()
        self.photos, self.cover, self.meta, self.post = list(photos), cover, meta, post

    def run(self):
        try:
            self.succeeded.emit(self._publish())
        except core.AppError as error:
            self.failed.emit(str(error))
        except Exception as error:
            self.failed.emit(f"Något gick fel: {error}")

    def _publish(self) -> str:
        self.progress.emit(0, 0, "Hämtar senaste versionen…")
        ok, message = core.git_pull()
        if not ok:
            raise core.AppError(
                "Kunde inte hämta senaste versionen. Öppna GitHub Desktop, tryck Pull origin "
                f"(och committa det som ligger kvar) och försök igen.\n\n{message}")
        existing = []
        if self.meta is not None:
            slug = core.check_new_post(self.meta)
            date = self.meta["date"].isoformat()
        else:
            if not self.post.path.exists():
                raise core.AppError("Posten finns inte längre. Välj en annan.")
            post = core.read_post(self.post.path)
            slug, date, existing = post.slug, post.date, post.images
        client, bucket, public_url = core.r2_client()
        plan, skipped = core.plan_uploads(self.photos, slug, date, public_url, existing)
        if not plan:
            raise core.AppError("Alla valda bilder finns redan i posten.")
        done, errors = core.upload(
            plan, client, bucket,
            lambda n, total, name: self.progress.emit(n, total, f"{n} av {total}: {name}"))
        if not done:
            raise core.AppError("Inga bilder kunde laddas upp.\n\n" + "\n".join(errors[:5]))
        urls = [done[photo] for photo, _, _ in plan if photo in done]
        if self.meta is not None:
            cover = done.get(self.cover, urls[0])
            path = core.create_post(self.meta, urls, cover)
            text = f"Ny post skapad med {len(urls)} bilder: {path.name}"
        else:
            core.add_images(self.post.path, urls)
            text = f"{len(urls)} bilder tillagda i {self.post.path.name}"
        if skipped:
            text += f"\n{len(skipped)} fanns redan i posten och hoppades över."
        if errors:
            text += (f"\n\n{len(errors)} bilder misslyckades. Lägg till dem igen under "
                     "Lägg till bilder:\n" + "\n".join(errors[:5]))
        return text


class MainWindow(QMainWindow):
    def __init__(self, pull_on_start: bool = True):
        super().__init__()
        self.setWindowTitle("Bilduppladdare")
        self.resize(900, 780)
        # Innehållet fortsätter upp bakom fönsterraden, så att den får appens färg (Qt 6.9+).
        if hasattr(Qt, "ExpandedClientAreaHint"):
            self.setWindowFlag(Qt.ExpandedClientAreaHint, True)
            self.setWindowFlag(Qt.NoTitleBarBackgroundHint, True)
        self.worker = None
        self.posts: list = []

        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setFixedWidth(170)
        self.nav.addItems(["Ny post", "Lägg till bilder", "Inställningar"])

        self.grid = PhotoGrid()
        self.grid.changed.connect(self._update_button)
        self.grid.dropped_folder.connect(self._prefill)
        self.count = QLabel()
        choose = QPushButton("Välj mapp…")
        choose.clicked.connect(self._choose_folder)
        clear = QPushButton("Rensa")
        clear.clicked.connect(self._clear_all)
        bar = QHBoxLayout()
        bar.addWidget(self.count, 1)
        bar.addWidget(choose)
        bar.addWidget(clear)
        self.hint = muted("")

        self.forms = QStackedWidget()
        self.forms.addWidget(self._new_page())
        self.forms.addWidget(self._add_page())

        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setValue(0)
        self.status = muted("")
        self.button = QPushButton()
        self.button.setObjectName("primary")
        self.button.clicked.connect(self._publish)
        status_column = QVBoxLayout()
        status_column.addWidget(self.progress)
        status_column.addWidget(self.status)
        bottom = QHBoxLayout()
        bottom.addLayout(status_column, 1)
        bottom.addWidget(self.button)

        self.work = QWidget()
        layout = QVBoxLayout(self.work)
        layout.addLayout(bar)
        layout.addWidget(self.grid, 3)
        layout.addWidget(self.hint)
        layout.addWidget(self.forms, 2)
        layout.addLayout(bottom)

        self.pages = QStackedWidget()
        self.pages.addWidget(self.work)
        self.pages.addWidget(self._settings_page())

        central = QWidget()
        row = QHBoxLayout(central)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self.nav)
        row.addWidget(self.pages, 1)
        self.setCentralWidget(central)
        self.nav.currentRowChanged.connect(self._switch)
        self.nav.setCurrentRow(PAGE_NEW)

        if pull_on_start:
            QTimer.singleShot(100, self._pull_on_start)
        else:
            self._reload_posts()

    # ---- sidor ---------------------------------------------------------------

    def _new_page(self):
        page = QWidget()
        form = QFormLayout(page)
        form.setContentsMargins(0, 0, 0, 0)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.title = QLineEdit()
        self.date = QDateEdit(QDate.currentDate())
        self.date.setDisplayFormat("yyyy-MM-dd")
        self.date.setCalendarPopup(True)
        self.sport = QComboBox()
        for sport in core.SPORTS:
            self.sport.addItem("Övrigt (ingen match)" if sport == "annat" else sport.capitalize(), sport)
        self.club = QComboBox()
        self.club.addItem("", "")
        for club in core.CLUBS:
            self.club.addItem("Annan" if club == "annan" else club, club)
        self.series = QLineEdit()
        self.series.setPlaceholderText("Div 1 Mellersta")
        self.home, self.away = QLineEdit(), QLineEdit()
        self.home.setPlaceholderText("Hemmalag")
        self.away.setPlaceholderText("Bortalag")
        self.home_score, self.away_score = QLineEdit(), QLineEdit()
        for score in (self.home_score, self.away_score):
            score.setValidator(QIntValidator(0, 999))
            score.setPlaceholderText("Mål")
            score.setFixedWidth(52)
        teams = QHBoxLayout()
        teams.addWidget(self.home, 1)
        teams.addWidget(self.home_score)
        teams.addWidget(self.away_score)
        teams.addWidget(self.away, 1)
        self.venue = QLineEdit()
        self.venue.setPlaceholderText("Lassalyckan, Ulricehamn")
        self.excerpt = QPlainTextEdit()
        self.excerpt.setPlaceholderText("Kort beskrivning av matchen")
        self.excerpt.setFixedHeight(56)
        self.excerpt.setTabChangesFocus(True)
        form.addRow("Rubrik", self.title)
        form.addRow("Datum", self.date)
        form.addRow("Sport", self.sport)
        form.addRow("Klubb", self.club)
        form.addRow("Serie", self.series)
        form.addRow("Lag", teams)
        form.addRow("Plats", self.venue)
        form.addRow("Text", self.excerpt)
        return page

    def _add_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Sök på rubrik eller datum")
        self.search.textChanged.connect(self._filter)
        self.post_list = QListWidget()
        self.post_list.setObjectName("posts")
        self.post_list.currentRowChanged.connect(lambda _: self._update_button())
        layout.addWidget(self.search)
        layout.addWidget(self.post_list, 1)
        return page

    def _settings_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        heading = QLabel("Inställningar")
        heading.setObjectName("title")
        layout.addWidget(heading)
        layout.addWidget(muted(f"Sajtens mapp:\n{core.SITE}"))
        env = "finns" if (core.SITE / ".env").exists() else "saknas"
        layout.addWidget(muted(f"R2-nycklar (.env): {env}"))
        finder = QPushButton("Visa sajtens mapp i Finder")
        finder.clicked.connect(lambda: subprocess.Popen(["open", str(core.SITE)]))
        layout.addWidget(finder, 0, Qt.AlignLeft)
        layout.addStretch(1)
        return page

    # ---- händelser -----------------------------------------------------------

    def _switch(self, row):
        if row == PAGE_SETTINGS:
            self.pages.setCurrentIndex(1)
            return
        self.pages.setCurrentIndex(0)
        self.forms.setCurrentIndex(row)
        self.grid.set_show_cover(row == PAGE_NEW)
        self.hint.setText(
            "Dra in en mapp eller bilder. Klicka på en bild för att välja omslag, Delete tar bort."
            if row == PAGE_NEW else
            "Dra in en mapp eller bilder. De läggs sist i galleriet, inget annat i posten ändras.")
        self._update_button()

    def _update_button(self):
        number = len(self.grid.photos)
        self.count.setText(f"{number} bilder" if number else "Inga bilder ännu")
        adding = self.forms.currentIndex() == PAGE_ADD
        ready = bool(number) and self.worker is None
        if adding:
            ready = ready and self._selected_post() is not None
        self.button.setText(("Lägg till " if adding else "Ladda upp ") + (f"{number} bilder" if number else "bilder"))
        self.button.setEnabled(ready)

    def _choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Välj bildmapp")
        if folder:
            self.grid.add([Path(folder)])

    def _prefill(self, folder: Path):
        guess = core.guess_from_folder(folder)
        # Fyll bara i det som är tomt, så att inget du redan skrivit försvinner.
        for field, key in ((self.title, "title"), (self.home, "home_team"), (self.away, "away_team")):
            if not field.text():
                field.setText(guess.get(key, ""))
        if "date" in guess and self.date.date() == QDate.currentDate():
            day = guess["date"]
            self.date.setDate(QDate(day.year, day.month, day.day))
        if "club" in guess and not self.club.currentData():
            self.club.setCurrentIndex(self.club.findData(guess["club"]))

    def _clear_all(self):
        self.grid.clear_photos()
        self._clear_form()

    def _clear_form(self):
        for widget in (self.title, self.series, self.home, self.away, self.home_score,
                       self.away_score, self.venue, self.excerpt):
            widget.clear()
        self.date.setDate(QDate.currentDate())
        self.club.setCurrentIndex(0)

    def _meta(self):
        day = self.date.date()
        import datetime as dt
        score = lambda field: int(field.text()) if field.text() else None
        return {
            "title": self.title.text().strip(),
            "date": dt.date(day.year(), day.month(), day.day()),
            "sports": [self.sport.currentData()],
            "club": self.club.currentData(),
            "series": self.series.text().strip(),
            "home_team": self.home.text().strip(),
            "away_team": self.away.text().strip(),
            "home_score": score(self.home_score),
            "away_score": score(self.away_score),
            "venue": self.venue.text().strip(),
            "excerpt": self.excerpt.toPlainText().strip(),
        }

    def _reload_posts(self):
        selected = self._selected_post()
        self.posts, broken = core.list_posts()
        self.post_list.clear()
        for post in self.posts:
            item = QListWidgetItem(f"{post.date[:10]}   {post.title}   ({len(post.images)} bilder)")
            item.setData(Qt.UserRole, post)
            self.post_list.addItem(item)
            if selected and post.path == selected.path:
                self.post_list.setCurrentItem(item)
        self._filter()
        if broken:
            self.status.setText("Kunde inte läsa: " + ", ".join(broken))

    def _filter(self):
        words = self.search.text().lower().split()
        for row in range(self.post_list.count()):
            item = self.post_list.item(row)
            item.setHidden(not all(word in item.text().lower() for word in words))
        self._update_button()

    def _selected_post(self):
        item = self.post_list.currentItem()
        return item.data(Qt.UserRole) if item and not item.isHidden() else None

    def _pull_on_start(self):
        ok, _ = core.git_pull()
        self.status.setText("Redo." if ok else
                            "Kunde inte hämta senaste versionen. Tryck Pull origin i GitHub Desktop.")
        self._reload_posts()

    def _publish(self):
        adding = self.forms.currentIndex() == PAGE_ADD
        meta = post = None
        if adding:
            post = self._selected_post()
            question = f"Lägga till {len(self.grid.photos)} bilder i ”{post.title}”?"
        else:
            meta = self._meta()
            try:
                core.check_new_post(meta)
            except core.AppError as error:
                QMessageBox.warning(self, "Bilduppladdare", str(error))
                return
            question = f"Skapa ”{meta['title']}” med {len(self.grid.photos)} bilder?"
        if QMessageBox.question(self, "Bilduppladdare", question) != QMessageBox.Yes:
            return
        self.worker = Publisher(self.grid.photos, self.grid.cover, meta, post)
        self.worker.progress.connect(self._progress)
        self.worker.succeeded.connect(self._succeeded)
        self.worker.failed.connect(self._failed)
        self.nav.setEnabled(False)
        self.work.setEnabled(False)
        self.worker.start()

    def _progress(self, done, total, text):
        self.progress.setMaximum(max(total, 1))
        self.progress.setValue(done)
        self.status.setText(text)

    def _finish(self):
        self.worker.wait()
        self.worker = None
        self.nav.setEnabled(True)
        self.work.setEnabled(True)
        self.progress.setValue(0)
        self.status.setText("")

    def _succeeded(self, text):
        self._finish()
        self._clear_all()
        self._reload_posts()
        box = QMessageBox(self)
        box.setWindowTitle("Klart")
        box.setText(text + "\n\nSista steget: committa och pusha i GitHub Desktop.")
        desktop = box.addButton("Öppna GitHub Desktop", QMessageBox.AcceptRole)
        box.addButton("Stäng", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is desktop:
            subprocess.Popen(["open", "-a", "GitHub Desktop"])

    def _failed(self, text):
        self._finish()
        self._update_button()
        QMessageBox.warning(self, "Bilduppladdare", text)

    def closeEvent(self, event):
        if self.worker is not None:
            QMessageBox.information(self, "Bilduppladdare", "Vänta tills uppladdningen är klar.")
            event.ignore()
        else:
            event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Bilduppladdare")
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)  # ljus rubriktext i fönsterraden
    app.setWindowIcon(QIcon(str(Path(__file__).resolve().parent / "ikon.png")))
    app.setStyleSheet(STYLE)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
