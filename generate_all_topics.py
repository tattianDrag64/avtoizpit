#!/usr/bin/env python3
"""Generate all 19 quiz topics from mixed HTML/PDF sources."""

import subprocess
import sys

SOURCES = {
    1: "https://rta.government.bg/upload/10521/Category_1_Topic_1_01.06.2023+12_09_17_BG.pdf",
    2: "https://rta.government.bg/upload/10522/Category_1_Topic_2_01.06.2023+12_13_32_BG.pdf",
    3: "https://rta.government.bg/services/exam-themes/BG/Category_1_Topic_3_04.07.2023%2017_25_10_BG/Category_1_Topic_3_BG.html",
    4: "https://rta.government.bg/upload/10524/Category_1_Topic_4_01.06.2023+12_36_08_BG.pdf",
    5: "https://rta.government.bg/upload/10525/Category_1_Topic_5_01.06.2023+12_38_39_BG.pdf",
    6: "https://rta.government.bg/services/exam-themes/BG/Category_1_Topic_6_04.07.2023%2017_31_08_BG/Category_1_Topic_6_BG.html",
    7: "https://rta.government.bg/services/exam-themes/BG/Category_1_Topic_7_04.07.2023%2017_36_24_BG/Category_1_Topic_7_BG.html",
    8: "https://rta.government.bg/services/exam-themes/BG/Category_1_Topic_8_04.07.2023%2017_47_41_BG/Category_1_Topic_8_BG.html",
    9: "https://rta.government.bg/services/exam-themes/BG/Category_1_Topic_9_04.07.2023%2017_54_56_BG/Category_1_Topic_9_BG.html",
    10: "https://rta.government.bg/services/exam-themes/BG/Category_1_Topic_10_04.07.2023%2017_56_36_BG/Category_1_Topic_10_BG.html",
    11: "https://rta.government.bg/services/exam-themes/BG/Category_1_Topic_11_04.07.2023%2018_00_26_BG/Category_1_Topic_11_BG.html",
    12: "https://rta.government.bg/upload/10532/Category_1_Topic_12_01.06.2023+12_44_29_BG.pdf",
    13: "https://rta.government.bg/services/exam-themes/BG/Category_1_Topic_13_18.07.2023-17_56_49_BG/Category_1_Topic_13_BG.html",
    14: "https://rta.government.bg/upload/10534/Category_1_Topic_14_01.06.2023+12_46_01_BG.pdf",
    15: "https://rta.government.bg/upload/10535/Category_1_Topic_15_01.06.2023+12_46_22_BG.pdf",
    16: "https://rta.government.bg/upload/10536/Category_1_Topic_16_01.06.2023+12_55_05_BG.pdf",
    17: "https://rta.government.bg/upload/10537/Category_1_Topic_17_01.06.2023+12_56_37_BG.pdf",
    18: "https://rta.government.bg/services/exam-themes/BG/Category_1_Topic_18_04.07.2023%2018_04_40_BG/Category_1_Topic_18_BG.html",
    19: "https://rta.government.bg/upload/10539/Category_1_Topic_19_01.06.2023+12_57_29_BG.pdf",
}


def run_topic(topic_num: int, source: str) -> bool:
    if source.lower().endswith(".pdf"):
        cmd = [sys.executable, "scrape_pdf.py", source, str(topic_num)]
    else:
        cmd = [sys.executable, "scrape.py", source, str(topic_num)]

    print(f"\n== Topic {topic_num} ==")
    print(source)
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode == 0:
        print("OK")
        return True

    print("FAILED")
    if proc.stdout:
        print(proc.stdout)
    if proc.stderr:
        print(proc.stderr)
    return False


def main() -> int:
    ok = 0
    failed = []

    for topic_num in range(1, 20):
        source = SOURCES[topic_num]
        if run_topic(topic_num, source):
            ok += 1
        else:
            failed.append(topic_num)

    print("\n==== SUMMARY ====")
    print(f"Generated: {ok}/19")
    if failed:
        print("Failed topics:", ", ".join(map(str, failed)))
        return 1
    print("All topics generated successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
