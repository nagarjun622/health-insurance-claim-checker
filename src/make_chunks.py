import json
import re
from collections import Counter
from pathlib import Path

import pymupdf

from tables import table_to_markdown

MAX_CHARS = 900       # biggest size of a normal chunk
TABLE_CHARS = 500     # smaller for tables, so each part is about fewer things
OVERLAP_CHARS = 200   # a short last piece is repeated in the next chunk
TITLE_CHARS = 100     # how much text to take from above a table
RULE_CHARS = 2000     # how far a rule heading can reach
CARRY_CHARS = 250     # how much text to carry over from the page before


def clean(text):
    return " ".join(text.split())


def without_numbers(text):
    return re.sub(r"\d+", "#", text)


def find_repeated(doc):
    """Find headers and footers: text that repeats at the top or bottom of most pages."""
    counts = Counter()
    for page in doc:
        height = page.rect.height
        counts.update({
            without_numbers(clean(b[4])) for b in page.get_text("blocks")
            if b[1] < height * 0.12 or b[3] > height * 0.88
        })
    return {text for text, count in counts.items() if count > max(2, len(doc) / 2)}


def is_inside(block, table):
    """Is the middle of this text block inside the table?"""
    x = (block[0] + block[2]) / 2
    y = (block[1] + block[3]) / 2
    x0, y0, x1, y1 = table.bbox
    return x0 <= x <= x1 and y0 <= y <= y1


def text_above(table, blocks):
    """The few lines above a table usually say what the table is about."""
    x0, y0, x1, _ = table.bbox
    above = [b for b in blocks if b[3] <= y0 + 5 and b[0] < x1 and b[2] > x0]
    above.sort(key=lambda b: (b[1], b[0]))

    # Go up from the table, one line at a time, until there is enough text
    title = ""
    for block in reversed(above):
        title = f"{clean(block[4])} {title}".strip()
        if len(title) >= TITLE_CHARS:
            break
    return title[-300:]


def split_table(markdown):
    """Split a long table between rows, and repeat the heading in each part."""
    heading, line, *rows = markdown.split("\n")
    parts, current = [], []
    for row in rows:
        if current and len("\n".join(current + [row])) > TABLE_CHARS:
            parts.append("\n".join([heading, line] + current))
            current = []
        current.append(row)
    parts.append("\n".join([heading, line] + current))
    return parts


def split_text(blocks):
    """Join small paragraphs, and split big ones between sentences."""
    pieces = []
    for block in blocks:
        text = clean(block[4])
        if len(text) <= MAX_CHARS:
            pieces.append(text)
        else:
            pieces.extend(re.split(r"(?<=[.;:])\s+", text))

    chunks, current = [], []
    for piece in pieces:
        if current and len(" ".join(current + [piece])) > MAX_CHARS:
            chunks.append(" ".join(current))
            last = current[-1]
            current = [last] if len(last) <= OVERLAP_CHARS else []
        current.append(piece)
    if current:
        chunks.append(" ".join(current))
    return chunks


def without_carried_text(text):
    """Leave out the words carried over from the page before."""
    return text.split("\n", 1)[1] if text.startswith("(From page") else text


def add_rule_heading(chunks):
    """Tell each chunk which exclusion rule it continues.

    Indian health policies use standard codes Excl01 to Excl18 as rule headings.
    A long list can be far from its heading, so we copy the heading to the chunk.
    Some lists also have smaller headings, like "ii. 36 Months waiting period".
    """
    code = re.compile(r"Excl\s?(\d\d)")
    list_heading = re.compile(r"\bi+\.\s*\d+\s?Months waiting period", re.IGNORECASE)
    heading, months, distance = "", "", 0

    for chunk in chunks:
        if chunk["kind"] != "text":
            continue

        original = chunk["text"]
        # Text carried over from the page before was already counted
        body = without_carried_text(original)
        # Outside the exclusions section, a code is only a mention and not a heading
        codes = list(code.finditer(body)) if chunk.get("section") == "exclusions" else []

        starts_with_rule = codes and codes[0].start() < 100
        if heading and distance < RULE_CHARS and not starts_with_rule:
            note = f" This list is under: {months}" if months else ""
            chunk["text"] = f"(This may continue the rule: {heading}.{note})\n{original}"

        distance += len(body)
        if codes:
            last = codes[-1]
            is_heading = 1 <= int(last.group(1)) <= 18
            start = max(0, last.start() - 60)
            heading = body[start: last.end() + 300] if is_heading else ""
            distance = len(body) - last.start()
            months = ""

        # Remember the last list heading that comes after the last rule code
        after = body[codes[-1].end():] if codes else body
        found = list_heading.findall(after)
        if found:
            months = found[-1]


def mark_exclusions(chunks):
    """Mark every chunk between the first and the last exclusion code.

    A clause like "Maternity - Code Excl 18: expenses traceable to childbirth" never
    says "not paid". Only its place in the document tells you that.
    """
    first_rule = re.compile(r"Pre-\s?Existing Diseases?\W{0,5}Code\W{0,5}Excl\s?01", re.IGNORECASE)
    start = next((n for n, c in enumerate(chunks) if first_rule.search(without_carried_text(c["text"]))), None)
    if start is None:
        print("  WARNING: no exclusions section found")
        return

    end = start
    for n in range(start, len(chunks)):
        if n - end > 10:  # a code much later is only a mention, not the section
            break
        if re.search(r"Excl\s?\d\d", without_carried_text(chunks[n]["text"])):
            end = n

    # Some exclusions after the last code have no code of their own, so carry on
    # until the next big heading, such as "SECTION D. GENERAL TERMS AND CLAUSES"
    next_section = re.compile(r"\bSECTION [A-Z]\b|\bGENERAL (?:TERMS|CONDITIONS|CLAUSES)\b|\bCONDITIONS\b")
    for n in range(end, min(end + 12, len(chunks))):
        if next_section.search(without_carried_text(chunks[n]["text"])):
            end = n
            break
    else:
        print("  WARNING: the end of the exclusions was not found")

    for chunk in chunks[start: end + 1]:
        chunk["section"] = "exclusions"
    print(f"  exclusions: pages {chunks[start]['page']} to {chunks[end]['page']}")


def main():
    chunks = []

    for pdf in sorted(Path("data/policies").glob("*.pdf")):
        before = len(chunks)
        table_count = 0

        with pymupdf.open(pdf) as doc:
            repeated = find_repeated(doc)
            page_before = ""

            for page_number, page in enumerate(doc, start=1):
                # Block type 0 is text, type 1 is a picture
                blocks = [
                    b for b in page.get_text("blocks")
                    if b[6] == 0 and clean(b[4])
                    and without_numbers(clean(b[4])) not in repeated
                ]

                # A real table has at least 2 rows and 2 columns
                tables = [
                    t for t in page.find_tables().tables
                    if t.row_count >= 2 and t.col_count >= 2
                ]

                # Keep table text out of the normal text, so it is not repeated
                normal = [b for b in blocks if not any(is_inside(b, t) for t in tables)]

                found = []
                for table in tables:
                    title = text_above(table, normal)
                    for part in split_table(table_to_markdown(table)):
                        found.append(("table", f"{title}\n{part}".strip()))
                        table_count += 1

                texts = split_text(normal)

                # A rule can start on one page and end on the next, so the first
                # chunk of a page also gets the last words of the page before
                if texts and page_before:
                    texts[0] = f"(From page {page_number - 1}: {page_before})\n{texts[0]}"
                all_text = clean(" ".join(b[4] for b in normal))
                page_before = all_text[-CARRY_CHARS:]

                found += [("text", text) for text in texts]

                for kind, text in found:
                    chunks.append({
                        "id": len(chunks),
                        "policy": pdf.stem,
                        "page": page_number,
                        "kind": kind,
                        "text": text,
                    })

        added = chunks[before:]
        mark_exclusions(added)
        add_rule_heading(added)
        longest = max((len(c["text"]) for c in added), default=0)
        print(f"{pdf.stem}: {len(added)} chunks, {table_count} from tables, longest {longest}")

    Path("data/chunks.json").write_text(
        json.dumps(chunks, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Saved {len(chunks)} chunks to data/chunks.json")


if __name__ == "__main__":
    main()