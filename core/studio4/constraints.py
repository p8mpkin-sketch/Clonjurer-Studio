"""Unambiguous counts in the user's brief are part of the delivery contract."""

import re
import unicodedata

_DIGITS = "零一二三四五六七八九"
_NUMBER = r"([0-9]{1,4}|[一二三四五六七八九十两]{1,3})"


def _count(match):
    s = match[1].replace("两", "二")
    if s.isdecimal():
        return int(s)
    if s.count("十") == 1:
        a, b = s.split("十")
        return _DIGITS.index(a or "一") * 10 + _DIGITS.index(b or "零")
    if len(s) == 1:
        return _DIGITS.index(s)
    return None


def limits(kind, text):
    text = unicodedata.normalize("NFKC", text).strip()

    def number(unit):
        m = re.search(r"(?<![第0-9.至到~-])" + _NUMBER + r"\s*" + unit, text, re.I)
        return _count(m) if m else None

    if kind == "slides":
        count = number(r"(?:页|slides?\b)(?!以内|以上|以下|左右)")
        if count is not None:
            if not 3 <= count <= 25:
                raise ValueError("当前演示支持含封面 3 至 25 页")
            return {"pages": count - 1}
    if kind == "audio":
        approximate = re.search(r"(?:约|大约|大概)\s*" + _NUMBER + r"\s*(?:个)?字", text)
        if approximate and (count := _count(approximate)):
            return {"approx_speech": count}
        m = re.search(r"(?:不超过|最多|限|少于|至多)\s*" + _NUMBER + r"\s*(?:个)?字", text)
        m = m or re.search(_NUMBER + r"\s*(?:个)?字(?:以内|内|以下)", text)
        if m and (cap := _count(m)):
            return {"speech": cap - int(m[0].startswith("少于"))}
    if kind == "video":
        seconds = number(r"(?:秒|s\b|seconds?\b)(?!内|以|左右)")
        if seconds is not None:
            if not 4 <= seconds <= 30:
                raise ValueError("动态短片支持 4 至 30 秒，请调整时长")
            return {"seconds": seconds}
    return {}


def validate(job, doc):
    constraints = limits(job["type"], job.get("description", ""))
    if "pages" in constraints and len(doc["pages"]) != constraints["pages"]:
        raise ValueError(
            f"封面由系统另加，pages 必须恰好 {constraints['pages']} 项，请合并要点，不要生成封面"
        )
    if "speech" in constraints and len(doc["speech"]) > constraints["speech"]:
        raise ValueError(f"speech 连标点必须不超过 {constraints['speech']} 字，保留事实并精简句子")
    if "approx_speech" in constraints and doc.get("language") != "en":
        target = constraints["approx_speech"]
        if not 0.75 * target <= len(doc["speech"]) <= 1.25 * target:
            raise ValueError(
                f"按要求撰写约{target}字的台词，含标点在{round(0.75 * target)}到{int(1.25 * target)}字内"
            )
    if job["type"] == "video":
        text = unicodedata.normalize("NFKC", job.get("description", ""))
        if re.search(r"竖版|竖屏|9\s*:\s*16|portrait", text, re.I):
            doc["aspect"] = "9:16"
        elif re.search(r"方形|方版|1\s*:\s*1(?![0-9])", text):
            doc["aspect"] = "1:1"
        elif re.search(r"横版|横屏|16\s*:\s*9|landscape", text, re.I):
            doc["aspect"] = "16:9"
        else:
            doc["aspect"] = "9:16" if job.get("scene") == "社交短视频" else "16:9"
    if "seconds" in constraints:
        doc["seconds"] = constraints["seconds"]
