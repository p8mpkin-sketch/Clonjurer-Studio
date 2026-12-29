"""Editable office formats plus a self-contained, printable web edition."""
import base64
from html import escape

from PIL import Image


def document(doc, folder):
    from docx import Document
    from docx.oxml.ns import qn
    from docx.shared import RGBColor, Inches, Pt

    book = Document()
    dark, accent, _, _ = doc["colors"]
    book.core_properties.title = doc["title"]
    for style, size, tone in (("Normal", 11, dark), ("Title", 29, dark), ("Heading 1", 19, accent)):
        fmt = book.styles[style]
        fmt.font.name = "Aptos"
        fmt.font.size = Pt(size)
        fmt.font.color.rgb = RGBColor.from_string(tone[1:])
        fmt.element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    book.add_heading(doc["title"], 0)
    book.add_paragraph(doc["summary"])
    if doc.get("logo"):
        book.add_picture(str(folder / "logo.png"), width=Inches(2.25))
        for c in doc["colors"]:
            line = book.add_paragraph()
            line.add_run("████  ").font.color.rgb = RGBColor.from_string(c[1:])
            line.add_run(c)
    for page in doc["pages"]:
        book.add_heading(page["heading"], 1)
        book.add_paragraph(page["lead"]).paragraph_format.keep_with_next = True
        for pt in page["points"]:
            book.add_paragraph(pt, style="List Bullet")
    path = folder / "book.docx"
    book.save(path)
    if len(Document(path).paragraphs) < len(doc["pages"]) * 3:
        raise ValueError("Word 内容不完整")


def slides(doc, folder):
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.util import Inches, Pt

    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(13.333), Inches(7.5)
    dark, accent, tint, paper = doc["colors"]

    def fill(shape, color):
        shape.fill.solid()
        shape.fill.fore_color.rgb = RGBColor.from_string(color[1:])
        shape.line.fill.background()

    def text(value, x, y, w, h, size, tone, bold=False):
        box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = box.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        par = tf.paragraphs[0]
        par.text = value
        par.font.name = "Microsoft YaHei"
        par.font.size = Pt(size)
        par.font.bold = bold
        par.font.color.rgb = RGBColor.from_string(tone[1:])

    def rect(x, y, w, h, tone, disk=False):
        fill(slide.shapes.add_shape(MSO_SHAPE.OVAL if disk else MSO_SHAPE.RECTANGLE,
                                    Inches(x), Inches(y), Inches(w), Inches(h)), tone)

    for i, page in enumerate([None, *doc["pages"]]):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        bg = slide.background.fill
        bg.solid()
        bg.fore_color.rgb = RGBColor.from_string((paper if i else dark)[1:])
        if not i:
            for j in range(7):
                d = 4.6 - .54*j
                rect(8.25 + j*.29, 1.42 + j*.36, d, d, (accent, tint, dark)[j % 3], True)
            text(doc["title"], .78, 2.22, 7.23, 2.4, 42 if len(doc["title"]) < 21 else 29, paper, True)
            text(doc["summary"], .8, 4.85, 7.2, 1.85, 17, paper)
            continue
        text(doc["title"], .8, .48, 10.8, .45, 13, dark)
        text(f"{i+1:02}", 11.92, .45, .9, .45, 15, accent, True)
        rect(.8, .95, 11.65, .022, accent)
        text(page["heading"], .8, 1.3, 11.7, .92, 32, dark, True)
        text(page["lead"], .83, 2.23, 11.4, .99, 18, dark)
        for j, line in enumerate(page["points"]):
            y = 3.45 + j*.91
            rect(.84, y+.09, .17, .17, accent, True)
            text(line, 1.24, y, 10.98, .888, 16 if len(line) < 48 else 13, dark)
    path = folder/"deck.pptx"
    deck.save(path)
    if len(Presentation(path).slides) != len(doc["pages"])+1:
        raise ValueError("幻灯片页数校验失败")


def render(doc, folder, kind, pool, cover):
    from pypdf import PdfReader
    deck = kind == "slides"
    if deck:
        slides(doc, folder)
    else:
        document(doc, folder)
    dark, accent, tint, paper = doc["colors"]
    logo = ""
    if kind == "brand":
        with Image.open(folder/"logo.png") as img:
            img.verify()
        logo = '<img alt="品牌标志" src="data:image/png;base64,' + base64.b64encode((folder/"logo.png").read_bytes()).decode() + '">'
        logo += '<div class="swatches">' + "".join(
            f'<div><i style="background:{c}"></i>{c}</div>' for c in doc["colors"]) + '</div>'
    title = escape(doc["title"])
    chapters = []
    for i, item in enumerate(doc["pages"], 2):
        body = "".join("<li>" + escape(t) + "</li>" for t in item["points"])
        chapters.append(f'<section><header>{title}<b>{i:02}</b></header><h2>{escape(item["heading"])}</h2>'
                        f'<p>{escape(item["lead"])}</p><ul>{body}</ul></section>')
    html = """<!doctype html><html lang=zh><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<style>
*{box-sizing:border-box}body{margin:0;background:#e8ede9;color:var(--dark);font:18px/1.6 system-ui,sans-serif;overflow-wrap:anywhere}
main{max-width:880px;margin:auto;background:var(--paper)}
section{padding:38px 7%;position:relative}header{font-size:14px;border-bottom:1px solid var(--accent);padding-bottom:14px}
header b{float:right}h1,h2{text-wrap:balance;line-height:1.25;letter-spacing:-.035em;margin:28px 0 16px;font-size:clamp(27px,3vw,44px)}
h1{font-size:clamp(34px,5vw,64px)}li{padding-left:8px;margin:16px 0;break-inside:avoid}li::marker{color:var(--accent)}
.cover{min-height:470px;display:flex;justify-content:center;flex-direction:column;background:var(--dark);color:var(--paper);overflow:hidden}
.cover h1,.cover p{width:61%;z-index:1}.cover:after{content:"";position:absolute;right:-6%;width:40%;aspect-ratio:1;border-radius:50%;background:repeating-radial-gradient(circle at 45% 70%,var(--accent) 0 13px,var(--tint) 14px 24px,var(--dark) 25px 39px)}
.cover img{position:absolute;right:5%;top:15%;width:30%;border-radius:50%;z-index:1}
.cover:has(img):after{display:none}.swatches{display:flex;gap:12px;flex-wrap:wrap;font-size:12px}
i{display:block;width:66px;height:22px;border:1px solid #8885;margin-bottom:6px}
.deck main{max-width:1280px}.deck section{min-height:min(56.25vw,720px);padding:5% 7%;font-size:clamp(15px,1.85vw,24px);border-bottom:1px solid var(--tint)}
@media(max-width:640px){body{font-size:16px}.deck section{padding:32px 6%}.cover{min-height:380px}}
@page{size:A4;margin:16mm}
@media print{body,main{background:var(--paper);-webkit-print-color-adjust:exact;print-color-adjust:exact}
section{break-before:page;padding:0;font-size:16px}.cover{padding:8%;height:90vh}.deck section{height:720px;break-before:page;overflow:hidden}
.deck h2{font-size:43px}.deck li{font-size:24px}.deck .cover{height:720px}.deck .cover h1{font-size:64px}}
</style>"""
    html += ('<style>@page{size:1280px 720px;margin:0}</style>' if deck else "")
    html += f'<title>{title}</title><body class="{"deck" if deck else "book"}" style="--dark:{dark};--accent:{accent};--tint:{tint};--paper:{paper}">'
    html += f'<main><section class="cover"><h1>{title}</h1><p>{escape(doc["summary"])}</p>{logo}</section>{"".join(chapters)}</main></body></html>'
    (folder/"index.html").write_text(html)
    with pool.context(viewport={"width":1280,"height":720}) as ctx:
        page = ctx.new_page()
        page.set_content(html)
        page.locator("section").first.screenshot(path=str(cover))
        page.emulate_media(media="print")
        if deck and page.evaluate("[...document.querySelectorAll('section')].some(x=>x.scrollHeight>x.clientHeight+2)"):
            raise ValueError("演示文稿文字超出版心，请缩短单页文案")
        page.pdf(path=str(folder/"print.pdf"), print_background=True, prefer_css_page_size=True)
    n = len(PdfReader(folder/"print.pdf").pages)
    if n < 2 or (deck and n != len(doc["pages"])+1):
        raise ValueError("PDF 分页校验失败")
    return {"pages": n, "check": "可编辑源文件重读成功，PDF 分页通过"}
