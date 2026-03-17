#!/usr/bin/env python3
"""
Scraper for rta.government.bg exam themes.
Usage:
    python3 scrape.py <topic_url> [topic_number]
Example:
    python3 scrape.py "https://rta.government.bg/services/exam-themes/BG/Category_1_Topic_8_04.07.2023%2017_47_41_BG/Category_1_Topic_8_BG.html" 8
"""

import sys
import re
import os
import ssl
import urllib.request
from bs4 import BeautifulSoup
from quiz_common import save_topic_outputs

def fetch_html(url):
    headers = {
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Accept-Language': 'bg,en;q=0.5',
    }
    # Skip SSL verification for government site with self-signed cert
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30, context=ctx) as resp:
        return resp.read().decode('utf-8', errors='replace')

def parse_questions(html, base_url):
    soup = BeautifulSoup(html, 'lxml')
    questions = []

    # Get topic title
    topic_title = ""
    var_tag = soup.find('var')
    if var_tag:
        topic_title = var_tag.get_text(strip=True)

    def resolve_media_url(raw_path):
        if not raw_path:
            return None
        raw = raw_path.strip().strip('"\'')
        if raw.startswith('http://') or raw.startswith('https://'):
            return raw
        return base_dir + raw.lstrip('./')

    # Each question is a <table class="tg question">
    for q_table in soup.find_all('table', class_='question'):
        rows = q_table.find_all('tr', recursive=False)
        if not rows:
            tbody = q_table.find('tbody')
            if tbody:
                rows = tbody.find_all('tr', recursive=False)
        if not rows:
            continue

        # Find the main row with 3 cells: points, number, content
        main_row = None
        for row in rows:
            cells = row.find_all('td', recursive=False)
            if len(cells) >= 3:
                main_row = row
                break
        if not main_row:
            continue

        cells = main_row.find_all('td', recursive=False)
        if len(cells) < 3:
            continue

        # Points
        points_text = cells[0].get_text(strip=True)
        try:
            points = int(points_text)
        except ValueError:
            points = 0

        # Question number
        number = cells[1].get_text(strip=True)

        # Content cell
        content_cell = cells[2]

        # Question text (inside <b> in a <th>)
        question_text = ""
        th_tag = content_cell.find('th')
        if th_tag:
            b_tag = th_tag.find('b')
            if b_tag:
                question_text = b_tag.get_text(strip=True)
            else:
                question_text = th_tag.get_text(strip=True)

        base_dir = base_url.rsplit('/', 1)[0] + '/'

        # Image (background-image in .qpicture)
        # Ignore option pictures (inside answer mini-tables .tg-center).
        image_url = None
        qpicture = None
        for pic in content_cell.find_all(class_='qpicture'):
            in_answer = pic.find_parent('table', class_=lambda c: c and 'tg-center' in c.split()) is not None
            if not in_answer:
                qpicture = pic
                break
        if qpicture:
            style = qpicture.get('style', '')
            m = re.search(r'url\(([^)]+)\)', style)
            if m:
                image_url = resolve_media_url(m.group(1))

        # Video (<video><source src="./assets/XX_video.mp4">)</video>)
        video_url = None
        video_tag = content_cell.find('video')
        if video_tag:
            source_tag = video_tag.find('source')
            if source_tag:
                rel_path = source_tag.get('src', '').strip()
                if rel_path:
                    video_url = resolve_media_url(rel_path)

        # Answers: find all <i class="check"> elements, walk up to parent <tr>
        # Using this approach avoids double-counting from nested tables.
        answers = []
        seen_rows = set()
        for i_tag in content_cell.find_all('i', class_='check'):
            tr = i_tag.find_parent('tr')
            answer_container = i_tag.find_parent(
                'table',
                class_=lambda c: c and 'tg-center' in c.split()
            )

            dedupe_node = answer_container if answer_container is not None else tr
            if dedupe_node is None or id(dedupe_node) in seen_rows:
                continue
            seen_rows.add(id(dedupe_node))

            answer_text = ''
            tds = tr.find_all('td', recursive=False) if tr else []
            if len(tds) >= 2:
                answer_text = tds[1].get_text(strip=True)

            answer_image = None
            answer_picture = None
            if answer_container is not None:
                answer_picture = answer_container.find(class_='qpicture')
            if answer_picture is None and tr is not None:
                answer_picture = tr.find(class_='qpicture')
            if answer_picture:
                style = answer_picture.get('style', '')
                m = re.search(r'url\(([^)]+)\)', style)
                if m:
                    answer_image = resolve_media_url(m.group(1))
            if not answer_image:
                img_tag = None
                if answer_container is not None:
                    img_tag = answer_container.find('img')
                if img_tag is None and tr is not None:
                    img_tag = tr.find('img')
                if img_tag and img_tag.get('src'):
                    answer_image = resolve_media_url(img_tag.get('src'))

            if not answer_text and not answer_image:
                continue
            is_correct = 'correct' in i_tag.get('class', [])
            answers.append({
                'text': answer_text,
                'image': answer_image,
                'correct': is_correct
            })

        if not question_text or not answers:
            continue

        questions.append({
            'number': number,
            'points': points,
            'question': question_text,
            'image': image_url,
            'video': video_url,
            'answers': answers
        })

    return topic_title, questions

def main():
    if len(sys.argv) < 2:
        print("Usage: python3 scrape.py <topic_url> [topic_number]")
        sys.exit(1)

    url = sys.argv[1]
    topic_number = sys.argv[2] if len(sys.argv) > 2 else "unknown"

    print(f"Fetching: {url}")
    html = fetch_html(url)
    print(f"Fetched {len(html)} bytes")

    topic_title, questions = parse_questions(html, url)
    print(f"Topic: {topic_title}")
    print(f"Questions parsed: {len(questions)}")

    json_path, out_path = save_topic_outputs(topic_title, questions, topic_number)
    print(f"Saved JSON: {json_path}")
    if out_path:
        print(f"Generated quiz: {out_path}")
    else:
        print("Template not found (quiz_template.html), skipping HTML generation")

if __name__ == '__main__':
    main()
