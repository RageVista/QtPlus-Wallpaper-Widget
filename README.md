# qtplus WallpaperWidget

This package contains one reusable PySide6 widget:

```python
from qtplus import WallpaperWidget
```

## Use

Copy the `qtplus` folder into your project.

Then:

```python
from qtplus import WallpaperWidget
```

Inside your page or window:

```python
self.wallpaper = WallpaperWidget()
layout.addWidget(self.wallpaper)
```

That is the complete setup.

The widget includes its own:

- wallpaper folder selection
- folder opening
- image refresh
- timer
- random and sequential order
- fade transition
- swipe left transition
- swipe right transition
- fill, fit and stretch scaling
- next and previous wallpaper controls
- pause and resume
- saved settings

Right-click the wallpaper to access all options.

The parent application controls the widget size through its layout.

## Development installation

Requires Python 3.10 or later and PySide6. From the repository root:

```bash
python -m pip install -e .
python demo.py
```

Version 0.1.0 is a development baseline. Runtime validation and licensing are pending. The package is not yet published to PyPI.
