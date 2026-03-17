#!/usr/bin/env python3
"""Shared helpers for quiz generation and file output."""

import json
import os


def build_quiz_html(topic_title, questions, topic_number, template_path="quiz_template.html"):
    with open(template_path, "r", encoding="utf-8") as f:
        template = f.read()

    return template.replace("__TOPIC_NUMBER__", str(topic_number))


def save_topic_outputs(topic_title, questions, topic_number, template_path="quiz_template.html", data_dir="data"):
    os.makedirs(data_dir, exist_ok=True)

    json_path = f"{data_dir}/topic_{topic_number}.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "title": topic_title,
                "topic": topic_number,
                "questions": questions,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )

    if not os.path.exists(template_path):
        return json_path, None

    html = build_quiz_html(topic_title, questions, topic_number, template_path=template_path)
    out_path = f"quiz_topic_{topic_number}.html"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)

    return json_path, out_path
