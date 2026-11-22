"""A tiny PDF writer for the ingestion eval: text in Helvetica and ruled
lines, enough to make a page with paragraphs and a bordered table — the way
an exported report looks — without a PDF library."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Page:
    width: float = 612
    height: float = 792
    ops: list[str] = field(default_factory=list)

    def text(self, x: float, y: float, s: str, size: float = 10) -> None:
        """*y* from the top of the page."""
        escaped = s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        self.ops.append(f"BT /F1 {size} Tf {x:.1f} {self.height - y:.1f} Td ({escaped}) Tj ET")

    def line(self, x1: float, y1: float, x2: float, y2: float) -> None:
        self.ops.append(f"{x1:.1f} {self.height - y1:.1f} m {x2:.1f} {self.height - y2:.1f} l S")

    def paragraph(self, x: float, y: float, s: str, width_chars: int = 95, size: float = 10, leading: float = 13) -> float:
        """Wrapped text; returns the y below it."""
        words, line = s.split(), ""
        for word in words:
            if line and len(line) + 1 + len(word) > width_chars:
                self.text(x, y, line, size)
                y, line = y + leading, word
            else:
                line = f"{line} {word}".strip()
        if line:
            self.text(x, y, line, size)
            y += leading
        return y + leading / 2

    def table(self, x: float, y: float, rows: list[list[str]], widths: list[float], row_h: float = 16) -> float:
        """A bordered grid; returns the y below it."""
        total = sum(widths)
        for i, row in enumerate(rows):
            top = y + i * row_h
            cx = x
            for cell, w in zip(row, widths):
                self.text(cx + 4, top + row_h - 4.5, cell, 9)
                cx += w
            self.line(x, top, x + total, top)
        bottom = y + len(rows) * row_h
        self.line(x, bottom, x + total, bottom)
        cx = x
        for w in [0, *widths]:
            cx += w
            self.line(cx, y, cx, bottom)
        return bottom + 14


def build(pages: list[Page]) -> bytes:
    objects: list[bytes] = []

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    catalog = add(b"")  # filled once the page tree number is known
    tree = add(b"")
    font = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    kids = []
    for page in pages:
        stream = "\n".join(page.ops).encode("latin-1")
        content = add(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
        kids.append(add(
            f"<< /Type /Page /Parent {tree} 0 R /MediaBox [0 0 {page.width:.0f} {page.height:.0f}] "
            f"/Resources << /Font << /F1 {font} 0 R >> >> /Contents {content} 0 R >>".encode()
        ))
    objects[catalog - 1] = f"<< /Type /Catalog /Pages {tree} 0 R >>".encode()
    objects[tree - 1] = f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] /Count {len(kids)} >>".encode()

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root {catalog} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def scanned(lines: list[str]) -> bytes:
    """A page that is only an image of text (a scan): no text layer."""
    import io

    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("L", (1700, 2200), 255)
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=40)
    y = 150
    for line in lines:
        draw.text((140, y), line, fill=0, font=font)
        y += 70
    out = io.BytesIO()
    image.save(out, "PDF", resolution=200)
    return out.getvalue()
