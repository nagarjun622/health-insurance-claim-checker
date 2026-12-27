import sys
import pymupdf


def clean(text):
    return " ".join((text or "").replace("|", "/").split())


def table_to_markdown(table):
    texts = table.extract()
    boxes = [row.cells for row in table.rows]

    # Leave out rows that have no cells at all
    keep = [r for r, row in enumerate(boxes) if any(row)]
    texts = [texts[r] for r in keep]
    boxes = [boxes[r] for r in keep]
    columns = len(texts[0])

    # Remember where every real cell sits on the page, and its text
    cells = []
    for r, row in enumerate(boxes):
        for c, box in enumerate(row):
            if box:
                cells.append((box, clean(texts[r][c])))

    # Find the middle of each row and column, using its smallest cell
    row_middle = []
    for row in boxes:
        box = min((b for b in row if b), key=lambda b: b[3] - b[1])
        row_middle.append((box[1] + box[3]) / 2)

    column_middle = []
    for c in range(columns):
        found = [row[c] for row in boxes if row[c]]
        if found:
            box = min(found, key=lambda b: b[2] - b[0])
            column_middle.append((box[0] + box[2]) / 2)
        else:
            column_middle.append(None)

    # For each position, use the cell that covers it. Merged cells cover several.
    rows = []
    for y in row_middle:
        values = []
        for x in column_middle:
            value = ""
            for (x0, y0, x1, y1), text in cells:
                if x is not None and x0 <= x <= x1 and y0 <= y <= y1:
                    value = text
                    break
            values.append(value)
        rows.append(values)

    if table.header.external:
        rows.insert(0, [clean(name) for name in table.header.names])

    # Leave out columns that are completely empty
    used = [c for c in range(columns) if any(row[c] for row in rows)]
    rows = [[row[c] for c in used] for row in rows]

    lines = ["| " + " | ".join(row) + " |" for row in rows]
    lines.insert(1, "|" + "---|" * len(used))
    return "\n".join(lines)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Use it like this: python src\\tables.py star_family_health_optima 11")

    with pymupdf.open(f"data/policies/{sys.argv[1]}.pdf") as doc:
        page = doc[int(sys.argv[2]) - 1]
        for table in page.find_tables().tables:
            print("\n" + table_to_markdown(table))