"""LINE Flex card for the themed layout. Same components as every UI, styled by the theme."""

from __future__ import annotations

from p6ri.presentation.view import Choices, Component, References, Warning

MAX_CARD_TEXT = 1500  # longer replies stay as plain messages: easier to read, never clipped
MAX_ALT_TEXT = 400


def _text(content: str, size: str, color: str, **extra) -> dict:
    return {"type": "text", "text": content, "wrap": True, "size": size, "color": color, **extra}


def card(components: list[Component], theme: dict) -> dict | None:
    """A Flex message, or None when the reply is too long to show well in a card."""
    textual = [c for c in components if not isinstance(c, Choices)]
    if not textual or sum(len(c.text) for c in textual) > MAX_CARD_TEXT:
        return None
    size, primary = theme["text_size"], theme["primary"]
    body = []
    for component in textual:
        if isinstance(component, Warning):
            body.append({"type": "box", "layout": "vertical", "backgroundColor": "#FFF3CD",
                         "paddingAll": "8px", "cornerRadius": "6px",
                         "contents": [_text(component.text, "sm", "#664D03", weight="bold")]})
        elif isinstance(component, References):
            body += [{"type": "separator"}, _text(component.text, "sm", "#555555")]
        else:
            body.append(_text(component.text, size, "#111111"))
    bubble = {
        "type": "bubble",
        "header": {"type": "box", "layout": "vertical", "backgroundColor": primary,
                   "contents": [_text(theme["title"], size, "#FFFFFF", weight="bold")]},
        "body": {"type": "box", "layout": "vertical", "spacing": "md", "contents": body},
    }
    buttons = [{"type": "button", "style": "primary", "color": primary, "height": "sm",
                "action": {"type": "message", "label": label[:20], "text": value}}
               for item in components if isinstance(item, Choices)
               for label, value in item.items[:13]]
    if buttons:
        bubble["footer"] = {"type": "box", "layout": "vertical", "spacing": "sm",
                            "contents": buttons}
    # The notification preview is not the content, so it may be shortened.
    alt = " ".join(c.text for c in textual)[:MAX_ALT_TEXT]
    return {"type": "flex", "altText": alt, "contents": bubble}
