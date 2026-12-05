"""Erzeugt aus docs/Anleitung.md die PDF-Anleitung (nur mit PySide6, ohne weitere Pakete).

Aufruf im Projektordner:  py tools/anleitung_pdf.py [ziel.pdf]
Vorgabe:                  dist/installer/MegaIO-Anleitung-<Version>.pdf
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from PySide6.QtCore import QMarginsF, QRectF, QSizeF, Qt, QUrl  # noqa: E402
from PySide6.QtGui import (QAbstractTextDocumentLayout, QColor, QFont, QGuiApplication, QImage,  # noqa: E402
                           QPageLayout, QPageSize, QPainter, QPalette, QPdfWriter, QTextCharFormat, QTextCursor, QTextDocument, QTextFormat, QTextFrameFormat,
                           QTextLength, QTextTable)

from app import __version__  # noqa: E402

DOCS = os.path.join(ROOT, "docs")
DPI = 144
ACCENT = QColor("#1f7a80")
HEADING_SIZE = {1: 3, 2: 2, 3: 1}  # Qt-Stufen über der Grundschrift


def style_blocks(doc: QTextDocument, width: float):
    """Überschriften, Abstände, Zitate und Bildgrößen setzen. width = Satzbreite in 96-dpi-Pixeln."""
    block = doc.begin()
    images = []
    while block.isValid():
        cursor = QTextCursor(block)
        fmt = block.blockFormat()
        level = fmt.headingLevel()
        it = block.begin()
        while not it.atEnd():
            frag = it.fragment()
            if frag.charFormat().isImageFormat():
                images.append((frag.position(), frag.length(), frag.charFormat().toImageFormat()))
            it += 1
        if level:
            fmt.setTopMargin(16 if level == 2 else 8)
            fmt.setBottomMargin(8)
            fmt.setPageBreakPolicy(QTextFormat.PageBreakFlag.PageBreak_Auto)
            cursor.setBlockFormat(fmt)
            chars = QTextCharFormat()
            chars.setProperty(QTextFormat.Property.FontSizeAdjustment, HEADING_SIZE.get(level, 0))
            chars.setFontWeight(QFont.Weight.Bold)
            chars.setForeground(ACCENT)
            cursor.setPosition(block.position())
            cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
            cursor.mergeCharFormat(chars)
        elif fmt.intProperty(QTextFormat.Property.BlockQuoteLevel):
            fmt.setBackground(QColor("#fdf3e1"))
            fmt.setLeftMargin(8)
            fmt.setRightMargin(8)
            fmt.setTopMargin(6)
            fmt.setBottomMargin(8)
            cursor.setBlockFormat(fmt)
        elif cursor.currentTable() is None and block.textList() is None:
            fmt.setBottomMargin(7)
            cursor.setBlockFormat(fmt)
        block = block.next()
    for position, length, image in images:
        picture = QImage(os.path.join(DOCS, image.name()))
        if picture.isNull():
            sys.exit(f"Bild fehlt: {image.name()}")
        w = min(width, picture.width() * 0.52)
        image.setWidth(w)
        image.setHeight(w * picture.height() / picture.width())
        cursor = QTextCursor(doc)
        cursor.setPosition(position)
        cursor.setPosition(position + length, QTextCursor.MoveMode.KeepAnchor)
        cursor.setCharFormat(image)


def style_tables(doc: QTextDocument):
    frames = list(doc.rootFrame().childFrames())
    for frame in frames:
        if not isinstance(frame, QTextTable):
            continue
        fmt = frame.format().toTableFormat()
        fmt.setBorder(1)
        fmt.setBorderBrush(QColor("#c9ced4"))
        fmt.setBorderStyle(QTextFrameFormat.BorderStyle.BorderStyle_Solid)
        fmt.setBorderCollapse(True)
        fmt.setCellPadding(4)
        fmt.setCellSpacing(0)
        fmt.setTopMargin(4)
        fmt.setBottomMargin(10)
        fmt.setHeaderRowCount(1)
        fmt.setWidth(QTextLength(QTextLength.Type.PercentageLength, 100))
        frame.setFormat(fmt)
        for column in range(frame.columns()):
            cell = frame.cellAt(0, column)
            cell_fmt = cell.format()
            cell_fmt.setBackground(QColor("#e4f1f2"))
            cell.setFormat(cell_fmt)


def render(target: str):
    writer = QPdfWriter(target)
    writer.setResolution(DPI)
    writer.setTitle(f"MegaIO {__version__} – Anleitung")
    writer.setCreator("MegaIO")
    writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait,
                                     QMarginsF(18, 16, 18, 14), QPageLayout.Unit.Millimeter))
    page_w, page_h = writer.width(), writer.height()
    footer = DPI * 0.32
    body = QSizeF(page_w, page_h - footer)

    doc = QTextDocument()
    doc.documentLayout().setPaintDevice(writer)
    doc.setDefaultFont(QFont("Segoe UI" if os.name == "nt" else "DejaVu Sans", 10))
    doc.setDocumentMargin(0)
    doc.setBaseUrl(QUrl.fromLocalFile(DOCS + os.sep))
    with open(os.path.join(DOCS, "Anleitung.md"), encoding="utf-8") as f:
        text = f.read().replace("# MegaIO – Anleitung", f"# MegaIO {__version__} – Anleitung", 1)
    doc.setMarkdown(text)
    style_blocks(doc, page_w * 96 / DPI - 2)
    style_tables(doc)
    doc.setPageSize(body)  # erst jetzt umbrechen, sonst stimmt die Anordnung nach den Änderungen nicht

    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Text, QColor("#1c2024"))
    palette.setColor(QPalette.ColorRole.Link, ACCENT)
    painter = QPainter(writer)
    pages = doc.pageCount()
    for page in range(pages):
        if page:
            writer.newPage()
        painter.save()
        painter.translate(0, -page * body.height())
        context = QAbstractTextDocumentLayout.PaintContext()
        context.palette = palette  # sonst gilt das Design von Windows (dunkel = weiße Schrift)
        context.clip = QRectF(0, page * body.height(), body.width(), body.height())
        painter.setClipRect(context.clip.adjusted(0, 0, 0, -3))  # sonst blitzt die nächste Seite durch
        doc.documentLayout().draw(painter, context)
        painter.restore()
        painter.setPen(QColor("#7a828a"))
        painter.setFont(QFont(doc.defaultFont().family(), 8))
        painter.drawText(QRectF(0, page_h - footer * 0.6, page_w, footer * 0.6),
                         Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom,
                         f"MegaIO {__version__}  ·  Seite {page + 1} von {pages}")
    painter.end()
    print(f"{target}: {pages} Seiten")


if __name__ == "__main__":
    app = QGuiApplication(sys.argv)
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "dist", "installer",
                                                            f"MegaIO-Anleitung-{__version__}.pdf")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    render(os.path.abspath(out))
