"""Render docs/PLAN.md to docs/PLAN.pdf with the standard library."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs" / "PLAN.md"
DEST = ROOT / "docs" / "PLAN.pdf"


def plain(text: str) -> str:
    replacements = {
        "\u2014": "-",
        "\u2013": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u00a0": " ",
        "`": "",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text.encode("latin-1", "replace").decode("latin-1")


def lines_from_markdown(text: str) -> list[str]:
    output = []
    for raw in text.splitlines():
        line = raw.rstrip()
        if line.startswith("#"):
            title = line.lstrip("#").strip()
            output.append("")
            output.append(title.upper())
            continue
        if line.startswith("- "):
            output.append("  * " + line[2:])
            continue
        output.append(line)
    wrapped = []
    for line in output:
        if len(line) <= 92:
            wrapped.append(line)
            continue
        words = line.split(" ")
        current = ""
        for word in words:
            trial = word if not current else current + " " + word
            if len(trial) <= 92:
                current = trial
            else:
                wrapped.append(current)
                current = word
        if current:
            wrapped.append(current)
    return [plain(line) for line in wrapped]


def build_pdf(lines: list[str]) -> bytes:
    pages: list[list[str]] = []
    page: list[str] = []
    for line in lines:
        page.append(line)
        if len(page) >= 48:
            pages.append(page)
            page = []
    if page:
        pages.append(page)

    objects: list[bytes] = []

    def add(payload: str | bytes) -> int:
        if isinstance(payload, str):
            payload = payload.encode("latin-1")
        objects.append(payload)
        return len(objects)

    add("<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{3 + i * 2} 0 R" for i in range(len(pages)))
    add(f"<< /Type /Pages /Count {len(pages)} /Kids [{kids}] >>")
    font_id = 3 + len(pages) * 2
    for index, page_lines in enumerate(pages):
        content_id = 4 + index * 2
        add(
            "<< /Type /Page /Parent 2 0 R "
            "/MediaBox [0 0 612 792] "
            f"/Contents {content_id} 0 R "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> >>"
        )
        commands = ["BT", "/F1 10 Tf", "50 760 Td", "14 TL"]
        for line_index, line in enumerate(page_lines):
            escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            if line_index == 0:
                commands.append(f"({escaped}) Tj")
            else:
                commands.append(f"T* ({escaped}) Tj")
        commands.append("ET")
        stream = "\n".join(commands).encode("latin-1")
        add(f"<< /Length {len(stream)} >>\nstream\n".encode("latin-1") + stream + b"\nendstream")
    add("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, payload in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{number} 0 obj\n".encode("latin-1"))
        output.extend(payload)
        output.extend(b"\nendobj\n")
    xref = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("latin-1"))
    output.extend(
        f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode("latin-1")
    )
    return bytes(output)


def main() -> None:
    pdf = build_pdf(lines_from_markdown(SOURCE.read_text()))
    DEST.write_bytes(pdf)
    print(f"wrote {DEST} ({len(pdf)} bytes)")


if __name__ == "__main__":
    main()
