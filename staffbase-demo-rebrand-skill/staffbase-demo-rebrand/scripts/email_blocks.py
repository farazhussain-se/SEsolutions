"""Builders for Staffbase Email Designer ("pikasso") design JSON, proven by the NewHealth newsletter build.

A design is {"contents": {"en_US": {"blocks": [block, block, ...]}}, "localesToDelete": [], "personalizationFallbacks": {}} in the shape
GET .../contents/pikasso returns (inspect an existing email first and copy its envelope; templates use {"content": ...}). A block is a CUSTOMIZED_BLOCK = one row with N columns; each column holds items of type
PARAGRAPH, IMAGE, BUTTON or SPACER (SOCIAL also exists). Write with:
    PUT /api/email-service/emails/<id>/contents/pikasso
    {"contents": <design>, "localesToDelete": [], "personalizationFallbacks": {}}      -> 204
Templates use {"content": <design>} instead.  Sent emails cannot be PATCHed (409), drafts can.

Traps: the editor strips <br> inside paragraphs (use separate PARAGRAPH items); first column `size` values are fractions of 1
that should sum to 1; keep text colours as inline <span style="color:...">; keep every image `src` an absolute media URL
and set `alt` (and the logo link) yourself, template tiles can carry a stale logo alt and link from another brand.

Usage:
    from email_blocks import *
    B = [block([(1, [kicker('TOP STORY'), h('Headline'), para('Body'), button('Read more', url)])], title='Lead')]
"""
import html, random


def hexs(n):
    return "".join(random.choice("0123456789abcdef") for _ in range(n))


def esc(s):
    return html.escape(s, quote=False)


def para(inner, size=16, lh=24, pt=10, pb=10, pl=40, pr=40, align="left", tag="p", font="Arial", bold=False, color="#333333"):
    cls = {"left": "text-align-start-ltr", "center": "text-align-center-ltr"}[align]
    w = " font-weight: bold;" if bold else ""
    markup = (f'<{tag} class="{cls}" style="font-family: {font}; font-size: {size}px;{w} line-height: {lh}px">'
              f'<span style="color: {color}">{inner}</span></{tag}>')
    return {"content": {"align": align, "fontFamily": font, "fontSize": "16px", "lineHeight": "24px", "language": "en-US",
                        "paddingBottom": pb, "paddingLeft": pl, "paddingRight": pr, "paddingTop": pt, "textMarkupValue": markup},
            "elmIdx": hexs(36), "type": "PARAGRAPH"}


def kicker(t, color="#005a9c", pt=25, pb=0, pl=40, pr=40):
    return para(f"<strong>{esc(t)}</strong>", size=13, lh=20, pt=pt, pb=pb, pl=pl, pr=pr, color=color)


def h(t, size=30, lh=39, color="#003c72", pt=4, pb=6, pl=40, pr=40, tag="h1", font="Georgia"):
    return para(esc(t), size=size, lh=lh, pt=pt, pb=pb, pl=pl, pr=pr, tag=tag, font=font, bold=True, color=color)


def image(src, alt, href="", pl=40, pr=40, pt=0, pb=10, medium=""):
    return {"content": {"alt": alt, "href": href, "mediumId": medium, "mimetype": "", "paddingBottom": pb, "paddingLeft": pl,
                        "paddingRight": pr, "paddingTop": pt, "src": src}, "elmIdx": hexs(36), "type": "IMAGE"}


def button(text, href, bg="#003c72", color="#ffffff", align="left", pl=40, pt=6, pb=20, textlink=False):
    c = {"align": align, "backgroundColor": "transparent" if textlink else bg, "borderRadius": 0 if textlink else 6, "color": color,
         "fontFamily": "Arial" if textlink else "Tahoma", "fontSize": "16px", "fontStyle": "normal", "fontWeight": "bold",
         "href": href, "innerHorizontalPadding": 0 if textlink else 24, "innerVerticalPadding": 0 if textlink else 12,
         "lineHeight": "16px", "paddingBottom": pb, "paddingLeft": pl, "paddingRight": 10, "paddingTop": pt, "text": text,
         "textDecoration": "underline" if textlink else "none"}
    return {"content": c, "elmIdx": hexs(36), "type": "BUTTON"}


def spacer(color, height):
    return {"content": {"containerBackgroundColor": color, "height": height}, "elmIdx": hexs(36), "type": "SPACER"}


def block(cols, bg="#ffffff", pt=0, pb=0, title="", wrapper_bg="#ebf8ff"):
    """cols = [(fraction, [items]), ...]"""
    return {"content": {"backgroundColor": bg, "columnNum": len(cols),
                        "columns": [{"columnIdx": hexs(32), "columnItems": items, "size": size} for size, items in cols],
                        "paddingBottom": pb, "paddingTop": pt, "structureLocked": False, "wrapperBackgroundColor": wrapper_bg},
            "index": hexs(24), "title": title, "type": "CUSTOMIZED_BLOCK"}


def media_url(host, external_id, ext="png", preview=False):
    return f"{host}/api/media/secure/external/v2/image/upload/{'t_preview/' if preview else ''}{external_id}.{ext}"


def post_link(host, post_id):
    return f"{host}/openlink/content/news/article/{post_id}"
