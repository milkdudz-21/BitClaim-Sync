"""Render the vector mark to native Windows icon sizes, including high DPI."""
import struct
from pathlib import Path
from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

root = Path(__file__).parent / 'assets'
svg = QSvgRenderer(str(root / 'claim.svg'))
assert svg.isValid()
images = []
for size in (16,20,24,32,40,48,64,96,128,256):
    canvas = QImage(1024,1024,QImage.Format_ARGB32_Premultiplied)
    canvas.fill(Qt.transparent)
    painter = QPainter(canvas)
    svg.render(painter)
    painter.end()
    target = canvas.scaled(size,size,Qt.KeepAspectRatio,Qt.SmoothTransformation)
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    assert target.save(buf,'PNG')
    images.append((size,bytes(buf.data())))
header = struct.pack('<HHH',0,1,len(images))
offset = 6 + 16*len(images)
for size,data in images:
    header += struct.pack('<BBBBHHII',size%256,size%256,0,0,1,32,len(data),offset)
    offset += len(data)
(root/'claim.ico').write_bytes(header+b''.join(data for _,data in images))
