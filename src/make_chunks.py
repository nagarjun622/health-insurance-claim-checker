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


# "l" is sometimes typed as "1" in the PDFs, as in "Exc115" for Excl15
RULE_CODE = re.compile(r"Exc(?:l\s?|1)(\d\d)")
FIRST_RULE = re.compile(r"Pre-\s?Existing Diseases?\W{0,5}Code\W{0,5}Excl\s?01", re.IGNORECASE)
NEXT_SECTION = re.compile(r"\bSECTION [A-Z]\b|\bGENERAL (?:TERMS|CONDITIONS|CLAUSES)\b|\bCONDITIONS\b")
OTHER_EXCLUSIONS = re.compile(r"S ?P ?E ?C ?I ?F ?I ?C\s+E ?X ?C ?L ?U ?S ?I ?O ?N ?S", re.IGNORECASE)
WAIT_LIST = re.compile(r"\bi+\.\s*(\d+)\s?Months waiting period", re.IGNORECASE)
ITEM = re.compile(r"(?:(?<=\s)|^)(?:\d{1,2}|[a-z])[.)]\s+(?=[A-Z]|\d+-day)")


def split_string(text):
    """Split long text between sentences."""
    parts, current = [], ""
    for sentence in re.split(r"(?<=[.;:])\s+", text):
        if current and len(current) + len(sentence) > MAX_CHARS:
            parts.append(current)
            current = ""
        current = f"{current} {sentence}".strip()
    return parts + [current] if current else parts


def item_start(text, low, code_position):
    """Where does the numbered item with this code begin? Like "3. Specific Waiting Period"."""
    items = [m.start() + low for m in ITEM.finditer(text[low:code_position])]
    return items[-1] if items else max(low, code_position - 60)


def find_exclusions(pages):
    """Cut the exclusions into one rule per chunk, and label each with its rule number.

    Indian health policies share standard codes. Excl01 is the wait for pre-existing
    diseases, Excl02 is the list of treatments with a waiting period, Excl03 is the
    30 day wait, and the rest are not paid. Rule 0 means an exclusion with no code.

    pages is a list of (page number, text). Returns the chunks, and where the section
    starts and ends in each page.
    """
    text, offsets = "", []
    for number, page_text in pages:
        offsets.append((len(text), number))
        text += page_text + " "

    first = FIRST_RULE.search(text)
    if not first:
        print("  WARNING: no exclusions section found")
        return [], {}

    # Codes that follow each other closely. One much later is only a mention
    codes = []
    for code in RULE_CODE.finditer(text, first.start()):
        if codes and code.start() - codes[-1].end() > 6000:
            break
        codes.append(code)

    ending = NEXT_SECTION.search(text, codes[-1].end(), codes[-1].end() + 12000)
    if not ending:
        print("  WARNING: the end of the exclusions was not found")
    end = ending.start() if ending else codes[-1].end()

    # Find where each rule starts: (position, rule number)
    rules, low = [], max(0, first.start() - 10)
    for code in codes:
        rules.append((item_start(text, low, code.start()), int(code.group(1))))
        low = code.end()
    other = OTHER_EXCLUSIONS.search(text, codes[0].end(), end)
    if other:
        rules.append((other.start(), 0))
    rules = sorted(r for r in rules if r[0] < end)
    start = rules[0][0]

    chunks = []
    for n, (rule_start, rule) in enumerate(rules):
        rule_end = rules[n + 1][0] if n + 1 < len(rules) else end
        rule_text = text[rule_start:rule_end]
        single = re.search(r"expiry of (\d+)\s?months", rule_text)
        lists = [(m.start() + rule_start, int(m.group(1))) for m in WAIT_LIST.finditer(rule_text)]

        # Cut at list headings and at page ends
        cuts = {rule_start, *(p for p, _ in lists), *(o for o, _ in offsets if rule_start < o < rule_end)}
        cuts = sorted(cuts) + [rule_end]
        for a, b in zip(cuts, cuts[1:]):
            page = [number for offset, number in offsets if offset <= a][-1]
            months = next((m for p, m in reversed(lists) if p <= a), None)
            if months is None and single and not lists:
                months = int(single.group(1))

            for part_number, part in enumerate(split_string(text[a:b].strip())):
                if len(part) < 15:
                    continue
                if a != rule_start or part_number:
                    note = f" This list is under: {months} months waiting period" if rule == 2 and months else ""
                    part = f"(This may continue the rule: {clean(rule_text[:350])}.{note})\n{part}"
                chunk = {"page": page, "kind": "text", "text": part, "rule": rule}
                if rule == 2:
                    chunk["wait_months"] = months
                    chunk["accident_exempt"] = bool(
                        re.search(r"not be applicable for claims arising due to an accident", rule_text, re.IGNORECASE)
                    )
                chunks.append(chunk)

    spans = {}
    for n, (offset, number) in enumerate(offsets):
        page_end = offsets[n + 1][0] if n + 1 < len(offsets) else len(text)
        if offset < end and page_end > start:
            spans[number] = (max(0, start - offset), max(0, end - offset))
    print(f"  exclusions: pages {min(spans)} to {max(spans)}, "
          f"waiting lists: {sorted({c['wait_months'] for c in chunks if c.get('wait_months')})} months")
    return chunks, spans


def main():
    chunks = []

    for pdf in sorted(Path("data/policies").glob("*.pdf")):
        before = len(chunks)
        page_tables, page_blocks = {}, {}

        with pymupdf.open(pdf) as doc:
            repeated = find_repeated(doc)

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
                page_blocks[page_number] = normal
                page_tables[page_number] = [
                    f"{text_above(table, normal)}\n{part}".strip()
                    for table in tables
                    for part in split_table(table_to_markdown(table))
                ]

        page_texts = {n: clean(" ".join(b[4] for b in blocks)) for n, blocks in page_blocks.items()}
        exclusions, spans = find_exclusions(list(page_texts.items()))

        page_before = ""
        for number, blocks in page_blocks.items():
            found = [{"kind": "table", "text": text} for text in page_tables[number]]

            if number in spans:
                a, b = spans[number]
                texts = split_string(page_texts[number][:a]) + split_string(page_texts[number][b:])
            else:
                texts = split_text(blocks)

            # A rule can start on one page and end on the next, so the first
            # chunk of a page also gets the last words of the page before
            if texts and page_before and number not in spans:
                texts[0] = f"(From page {number - 1}: {page_before})\n{texts[0]}"
            page_before = page_texts[number][-CARRY_CHARS:]

            found += [{"kind": "text", "text": text} for text in texts]
            found += [c for c in exclusions if c["page"] == number]
            for item in found:
                chunks.append({**item, "id": len(chunks), "policy": pdf.stem, "page": number})

        added = chunks[before:]
        longest = max((len(c["text"]) for c in added), default=0)
        tables_added = sum(c["kind"] == "table" for c in added)
        print(f"{pdf.stem}: {len(added)} chunks, {tables_added} from tables, longest {longest}")

    Path("data/chunks.json").write_text(
        json.dumps(chunks, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Saved {len(chunks)} chunks to data/chunks.json")


if __name__ == "__main__":
    main()