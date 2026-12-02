import sys

from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QVBoxLayout,
    QWidget,
)

from qtplus import WallpaperWidget


class DemoWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("Wallpaper Demo")
        self.resize(1000, 650)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        layout = QVBoxLayout(central_widget)

        self.wallpaper = WallpaperWidget()
        layout.addWidget(self.wallpaper)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("Wallpaper Demo")

    window = DemoWindow()
    window.show()

    sys.exit(app.exec())
