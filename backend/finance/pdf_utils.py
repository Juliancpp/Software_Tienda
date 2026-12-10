"""
Generador liviano de documentos PDF en Python puro (sin dependencias externas).
Compatible con Fedora Linux y Windows, con soporte de caracteres españoles (WinAnsi / Latin-1)
y paginación automática para reportes gerenciales, órdenes de compra y comprobantes no fiscales.
"""

from __future__ import annotations

from io import BytesIO
from typing import Sequence


def _pdf_escape(text: str) -> bytes:
    """Codifica texto a Latin-1 (WinAnsiEncoding) escapando paréntesis y barras."""
    clean = (
        str(text or "")
        .replace("\u2014", "-")
        .replace("\u2013", "-")
        .replace("\u2022", "*")
        .replace("\u2212", "-")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u00a0", " ")
    )
    raw = clean.encode("latin-1", errors="replace")
    out = bytearray()
    for b in raw:
        if b in (ord("("), ord(")"), ord("\\")):
            out.append(ord("\\"))
        out.append(b)
    return bytes(out)


def _wrap_text(text: str, max_chars: int) -> list[str]:
    words = str(text or "").split()
    if not words:
        return [""]
    lines: list[str] = []
    current = words[0]
    for w in words[1:]:
        if len(current) + 1 + len(w) <= max_chars:
            current = f"{current} {w}"
        else:
            lines.append(current)
            current = w
    lines.append(current)
    return lines


def build_simple_pdf(
    *,
    brand_name: str,
    title: str,
    subtitle: str = "",
    meta_lines: Sequence[str] = (),
    kpis: Sequence[tuple[str, str]] = (),
    table_headers: Sequence[str] = (),
    table_rows: Sequence[Sequence[str]] = (),
    summary_lines: Sequence[str] = (),
    footer_note: str = "",
    page_width: int = 595,
    page_height: int = 842,
) -> bytes:
    """Construye un documento PDF 1.4 válido y multipágina."""
    margin_x = 40
    top_y = page_height - 45
    bottom_y = 55

    pages_streams: list[list[bytes]] = [[]]
    y = top_y

    def add_cmd(cmd: bytes):
        pages_streams[-1].append(cmd)

    def ensure_space(needed: int):
        nonlocal y
        if y - needed < bottom_y:
            pages_streams.append([])
            y = top_y

    def draw_text(x: float, ypos: float, text: str, size: int = 9, bold: bool = False, rgb=(0.06, 0.09, 0.16)):
        font = b"/F2" if bold else b"/F1"
        r, g, b = rgb
        add_cmd(
            f"BT {font.decode()} {size} Tf {r:.3f} {g:.3f} {b:.3f} rg {x:.1f} {ypos:.1f} Td (".encode("ascii")
            + _pdf_escape(text)
            + b") Tj ET"
        )

    def draw_line(x1: float, y1: float, x2: float, y2: float, gray: float = 0.85):
        add_cmd(
            f"{gray:.2f} G 0.6 w {x1:.1f} {y1:.1f} m {x2:.1f} {y2:.1f} l S 0 G".encode("ascii")
        )

    def draw_rect(x: float, ypos: float, w: float, h: float, fill_rgb=(0.95, 0.97, 0.98)):
        r, g, b = fill_rgb
        add_cmd(
            f"{r:.3f} {g:.3f} {b:.3f} rg {x:.1f} {ypos:.1f} {w:.1f} {h:.1f} re f 0 0 0 rg".encode("ascii")
        )

    # Encabezado de marca
    draw_rect(margin_x, y - 34, page_width - 2 * margin_x, 42, (0.06, 0.11, 0.18))
    draw_text(margin_x + 12, y - 10, brand_name.upper(), size=11, bold=True, rgb=(0.20, 0.83, 0.60))
    draw_text(margin_x + 12, y - 26, title, size=12, bold=True, rgb=(1.0, 1.0, 1.0))
    y -= 48

    if subtitle:
        draw_text(margin_x, y, subtitle, size=9, rgb=(0.35, 0.42, 0.50))
        y -= 15

    for line in meta_lines:
        ensure_space(14)
        draw_text(margin_x, y, line, size=8, rgb=(0.30, 0.36, 0.45))
        y -= 12

    y -= 6
    draw_line(margin_x, y, page_width - margin_x, y)
    y -= 14

    # KPIs en filas de 3
    if kpis:
        usable_w = page_width - 2 * margin_x
        cols = min(3, len(kpis))
        col_w = (usable_w - (cols - 1) * 8) / cols
        for idx in range(0, len(kpis), cols):
            ensure_space(40)
            chunk = kpis[idx : idx + cols]
            for c_idx, (k_label, k_val) in enumerate(chunk):
                bx = margin_x + c_idx * (col_w + 8)
                draw_rect(bx, y - 28, col_w, 34, (0.96, 0.98, 0.99))
                draw_text(bx + 8, y - 8, k_label[:34], size=7, rgb=(0.38, 0.44, 0.52))
                draw_text(bx + 8, y - 22, str(k_val)[:28], size=10, bold=True, rgb=(0.06, 0.09, 0.16))
            y -= 42

    # Tabla
    if table_headers:
        usable_w = page_width - 2 * margin_x
        n_cols = len(table_headers)
        col_w = usable_w / max(1, n_cols)
        max_chars = max(8, int(col_w / 4.8))

        def draw_table_header():
            nonlocal y
            ensure_space(24)
            draw_rect(margin_x, y - 14, usable_w, 18, (0.92, 0.94, 0.96))
            for i, h in enumerate(table_headers):
                draw_text(margin_x + i * col_w + 4, y - 9, str(h)[:max_chars], size=7, bold=True)
            y -= 20

        draw_table_header()
        for r_idx, row in enumerate(table_rows):
            if y - 16 < bottom_y:
                pages_streams.append([])
                y = top_y
                draw_table_header()
            if r_idx % 2 == 1:
                draw_rect(margin_x, y - 11, usable_w, 15, (0.98, 0.99, 0.995))
            for i, cell in enumerate(row[:n_cols]):
                draw_text(margin_x + i * col_w + 4, y - 7, str(cell)[:max_chars], size=7)
            y -= 15
        y -= 8

    # Resumen ejecutivo / recomendaciones
    if summary_lines:
        ensure_space(26)
        draw_line(margin_x, y, page_width - margin_x, y)
        y -= 14
        draw_text(margin_x, y, "Resumen y observaciones", size=9, bold=True)
        y -= 14
        for s_line in summary_lines:
            for wrapped in _wrap_text(s_line, 95):
                ensure_space(13)
                draw_text(margin_x, y, wrapped, size=8, rgb=(0.20, 0.25, 0.33))
                y -= 12
            y -= 2

    # Pie de página en cada página
    total_pages = len(pages_streams)
    for p_idx, stream_cmds in enumerate(pages_streams, start=1):
        footer = footer_note or "Documento interno generado por POS Manager. No válido como comprobante tributario SRI."
        stream_cmds.append(
            f"0.85 G 0.5 w {margin_x} 38 m {page_width - margin_x} 38 l S 0 G".encode("ascii")
        )
        stream_cmds.append(
            f"BT /F1 7 Tf 0.45 0.50 0.56 rg {margin_x} 26 Td (".encode("ascii")
            + _pdf_escape(footer[:105])
            + b") Tj ET"
        )
        stream_cmds.append(
            f"BT /F1 7 Tf 0.45 0.50 0.56 rg {page_width - 95} 26 Td (".encode("ascii")
            + _pdf_escape(f"Pág. {p_idx}/{total_pages}")
            + b") Tj ET"
        )

    # Ensamblar estructura de objetos PDF
    objects: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    font_regular_id = add_obj(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    )
    font_bold_id = add_obj(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"
    )

    page_ids: list[int] = []
    # Placeholder para Pages (se rellena después)
    pages_id = add_obj(b"")

    for cmds in pages_streams:
        content_bytes = b"\n".join(cmds)
        stream_obj = (
            f"<< /Length {len(content_bytes)} >>\nstream\n".encode("ascii")
            + content_bytes
            + b"\nendstream"
        )
        content_id = add_obj(stream_obj)
        page_obj = (
            f"<< /Type /Page /Parent {pages_id} 0 R "
            f"/MediaBox [0 0 {page_width} {page_height}] "
            f"/Resources << /Font << /F1 {font_regular_id} 0 R /F2 {font_bold_id} 0 R >> >> "
            f"/Contents {content_id} 0 R >>"
        ).encode("ascii")
        page_ids.append(add_obj(page_obj))

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_id - 1] = (
        f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_ids)} >>"
    ).encode("ascii")

    catalog_id = add_obj(f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii"))

    buf = BytesIO()
    buf.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for idx, obj in enumerate(objects, start=1):
        offsets.append(buf.tell())
        buf.write(f"{idx} 0 obj\n".encode("ascii"))
        buf.write(obj)
        buf.write(b"\nendobj\n")

    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    buf.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode("ascii"))

    buf.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "ascii"
        )
    )
    return buf.getvalue()
