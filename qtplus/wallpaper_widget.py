from __future__ import annotations

import random
from pathlib import Path
from typing import Optional

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    QSettings,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QActionGroup, QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QGraphicsOpacityEffect,
    QInputDialog,
    QLabel,
    QMenu,
    QMessageBox,
    QWidget,
)


SUPPORTED_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".bmp",
    ".webp",
}


class WallpaperWidget(QLabel):
    """
    Self-contained reusable PySide6 wallpaper widget.

    Basic use:

        from qtplus import WallpaperWidget

        self.wallpaper = WallpaperWidget()
        layout.addWidget(self.wallpaper)

    All configuration is available by right-clicking the widget.
    Settings are saved automatically with QSettings.
    """

    wallpaper_changed = Signal(str)
    settings_changed = Signal(dict)
    error_occurred = Signal(str)

    def __init__(
        self,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)

        app_name = QApplication.applicationName().strip()

        if not app_name:
            app_name = "PySide6Application"

        self._settings = QSettings(
            app_name,
            "WallpaperWidget",
        )

        self.folder: Optional[Path] = None
        self.interval_seconds = 20
        self.random_order = True
        self.transition = "fade"
        self.scale_mode = "auto"
        self.paused = False

        self._images: list[Path] = []
        self._shuffle_queue: list[Path] = []
        self._current_path: Optional[Path] = None
        self._current_index = -1
        self._source_pixmap = QPixmap()
        self._pending_path: Optional[Path] = None

        self._fade_phase = "idle"
        self._swipe_phase = "idle"
        self._transition_origin = QPoint()
        self._transition_distance = 0

        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(300, 180)

        self.setText(
            "No wallpaper folder selected.\n"
            "Right-click to configure."
        )

        self.setStyleSheet("""
            QLabel {
                background-color: #181818;
                color: #d0d0d0;
                border: 1px solid #444444;
                border-radius: 8px;
            }
        """)

        self._timer = QTimer(self)
        self._timer.timeout.connect(
            self.next_wallpaper
        )

        self._opacity_effect = (
            QGraphicsOpacityEffect(self)
        )

        self.setGraphicsEffect(
            self._opacity_effect
        )

        self._opacity_effect.setOpacity(1.0)

        self._fade_animation = (
            QPropertyAnimation(
                self._opacity_effect,
                b"opacity",
                self,
            )
        )

        self._fade_animation.setDuration(450)

        self._fade_animation.setEasingCurve(
            QEasingCurve.InOutQuad
        )

        self._fade_animation.finished.connect(
            self._on_fade_finished
        )

        self._swipe_animation = (
            QPropertyAnimation(
                self,
                b"pos",
                self,
            )
        )

        self._swipe_animation.setDuration(400)

        self._swipe_animation.setEasingCurve(
            QEasingCurve.InOutCubic
        )

        self._swipe_animation.finished.connect(
            self._on_swipe_finished
        )

        self._load_settings()
        self.refresh_images()

        if self._images and not self.paused:
            self.resume()

    # ==================================================
    # Public methods
    # ==================================================
    def set_folder(
        self,
        folder: str | Path,
    ) -> None:
        path = Path(folder).expanduser()

        if not path.exists() or not path.is_dir():
            self._show_error(
                "Wallpaper folder does not exist:\n"
                f"{path}"
            )
            return

        self.folder = path
        self._current_path = None
        self._current_index = -1
        self._shuffle_queue.clear()

        self._save_settings()
        self.refresh_images()

    def set_interval(
        self,
        seconds: int,
    ) -> None:
        self.interval_seconds = max(
            5,
            int(seconds),
        )

        self._save_settings()

        if not self.paused and self._images:
            self._timer.start(
                self.interval_seconds * 1000
            )

    def set_random_order(
        self,
        enabled: bool,
    ) -> None:
        self.random_order = bool(enabled)
        self._shuffle_queue.clear()
        self._save_settings()

    def set_transition(
        self,
        transition: str,
    ) -> None:
        transition = transition.lower()

        aliases = {
            "swipe": "swipe_left",
            "left": "swipe_left",
            "right": "swipe_right",
        }

        transition = aliases.get(
            transition,
            transition,
        )

        valid = {
            "fade",
            "swipe_left",
            "swipe_right",
            "none",
        }

        if transition not in valid:
            raise ValueError(
                "transition must be 'fade', "
                "'swipe_left', 'swipe_right', "
                "or 'none'"
            )

        self.transition = transition
        self._save_settings()

    def set_scale_mode(
        self,
        scale_mode: str,
    ) -> None:
        scale_mode = scale_mode.lower()

        if scale_mode not in {
            "auto",
            "fill",
            "fit",
            "stretch",
        }:
            raise ValueError(
                "scale_mode must be "
                "'auto', 'fill', 'fit', "
                "or 'stretch'"
            )

        self.scale_mode = scale_mode
        self._save_settings()
        self._update_scaled_pixmap()

    def pause(self) -> None:
        self.paused = True
        self._timer.stop()
        self._save_settings()

    def resume(self) -> None:
        self.paused = False
        self._save_settings()

        if not self._images:
            self.refresh_images()

        if self._images:
            if self._current_path is None:
                self._show_current_or_next(
                    animate=False
                )

            self._timer.start(
                self.interval_seconds * 1000
            )

    def toggle_pause(self) -> None:
        if self.paused:
            self.resume()
        else:
            self.pause()

    def refresh_images(self) -> None:
        self._images = []
        self._shuffle_queue.clear()

        if self.folder and self.folder.exists():
            self._images = sorted(
                path
                for path in self.folder.iterdir()
                if (
                    path.is_file()
                    and path.suffix.lower()
                    in SUPPORTED_EXTENSIONS
                )
            )

        if not self._images:
            self._source_pixmap = QPixmap()
            self.clear()

            self.setText(
                "No wallpaper images found.\n"
                "Right-click to select a folder."
            )

            self._timer.stop()
            return

        if self._current_path not in self._images:
            self._current_path = None
            self._current_index = -1

        self._show_current_or_next(
            animate=False
        )

        if not self.paused:
            self._timer.start(
                self.interval_seconds * 1000
            )

    def next_wallpaper(self) -> None:
        if self._transition_running():
            return

        path = self._choose_next_image()

        if path:
            self._display_image(
                path,
                animate=True,
            )

    def previous_wallpaper(self) -> None:
        if (
            not self._images
            or self._transition_running()
        ):
            return

        if self._current_path in self._images:
            index = self._images.index(
                self._current_path
            )

            index = (
                index - 1
            ) % len(self._images)
        else:
            index = 0

        self._display_image(
            self._images[index],
            animate=True,
        )

    def select_folder(self) -> None:
        start_folder = (
            str(self.folder)
            if self.folder
            else str(Path.home())
        )

        selected = (
            QFileDialog.getExistingDirectory(
                self,
                "Select Wallpaper Folder",
                start_folder,
            )
        )

        if selected:
            self.set_folder(selected)

    def open_folder(self) -> None:
        if not self.folder:
            self.select_folder()
            return

        self.folder.mkdir(
            parents=True,
            exist_ok=True,
        )

        QDesktopServices.openUrl(
            self.folder.as_uri()
        )

    # ==================================================
    # Right-click menu
    # ==================================================
    def contextMenuEvent(self, event) -> None:
        menu = QMenu(self)

        select_folder_action = menu.addAction(
            "Select Wallpaper Folder..."
        )

        open_folder_action = menu.addAction(
            "Open Wallpaper Folder"
        )

        refresh_action = menu.addAction(
            "Refresh Folder"
        )

        menu.addSeparator()

        interval_action = menu.addAction(
            "Change Interval "
            f"({self.interval_seconds}s)..."
        )

        order_menu = menu.addMenu("Order")

        random_action = order_menu.addAction(
            "Random / Shuffle"
        )

        sequential_action = order_menu.addAction(
            "Sequential"
        )

        order_group = QActionGroup(self)
        order_group.setExclusive(True)

        order_group.addAction(random_action)
        order_group.addAction(
            sequential_action
        )

        random_action.setCheckable(True)
        sequential_action.setCheckable(True)

        random_action.setChecked(
            self.random_order
        )

        sequential_action.setChecked(
            not self.random_order
        )

        transition_menu = menu.addMenu(
            "Transition"
        )

        fade_action = transition_menu.addAction(
            "Fade"
        )

        swipe_left_action = (
            transition_menu.addAction(
                "Swipe Left"
            )
        )

        swipe_right_action = (
            transition_menu.addAction(
                "Swipe Right"
            )
        )

        none_action = transition_menu.addAction(
            "None"
        )

        transition_group = QActionGroup(self)
        transition_group.setExclusive(True)

        for action in (
            fade_action,
            swipe_left_action,
            swipe_right_action,
            none_action,
        ):
            action.setCheckable(True)
            transition_group.addAction(action)

        fade_action.setChecked(
            self.transition == "fade"
        )

        swipe_left_action.setChecked(
            self.transition == "swipe_left"
        )

        swipe_right_action.setChecked(
            self.transition == "swipe_right"
        )

        none_action.setChecked(
            self.transition == "none"
        )

        scale_menu = menu.addMenu("Scaling")

        auto_action = scale_menu.addAction(
            "Automatic"
        )

        fill_action = scale_menu.addAction(
            "Fill"
        )

        fit_action = scale_menu.addAction(
            "Fit"
        )

        stretch_action = scale_menu.addAction(
            "Stretch"
        )

        scale_group = QActionGroup(self)
        scale_group.setExclusive(True)

        for action in (
            auto_action,
            fill_action,
            fit_action,
            stretch_action,
        ):
            action.setCheckable(True)
            scale_group.addAction(action)

        auto_action.setChecked(
            self.scale_mode == "auto"
        )

        fill_action.setChecked(
            self.scale_mode == "fill"
        )

        fit_action.setChecked(
            self.scale_mode == "fit"
        )

        stretch_action.setChecked(
            self.scale_mode == "stretch"
        )

        menu.addSeparator()

        previous_action = menu.addAction(
            "Previous Wallpaper"
        )

        next_action = menu.addAction(
            "Next Wallpaper"
        )

        pause_action = menu.addAction(
            "Resume Slideshow"
            if self.paused
            else "Pause Slideshow"
        )

        selected_action = menu.exec(
            event.globalPos()
        )

        if selected_action == select_folder_action:
            self.select_folder()

        elif selected_action == open_folder_action:
            self.open_folder()

        elif selected_action == refresh_action:
            self.refresh_images()

        elif selected_action == interval_action:
            self._ask_for_interval()

        elif selected_action == random_action:
            self.set_random_order(True)

        elif selected_action == sequential_action:
            self.set_random_order(False)

        elif selected_action == fade_action:
            self.set_transition("fade")

        elif selected_action == swipe_left_action:
            self.set_transition("swipe_left")

        elif selected_action == swipe_right_action:
            self.set_transition("swipe_right")

        elif selected_action == none_action:
            self.set_transition("none")

        elif selected_action == auto_action:
            self.set_scale_mode("auto")

        elif selected_action == fill_action:
            self.set_scale_mode("fill")

        elif selected_action == fit_action:
            self.set_scale_mode("fit")

        elif selected_action == stretch_action:
            self.set_scale_mode("stretch")

        elif selected_action == previous_action:
            self.previous_wallpaper()

        elif selected_action == next_action:
            self.next_wallpaper()

        elif selected_action == pause_action:
            self.toggle_pause()

    # ==================================================
    # Image selection
    # ==================================================
    def _show_current_or_next(
        self,
        *,
        animate: bool,
    ) -> None:
        if self._current_path in self._images:
            path = self._current_path
        else:
            path = self._choose_next_image()

        if path:
            self._display_image(
                path,
                animate=animate,
            )

    def _choose_next_image(
        self,
    ) -> Optional[Path]:
        if not self._images:
            return None

        if len(self._images) == 1:
            return self._images[0]

        if self.random_order:
            if not self._shuffle_queue:
                self._shuffle_queue = list(
                    self._images
                )

                random.shuffle(
                    self._shuffle_queue
                )

                if (
                    self._current_path
                    and self._shuffle_queue[-1]
                    == self._current_path
                ):
                    self._shuffle_queue.insert(
                        0,
                        self._shuffle_queue.pop(),
                    )

            return self._shuffle_queue.pop()

        self._current_index = (
            self._current_index + 1
        ) % len(self._images)

        return self._images[
            self._current_index
        ]

    # ==================================================
    # Transitions
    # ==================================================
    def _display_image(
        self,
        path: Path,
        *,
        animate: bool,
    ) -> None:
        pixmap = QPixmap(str(path))

        if pixmap.isNull():
            self._show_error(
                "Unable to load wallpaper:\n"
                f"{path}"
            )
            return

        self._pending_path = path

        if (
            not animate
            or self.transition == "none"
        ):
            self._apply_pending_image()
            return

        if self.transition == "fade":
            self._start_fade()
        else:
            self._start_swipe()

    def _start_fade(self) -> None:
        self._fade_animation.stop()
        self._fade_phase = "out"

        self._fade_animation.setStartValue(
            self._opacity_effect.opacity()
        )

        self._fade_animation.setEndValue(0.0)
        self._fade_animation.start()

    def _on_fade_finished(self) -> None:
        if self._fade_phase == "out":
            self._apply_pending_image(
                emit_signal=False
            )

            self._fade_phase = "in"

            self._fade_animation.setStartValue(
                0.0
            )

            self._fade_animation.setEndValue(
                1.0
            )

            self._fade_animation.start()

        elif self._fade_phase == "in":
            self._fade_phase = "idle"

            if self._current_path:
                self.wallpaper_changed.emit(
                    str(self._current_path)
                )

    def _start_swipe(self) -> None:
        self._swipe_animation.stop()

        self._transition_origin = self.pos()

        parent = self.parentWidget()

        self._transition_distance = (
            parent.width()
            if parent
            else max(self.width(), 300)
        )

        direction = (
            -1
            if self.transition == "swipe_left"
            else 1
        )

        end_position = QPoint(
            self._transition_origin.x()
            + (
                direction
                * self._transition_distance
            ),
            self._transition_origin.y(),
        )

        self._swipe_phase = "out"

        self._swipe_animation.setStartValue(
            self._transition_origin
        )

        self._swipe_animation.setEndValue(
            end_position
        )

        self._swipe_animation.start()

    def _on_swipe_finished(self) -> None:
        if self._swipe_phase == "out":
            self._apply_pending_image(
                emit_signal=False
            )

            direction = (
                -1
                if self.transition == "swipe_left"
                else 1
            )

            start_position = QPoint(
                self._transition_origin.x()
                - (
                    direction
                    * self._transition_distance
                ),
                self._transition_origin.y(),
            )

            self.move(start_position)

            self._swipe_phase = "in"

            self._swipe_animation.setStartValue(
                start_position
            )

            self._swipe_animation.setEndValue(
                self._transition_origin
            )

            self._swipe_animation.start()

        elif self._swipe_phase == "in":
            self._swipe_phase = "idle"

            self.move(
                self._transition_origin
            )

            if self._current_path:
                self.wallpaper_changed.emit(
                    str(self._current_path)
                )

    def _apply_pending_image(
        self,
        *,
        emit_signal: bool = True,
    ) -> None:
        if not self._pending_path:
            return

        pixmap = QPixmap(
            str(self._pending_path)
        )

        if pixmap.isNull():
            return

        self._current_path = (
            self._pending_path
        )

        self._source_pixmap = pixmap
        self._pending_path = None

        if self._current_path in self._images:
            self._current_index = (
                self._images.index(
                    self._current_path
                )
            )

        self._update_scaled_pixmap()

        if emit_signal:
            self.wallpaper_changed.emit(
                str(self._current_path)
            )

    def _transition_running(self) -> bool:
        return (
            self._fade_phase != "idle"
            or self._swipe_phase != "idle"
        )

    # ==================================================
    # Scaling
    # ==================================================
    def _automatic_scale_mode(self) -> str:
        """
        Choose the best scaling mode from the image and widget dimensions.

        Similar aspect ratios use ``fill``. Very different aspect ratios,
        such as a vertical image in a wide widget, use ``fit`` so the
        entire image remains visible.
        """
        if self._source_pixmap.isNull():
            return "fit"

        target_size = self.contentsRect().size()

        if (
            target_size.width() <= 0
            or target_size.height() <= 0
        ):
            return "fit"

        image_ratio = (
            self._source_pixmap.width()
            / max(self._source_pixmap.height(), 1)
        )

        widget_ratio = (
            target_size.width()
            / max(target_size.height(), 1)
        )

        relative_difference = abs(
            image_ratio - widget_ratio
        ) / max(widget_ratio, 0.01)

        if relative_difference <= 0.20:
            return "fill"

        return "fit"

    def _update_scaled_pixmap(self) -> None:
        if self._source_pixmap.isNull():
            return

        target_size = self.contentsRect().size()

        if (
            target_size.width() <= 0
            or target_size.height() <= 0
        ):
            return

        effective_mode = self.scale_mode

        if effective_mode == "auto":
            effective_mode = (
                self._automatic_scale_mode()
            )

        if effective_mode == "stretch":
            scaled = self._source_pixmap.scaled(
                target_size,
                Qt.IgnoreAspectRatio,
                Qt.SmoothTransformation,
            )

        elif effective_mode == "fit":
            scaled = self._source_pixmap.scaled(
                target_size,
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )

        else:
            scaled = self._source_pixmap.scaled(
                target_size,
                Qt.KeepAspectRatioByExpanding,
                Qt.SmoothTransformation,
            )

            x = max(
                0,
                (
                    scaled.width()
                    - target_size.width()
                ) // 2,
            )

            y = max(
                0,
                (
                    scaled.height()
                    - target_size.height()
                ) // 2,
            )

            scaled = scaled.copy(
                x,
                y,
                min(
                    target_size.width(),
                    scaled.width(),
                ),
                min(
                    target_size.height(),
                    scaled.height(),
                ),
            )

        self.setText("")
        self.setPixmap(scaled)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_scaled_pixmap()

    # ==================================================
    # Settings
    # ==================================================
    def _ask_for_interval(self) -> None:
        seconds, accepted = QInputDialog.getInt(
            self,
            "Wallpaper Interval",
            "Seconds between wallpapers:",
            self.interval_seconds,
            5,
            86400,
            5,
        )

        if accepted:
            self.set_interval(seconds)

    def _load_settings(self) -> None:
        folder_value = self._settings.value(
            "folder",
            "",
            str,
        )

        if folder_value:
            self.folder = Path(folder_value)

        self.interval_seconds = max(
            5,
            self._settings.value(
                "interval_seconds",
                20,
                int,
            ),
        )

        self.random_order = self._settings.value(
            "random_order",
            True,
            bool,
        )

        self.transition = self._settings.value(
            "transition",
            "fade",
            str,
        )

        if self.transition == "swipe":
            self.transition = "swipe_left"

        if self.transition not in {
            "fade",
            "swipe_left",
            "swipe_right",
            "none",
        }:
            self.transition = "fade"

        self.scale_mode = self._settings.value(
            "scale_mode",
            "auto",
            str,
        )

        if self.scale_mode not in {
            "auto",
            "fill",
            "fit",
            "stretch",
        }:
            self.scale_mode = "auto"

        self.paused = self._settings.value(
            "paused",
            False,
            bool,
        )

    def _save_settings(self) -> None:
        data = {
            "folder": (
                str(self.folder)
                if self.folder
                else ""
            ),
            "interval_seconds": (
                self.interval_seconds
            ),
            "random_order": self.random_order,
            "transition": self.transition,
            "scale_mode": self.scale_mode,
            "paused": self.paused,
        }

        for key, value in data.items():
            self._settings.setValue(
                key,
                value,
            )

        self._settings.sync()
        self.settings_changed.emit(data)

    # ==================================================
    # Errors
    # ==================================================
    def _show_error(
        self,
        message: str,
    ) -> None:
        self.error_occurred.emit(message)

        QMessageBox.warning(
            self,
            "Wallpaper Error",
            message,
        )