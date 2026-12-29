"""High-level Telegram Markdown → HTML renderer."""

from __future__ import annotations

import re

from .code_blocks import extract_and_convert_code_blocks, reinsert_code_blocks
from .html_escape import escape_code_content
from .inline import (apply_custom_italic, convert_html_chars,
                     extract_inline_code_snippets, split_by_tag)
from .postprocess import remove_blockquote_escaping, remove_spoiler_escaping
from .preprocess import combine_blockquotes


def telegram_format(text: str) -> str:
    output, block_map = extract_and_convert_code_blocks(text)
    output = combine_blockquotes(output)
    output, inline_snippets = extract_inline_code_snippets(output)

    output = convert_html_chars(output)

    link_pattern = r"(?:!?)\[((?:[^\[\]]|\[.*?\])*)\]\(([^)]+)\)"
    # Format link labels normally, but keep delimiters inside destinations literal.
    destinations = {}
    prefix = "\x00URL"
    while prefix in output:
        prefix += "X"

    def protect_url(match: re.Match[str]) -> str:
        label = match.string[match.start():match.start(2)]
        token = f"{prefix}{len(destinations)}\x00"
        destinations[token] = match.group(2)
        return f"{label}{token})"

    output = re.sub(link_pattern, protect_url, output)

    output = re.sub(r"^(#{1,6})\s+(.+)$", r"<b>\2</b>", output, flags=re.MULTILINE)
    output = re.sub(r"^(\s*)[\-\*]\s+(.+)$", r"\1• \2", output, flags=re.MULTILINE)

    output = re.sub(
        r"(?<!\*)\*\*\*(?!\*)(?=\S)(.*?)(?<=\S)(?<!\*)\*\*\*(?!\*)",
        r"<b><i>\1</i></b>",
        output,
        flags=re.DOTALL,
    )
    output = re.sub(
        r"(?<!_)___(?!_)(?=\S)(.*?)(?<=\S)(?<!_)___(?!_)",
        r"<u><i>\1</i></u>",
        output,
        flags=re.DOTALL,
    )

    output = split_by_tag(output, "**", "b")
    output = split_by_tag(output, "__", "u")
    output = split_by_tag(output, "~~", "s")
    output = split_by_tag(output, "||", 'span class="tg-spoiler"')

    output = apply_custom_italic(output)
    output = split_by_tag(output, "_", "i")

    output = re.sub(r"【[^】]+】", "", output)

    if destinations:
        output = re.sub(
            prefix + r"\d+\x00",
            lambda match: destinations.get(match.group(0), match.group(0)),
            output,
        )

    # Handle Telegram custom emoji before generic links
    # ![emoji](tg://emoji?id=123) -> <tg-emoji emoji-id="123">emoji</tg-emoji>
    emoji_pattern = r"!\[([^\]]*)\]\(tg://emoji\?id=(\d+)\)"
    output = re.sub(emoji_pattern, r'<tg-emoji emoji-id="\2">\1</tg-emoji>', output)

    # Handle all links including images (! prefix is stripped for non-emoji images)
    output = re.sub(link_pattern, r'<a href="\2">\1</a>', output)

    for placeholder, snippet in inline_snippets.items():
        escaped = escape_code_content(snippet)
        output = output.replace(placeholder, f"<code>{escaped}</code>")

    output = reinsert_code_blocks(output, block_map)
    output = remove_blockquote_escaping(output)
    output = remove_spoiler_escaping(output)

    output = re.sub(r"\n{3,}", "\n\n", output)

    return output.strip()
