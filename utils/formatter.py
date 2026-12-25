import html
import re

BULLET = r"(?m)^[ \t]*[*-][ \t]+"

def to_plain(text):
    text = re.sub(BULLET, "• ", text)
    return re.sub(r"\*\*(.+?)\*\*", r"\1", text)

def to_html(text):
    text = html.escape(text, quote=False)
    text = re.sub(BULLET, "• ", text)
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)