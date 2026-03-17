#!/usr/bin/env python3
"""
Parse official RTA topic PDF and generate quiz JSON/HTML.

Usage:
    python3 scrape_pdf.py <pdf_path_or_url> <topic_number>

Example:
    python3 scrape_pdf.py topic1.pdf 1
"""

import re
import ssl
import sys
import urllib.request
import math
import os

import fitz
import pdfplumber
from quiz_common import save_topic_outputs


def fetch_pdf_if_url(path_or_url):
    if path_or_url.startswith("http://") or path_or_url.startswith("https://"):
        out_path = "_topic_source.pdf"
        headers = {
            "User-Agent": "Mozilla/5.0",
            "Accept": "application/pdf,*/*",
        }
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        req = urllib.request.Request(path_or_url, headers=headers)
        with urllib.request.urlopen(req, timeout=60, context=ctx) as resp, open(out_path, "wb") as f:
            f.write(resp.read())
        return out_path
    return path_or_url


def is_q_number(text):
    return bool(re.match(r"^\d+/\d+$", text.strip()))


def is_int_text(text):
    return bool(re.match(r"^\d+$", text.strip()))


def norm_spaces(s):
    return re.sub(r"\s+", " ", s).strip()


def vertical_overlap(top_a, bottom_a, top_b, bottom_b):
    return max(0, min(bottom_a, bottom_b) - max(top_a, top_b))


def normalize_image_bbox(bbox, page_height):
    x0, y0, x1, y1 = bbox
    if x1 <= x0 or y1 <= y0 or page_height <= 0:
        return None

    shift = math.floor(y0 / page_height)
    y0 -= shift * page_height
    y1 -= shift * page_height

    while y1 > page_height:
        y0 -= page_height
        y1 -= page_height
    while y1 <= 0:
        y0 += page_height
        y1 += page_height

    y0 = max(0, y0)
    y1 = min(page_height, y1)
    if y1 - y0 < 8:
        return None
    return x0, y0, x1, y1


def build_page_images(fitz_page, q_blocks):
    page_height = float(fitz_page.rect.height)
    images = []
    seen_boxes = set()

    for item in fitz_page.get_image_info(xrefs=True):
        bbox = normalize_image_bbox(item["bbox"], page_height)
        if not bbox:
            continue

        x0, y0, x1, y1 = bbox
        if (x1 - x0) < 30 or (y1 - y0) < 20:
            continue

        key = tuple(round(value, 1) for value in bbox)
        if key in seen_boxes:
            continue
        seen_boxes.add(key)

        images.append({
            "bbox": bbox,
            "xref": item.get("xref"),
            "answer_like": False,
            "block_index": None,
        })

    for image in images:
        x0, y0, x1, y1 = image["bbox"]
        row_group = [
            other for other in images
            if abs(other["bbox"][1] - y0) <= 6
            and abs(other["bbox"][3] - y1) <= 6
        ]
        if len(row_group) >= 3:
            min_x = min(other["bbox"][0] for other in row_group)
            max_x = max(other["bbox"][2] for other in row_group)
            if (max_x - min_x) >= 140:
                for other in row_group:
                    other["answer_like"] = True

    for image in images:
        _, y0, _, y1 = image["bbox"]
        best_index = None
        best_overlap = 0
        for index, block in enumerate(q_blocks):
            overlap = vertical_overlap(y0, y1, block["top"], block["bottom"])
            if overlap > best_overlap:
                best_overlap = overlap
                best_index = index
        if best_index is not None and best_overlap >= 10:
            image["block_index"] = best_index

    return images


def union_bbox(items):
    return (
        min(item["bbox"][0] for item in items),
        min(item["bbox"][1] for item in items),
        max(item["bbox"][2] for item in items),
        max(item["bbox"][3] for item in items),
    )


def save_page_clip(fitz_page, bbox, out_path):
    rect = fitz.Rect(*bbox)
    matrix = fitz.Matrix(2, 2)
    pixmap = fitz_page.get_pixmap(matrix=matrix, clip=rect, alpha=False)
    pixmap.save(out_path)


def extract_questions_from_pdf(pdf_path, topic_number):
    questions = []
    topic_title = ""
    media_dir = os.path.join("data", "media", f"topic_{topic_number}")
    os.makedirs(media_dir, exist_ok=True)
    render_cache = {}

    with pdfplumber.open(pdf_path) as pdf:
        fitz_doc = fitz.open(pdf_path)
        for page_index, page in enumerate(pdf.pages):
            fitz_page = fitz_doc.load_page(page_index)
            words = page.extract_words(extra_attrs=["fontname", "size"])
            words = sorted(words, key=lambda w: (w["top"], w["x0"]))

            # Try to get topic title once
            if not topic_title:
                line_words = [w for w in words if 118 <= w["top"] <= 140 and w["x0"] >= 35]
                if line_words:
                    topic_title = norm_spaces(" ".join(w["text"] for w in sorted(line_words, key=lambda w: w["x0"])))

            # Question container rectangles (left column per question)
            q_blocks = []
            for r in page.rects:
                x0 = r.get("x0", 0)
                x1 = r.get("x1", 0)
                top = r.get("top", 0)
                bottom = r.get("bottom", 0)
                h = bottom - top
                if 39 <= x0 <= 41 and 86 <= x1 <= 87 and h >= 60:
                    q_blocks.append(r)
            q_blocks = sorted(q_blocks, key=lambda r: r["top"])
            if not q_blocks:
                continue

            page_images = build_page_images(fitz_page, q_blocks)

            # Candidate answer row rectangles (right cell rows).
            # Two formats exist: Format A (x0~154, x1~416) and Format B (x0~161, x1~537).
            row_rects = []
            for r in page.rects:
                x0 = r.get("x0", 0)
                x1 = r.get("x1", 0)
                top = r.get("top", 0)
                bottom = r.get("bottom", 0)
                h = bottom - top
                if (153 <= x0 <= 156 or 160 <= x0 <= 162) and x1 >= 380 and 16 <= h <= 90:
                    row_rects.append(r)
            row_rects = sorted(row_rects, key=lambda r: r["top"])

            # Candidate green full checkbox rects (indicate correct answers)
            green_checks = []
            for c in page.curves:
                x0 = c.get("x0", 0)
                x1 = c.get("x1", 0)
                top = c.get("top", 0)
                bottom = c.get("bottom", 0)
                color = c.get("non_stroking_color")
                h = bottom - top
                if 136 <= x0 <= 140 and 152 <= x1 <= 154 and 14.4 <= h <= 15.6 and color == (0.19608, 0.6902, 0.61176):
                    green_checks.append(c)

            for block_index, block in enumerate(q_blocks):
                b_top = block["top"] - 1
                b_bottom = block["bottom"] + 1

                # Question number in this block
                qnum_candidates = [
                    w for w in words
                    if b_top <= w["top"] <= b_bottom and 95 <= w["x0"] <= 130 and is_q_number(w["text"])
                ]
                if not qnum_candidates:
                    continue
                qword = sorted(qnum_candidates, key=lambda w: (w["top"], w["x0"]))[0]

                # Points near same row in points column
                points = 0
                for w in words:
                    if b_top <= w["top"] <= b_bottom and 52 <= w["x0"] <= 90 and is_int_text(w["text"]):
                        points = int(w["text"])
                        break

                # Row rects in this question block
                seg_rows = [r for r in row_rects if b_top <= r["top"] <= b_bottom]
                if not seg_rows:
                    continue

                first_row_top = min(r["top"] for r in seg_rows)

                # Question text: bold words in block above first answer row
                q_words = [
                    w for w in words
                    if b_top <= w["top"] < first_row_top and w["x0"] >= 136 and "Bold" in w.get("fontname", "")
                ]
                if not q_words:
                    # Fallback without bold filter
                    q_words = [
                        w for w in words
                        if b_top <= w["top"] < first_row_top and w["x0"] >= 136
                    ]

                # Reconstruct question text line by line
                q_lines = {}
                for w in q_words:
                    key = round(w["top"], 1)
                    q_lines.setdefault(key, []).append(w)
                q_text_parts = []
                for y in sorted(q_lines.keys()):
                    line = norm_spaces(" ".join(x["text"] for x in sorted(q_lines[y], key=lambda z: z["x0"])))
                    if line:
                        q_text_parts.append(line)
                q_text = norm_spaces(" ".join(q_text_parts))

                question_image_boxes = [
                    image for image in page_images
                    if image["block_index"] == block_index
                    and not image["answer_like"]
                    and image["bbox"][0] >= 360
                ]
                question_image = None
                if question_image_boxes:
                    image_bbox = union_bbox(question_image_boxes)
                    cache_key = (page_index, tuple(round(value, 1) for value in image_bbox))
                    if cache_key not in render_cache:
                        file_name = f"q_{str(qword['text']).replace('/', '_')}.png"
                        out_path = os.path.join(media_dir, file_name)
                        save_page_clip(fitz_page, image_bbox, out_path)
                        render_cache[cache_key] = out_path.replace(os.sep, "/")
                    question_image = render_cache[cache_key]

                answers = []
                for answer_index, rr in enumerate(seg_rows):
                    rt = rr["top"]
                    rb = rr["bottom"]

                    # Text in row rectangle (Format A: x0>=154, Format B: x0>=161)
                    a_words = [
                        w for w in words
                        if w["x0"] >= 153 and (rt - 1) <= w["top"] <= (rb + 1)
                    ]
                    if not a_words:
                        answer_image_boxes = [
                            image for image in page_images
                            if image["block_index"] == block_index
                            and image["answer_like"]
                            and vertical_overlap(image["bbox"][1], image["bbox"][3], rt, rb) >= 8
                        ]
                    else:
                        answer_image_boxes = []

                    answer_image = None
                    if answer_image_boxes:
                        image_bbox = union_bbox(answer_image_boxes)
                        cache_key = (page_index, tuple(round(value, 1) for value in image_bbox))
                        if cache_key not in render_cache:
                            file_name = f"a_{str(qword['text']).replace('/', '_')}_{answer_index + 1}.png"
                            out_path = os.path.join(media_dir, file_name)
                            save_page_clip(fitz_page, image_bbox, out_path)
                            render_cache[cache_key] = out_path.replace(os.sep, "/")
                        answer_image = render_cache[cache_key]

                    if not a_words and not answer_image:
                        continue
                    a_text = ""
                    if a_words:
                        a_words = sorted(a_words, key=lambda w: (w["top"], w["x0"]))

                        a_lines = {}
                        for w in a_words:
                            key = round(w["top"], 1)
                            a_lines.setdefault(key, []).append(w)

                        line_parts = []
                        for y in sorted(a_lines.keys()):
                            line_parts.append(norm_spaces(" ".join(x["text"] for x in sorted(a_lines[y], key=lambda z: z["x0"]))))
                        a_text = norm_spaces(" ".join(line_parts))
                    if not a_text and not answer_image:
                        continue

                    # Match checkbox by vertical overlap
                    is_correct = False
                    for gc in green_checks:
                        gt = gc["top"]
                        gb = gc["bottom"]
                        # checkbox top/bottom should be inside the answer row
                        if (rt - 1) <= gt <= (rb + 1) and (rt - 1) <= gb <= (rb + 1):
                            is_correct = True
                            break

                    answers.append({"text": a_text, "image": answer_image, "correct": is_correct})

                if not q_text or len(answers) < 2:
                    continue

                questions.append({
                    "number": qword["text"],
                    "points": points,
                    "question": q_text,
                    "image": question_image,
                    "video": None,
                    "answers": answers,
                })

        fitz_doc.close()

    # If title not captured, use fallback
    if not topic_title:
        topic_title = "Тема"

    return topic_title, questions


def main():
    if len(sys.argv) < 3:
        print("Usage: python3 scrape_pdf.py <pdf_path_or_url> <topic_number>")
        sys.exit(1)

    src = sys.argv[1]
    topic_number = sys.argv[2]

    pdf_path = fetch_pdf_if_url(src)
    print(f"Using PDF: {pdf_path}")

    title, questions = extract_questions_from_pdf(pdf_path, topic_number)
    print(f"Parsed questions: {len(questions)}")

    json_path, out_path = save_topic_outputs(title, questions, topic_number)
    print(f"Saved JSON: {json_path}")
    if not out_path:
        print("Template not found: quiz_template.html")
        sys.exit(1)
    print(f"Generated quiz: {out_path}")


if __name__ == "__main__":
    main()
