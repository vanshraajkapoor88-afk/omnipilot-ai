"""
Math & LaTeX Symbol Formatter for OmniPilot AI.
Converts LaTeX equations, symbols, fractions, Greek letters, superscripts,
subscripts, and physics/math notation into clean, respected Unicode symbols
and beautiful dark-mode formatted HTML.
"""

import re
import html
from typing import Dict

# Complete Greek Alphabet Mappings
GREEK_SYMBOLS: Dict[str, str] = {
    # Lowercase
    r"\alpha": "α",
    r"\beta": "β",
    r"\gamma": "γ",
    r"\delta": "δ",
    r"\epsilon": "ε",
    r"\varepsilon": "ε",
    r"\zeta": "ζ",
    r"\eta": "η",
    r"\theta": "θ",
    r"\vartheta": "ϑ",
    r"\iota": "ι",
    r"\kappa": "κ",
    r"\lambda": "λ",
    r"\mu": "μ",
    r"\nu": "ν",
    r"\xi": "ξ",
    r"\pi": "π",
    r"\varpi": "ϖ",
    r"\rho": "ρ",
    r"\varrho": "ϱ",
    r"\sigma": "σ",
    r"\varsigma": "ς",
    r"\tau": "τ",
    r"\upsilon": "υ",
    r"\phi": "φ",
    r"\varphi": "ϕ",
    r"\chi": "χ",
    r"\psi": "ψ",
    r"\omega": "ω",
    # Uppercase
    r"\Gamma": "Γ",
    r"\Delta": "Δ",
    r"\Theta": "Θ",
    r"\Lambda": "Λ",
    r"\Xi": "Ξ",
    r"\Pi": "Π",
    r"\Sigma": "Σ",
    r"\Upsilon": "Υ",
    r"\Phi": "Φ",
    r"\Psi": "Ψ",
    r"\Omega": "Ω",
}

# Mathematical & Physical Operators and Symbols
MATH_OPERATORS: Dict[str, str] = {
    r"\cdot": "·",
    r"\times": "×",
    r"\div": "÷",
    r"\pm": "±",
    r"\mp": "∓",
    r"\approx": "≈",
    r"\neq": "≠",
    r"\ne": "≠",
    r"\leq": "≤",
    r"\le": "≤",
    r"\geq": "≥",
    r"\ge": "≥",
    r"\ll": "≪",
    r"\gg": "≫",
    r"\equiv": "≡",
    r"\sim": "∼",
    r"\propto": "∝",
    r"\infty": "∞",
    r"\partial": "∂",
    r"\nabla": "∇",
    r"\hbar": "ℏ",
    r"\circ": "°",
    r"\degree": "°",
    r"\angle": "∠",
    r"\perp": "⊥",
    r"\parallel": "∥",
    r"\in": "∈",
    r"\notin": "∉",
    r"\subset": "⊂",
    r"\subseteq": "⊆",
    r"\cup": "∪",
    r"\cap": "∩",
    r"\forall": "∀",
    r"\exists": "∃",
    r"\to": "→",
    r"\rightarrow": "→",
    r"\leftarrow": "←",
    r"\Rightarrow": "⇒",
    r"\Leftarrow": "⇐",
    r"\Leftrightarrow": "⇔",
    r"\sum": "∑",
    r"\prod": "∏",
    r"\int": "∫",
    r"\oint": "∮",
    r"\iint": "∬",
    r"\iiint": "∭",
    r"\sqrt": "√",
}

SUPERSCRIPTS: Dict[str, str] = {
    "0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴",
    "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹",
    "+": "⁺", "-": "⁻", "=": "⁼", "(": "⁽", ")": "⁾",
    "n": "ⁿ", "i": "ⁱ", "T": "ᵀ", "t": "ᵗ"
}

SUBSCRIPTS: Dict[str, str] = {
    "0": "₀", "1": "₁", "2": "₂", "3": "₃", "4": "₄",
    "5": "₅", "6": "₆", "7": "₇", "8": "₈", "9": "₉",
    "+": "₊", "-": "₋", "=": "₌", "(": "₍", ")": "₎",
    "a": "ₐ", "e": "ₑ", "h": "ₕ", "i": "ᵢ", "j": "ⱼ",
    "k": "ₖ", "l": "ₗ", "m": "ₘ", "n": "ₙ", "o": "ₒ",
    "p": "ₚ", "r": "ᵣ", "s": "ₛ", "t": "ₜ", "u": "ᵤ",
    "v": "ᵥ", "x": "ₓ",
    "E": "ₑ", "A": "ₐ", "B": "ᵦ", "C": "꜀", "D": "ᑯ", "H": "ₕ",
    "M": "ₘ", "N": "ₙ", "P": "ₚ", "R": "ᵣ", "S": "ₛ", "T": "ₜ", "X": "ₓ"
}


def to_unicode_subscript(text: str) -> str:
    res = "".join(SUBSCRIPTS.get(c, "") for c in text)
    if len(res) == len(text):
        return res
    return f"_{text}"


def to_unicode_superscript(text: str) -> str:
    res = "".join(SUPERSCRIPTS.get(c, "") for c in text)
    if len(res) == len(text):
        return res
    return f"^{text}"


def replace_fractions(text: str) -> str:
    """Recursively replace \\frac{num}{den} handling nested braces."""
    pattern = re.compile(r"\\frac\s*\{")
    while True:
        m = pattern.search(text)
        if not m:
            break
        start_idx = m.start()
        num_start = m.end()
        brace_count = 1
        num_end = num_start
        while num_end < len(text) and brace_count > 0:
            if text[num_end] == '{':
                brace_count += 1
            elif text[num_end] == '}':
                brace_count -= 1
            num_end += 1
        if brace_count != 0:
            break
        num = text[num_start:num_end - 1]

        rest = text[num_end:].lstrip()
        if not rest.startswith('{'):
            break
        den_start = num_end + (len(text[num_end:]) - len(rest)) + 1
        brace_count = 1
        den_end = den_start
        while den_end < len(text) and brace_count > 0:
            if text[den_end] == '{':
                brace_count += 1
            elif text[den_end] == '}':
                brace_count -= 1
            den_end += 1
        if brace_count != 0:
            break
        den = text[den_start:den_end - 1]

        has_op = any(op in num for op in ["+", "-", "="]) or any(op in den for op in ["+", "-", "="])
        frac_clean = f"({num.strip()} / {den.strip()})" if has_op else f"{num.strip()} / {den.strip()}"
        text = text[:start_idx] + frac_clean + text[den_end:]
    return text


def latex_to_unicode(text: str) -> str:
    """
    Transform raw LaTeX formulas and symbols into clean human-readable Unicode text.
    Preserves line breaks, bullet points, and paragraph structure.
    """
    if not text:
        return ""

    out = text

    # 1. Degree conversions: 0^\circ -> 0°, ^\circ -> °, \circ -> °
    out = re.sub(r"\^\{?\\circ\}?", "°", out)
    out = re.sub(r"\\circ\b", "°", out)
    out = re.sub(r"\\degree\b", "°", out)

    # 2. Mathematical functions: \cos -> cos, \sin -> sin, etc.
    out = re.sub(r"\\(cos|sin|tan|cot|sec|csc|ln|log|exp|det|dim|ker|deg|lim|max|min)\b", r"\1", out)

    # 3. Fractions handling with nested braces
    out = replace_fractions(out)

    # 4. Roots: \sqrt[n]{x} -> ⁿ√(x), \sqrt{x} -> √(x)
    out = re.sub(r"\\sqrt\[([^{}]+)\]\{([^{}]+)\}", lambda m: f"{to_unicode_superscript(m.group(1))}√({m.group(2)})", out)
    out = re.sub(r"\\sqrt\{([^{}]+)\}", r"√(\1)", out)

    # 5. Greek Letters
    for latex_cmd, sym in GREEK_SYMBOLS.items():
        out = out.replace(latex_cmd, sym)

    # 6. Mathematical Operators
    for latex_cmd, sym in MATH_OPERATORS.items():
        out = out.replace(latex_cmd, sym)

    # 7. Text & Font commands: \text{V} -> V, \mathbf{E} -> E
    for _ in range(2):
        out = re.sub(r"\\(?:text|mathrm|mathbf|boldsymbol|mathit|textbf|operatorname)\{([^{}]+)\}", r"\1", out)

    # 8. Subscripts: e.g. \varepsilon_0 -> ε₀, \Phi_E -> Φₑ, Q_{enclosed} -> Q_enclosed
    def _sub_repl(m):
        base = m.group(1)
        sub = m.group(2)
        if len(sub) == 1:
            sub_conv = to_unicode_subscript(sub)
            if not sub_conv.startswith("_"):
                return f"{base}{sub_conv}"
        return f"{base}_{sub}"

    out = re.sub(r"([a-zA-Zα-ωΑ-Ω])_\{([a-zA-Z0-9_\-]+)\}", _sub_repl, out)
    out = re.sub(r"([a-zA-Zα-ωΑ-Ω])_([a-zA-Z0-9])\b", lambda m: f"{m.group(1)}{SUBSCRIPTS.get(m.group(2), '_' + m.group(2))}", out)

    # 9. Superscripts: e.g. m^2 -> m², x^3 -> x³
    out = re.sub(r"([a-zA-Z0-9\)])\^\{([0-9\+\-n]+)\}", lambda m: f"{m.group(1)}{to_unicode_superscript(m.group(2))}", out)
    out = re.sub(r"([a-zA-Z0-9\)])\^([0-9\+\-n])", lambda m: f"{m.group(1)}{SUPERSCRIPTS.get(m.group(2), '^' + m.group(2))}", out)

    # 10. LaTeX delimiters cleanup: \left(, \right), \left[, \right], etc.
    out = re.sub(r"\\left\(", "(", out)
    out = re.sub(r"\\right\)", ")", out)
    out = re.sub(r"\\left\[", "[", out)
    out = re.sub(r"\\right\]", "]", out)
    out = re.sub(r"\\left\\\{", "{", out)
    out = re.sub(r"\\right\\\}", "}", out)
    out = re.sub(r"\\\{", "{", out)
    out = re.sub(r"\\\}", "}", out)
    out = re.sub(r"\\(?:,|;|quad|qquad|!)\b", " ", out)

    # 11. Strip math delimiters $$ and $
    out = re.sub(r"\$\$\s*([\s\S]+?)\s*\$\$", r"\n\1\n", out)
    out = re.sub(r"\$([^\$\n]+?)\$", r"\1", out)

    # Clean double spaces on same line without touching newlines
    out = re.sub(r"[ \t]+", " ", out)
    return out.strip()


def format_to_rich_html(markdown_text: str) -> str:
    """
    Convert a full Markdown + LaTeX response into visually stunning,
    crisp dark-mode HTML for Qt QTextEdit.
    """
    if not markdown_text:
        return ""

    raw = markdown_text.strip()

    # Pre-process display equations $$...$$ into custom styled blocks
    def _display_eq_repl(m):
        eq_raw = m.group(1).strip()
        eq_clean = latex_to_unicode(eq_raw)
        escaped = html.escape(eq_clean)
        return f'<div class="equation">{escaped}</div>'

    processed = re.sub(r"\$\$\s*([\s\S]+?)\s*\$\$", _display_eq_repl, raw)

    # Pre-process inline equations $...$
    def _inline_eq_repl(m):
        math_raw = m.group(1).strip()
        math_clean = latex_to_unicode(math_raw)
        return f'<span class="math-inline">{html.escape(math_clean)}</span>'

    processed = re.sub(r"\$([^\$\n]+?)\$", _inline_eq_repl, processed)

    # Code blocks ```lang ... ```
    def _codeblock_repl(m):
        code_content = html.escape(m.group(2).strip())
        return f'<pre><code>{code_content}</code></pre>'

    processed = re.sub(r"```([a-zA-Z0-9_\-]*)\s*([\s\S]+?)```", _codeblock_repl, processed)

    # Inline code `code`
    processed = re.sub(r"`([^`\n]+)`", lambda m: f'<code>{html.escape(m.group(1))}</code>', processed)

    lines = processed.split("\n")
    html_lines = []
    in_list = False

    for line in lines:
        stripped = line.strip()

        if '<div class="equation"' in line or "<pre>" in line or "</pre>" in line:
            if in_list:
                html_lines.append("</ul>")
                in_list = False
            html_lines.append(line)
            continue

        if not stripped:
            if in_list:
                html_lines.append("</ul>")
                in_list = False
            html_lines.append("<br>")
            continue

        # Horizontal Rule
        if re.match(r"^(\-{3,}|\_{3,}|\*{3,})$", stripped):
            if in_list:
                html_lines.append("</ul>")
                in_list = False
            html_lines.append("<hr>")
            continue

        # Headings
        h_match = re.match(r"^(#{1,6})\s+(.+)$", stripped)
        if h_match:
            if in_list:
                html_lines.append("</ul>")
                in_list = False
            level = len(h_match.group(1))
            heading_text = h_match.group(2).strip()
            heading_text = re.sub(r"\*\*([^\*]+)\*\*", r"<b>\1</b>", heading_text)
            heading_text = re.sub(r"\*([^\*]+)\*", r"<i>\1</i>", heading_text)
            html_lines.append(f"<h{level}>{heading_text}</h{level}>")
            continue

        # Bullet List Items
        list_match = re.match(r"^[\*\-\+]\s+(.+)$", stripped)
        if list_match:
            if not in_list:
                html_lines.append("<ul>")
                in_list = True
            content = list_match.group(1).strip()
            content = re.sub(r"\*\*([^\*]+)\*\*", r"<b>\1</b>", content)
            content = re.sub(r"\*([^\*]+)\*", r"<i>\1</i>", content)
            html_lines.append(f"<li>{content}</li>")
            continue

        # Numbered List Items
        num_match = re.match(r"^\d+\.\s+(.+)$", stripped)
        if num_match:
            if in_list:
                html_lines.append("</ul>")
                in_list = False
            content = num_match.group(1).strip()
            content = re.sub(r"\*\*([^\*]+)\*\*", r"<b>\1</b>", content)
            content = re.sub(r"\*([^\*]+)\*", r"<i>\1</i>", content)
            html_lines.append(f"<p><b>•</b> {content}</p>")
            continue

        # Regular Paragraph
        if in_list:
            html_lines.append("</ul>")
            in_list = False

        content = stripped
        content = re.sub(r"\*\*([^\*]+)\*\*", r"<b>\1</b>", content)
        content = re.sub(r"\*([^\*]+)\*", r"<i>\1</i>", content)
        html_lines.append(f"<p>{content}</p>")

    if in_list:
        html_lines.append("</ul>")

    body_content = "\n".join(html_lines)

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
body {{
    color: #E2E8F0;
    font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
    font-size: 11.5px;
    line-height: 1.5;
    margin: 0;
    padding: 2px 4px;
    background-color: transparent;
}}
h1, h2, h3, h4 {{
    color: #38BDF8;
    margin-top: 8px;
    margin-bottom: 4px;
    font-weight: 600;
}}
h1 {{ font-size: 14.5px; border-bottom: 1px solid #334155; padding-bottom: 3px; }}
h2 {{ font-size: 13.5px; }}
h3 {{ font-size: 12.5px; }}
hr {{
    border: 0;
    border-top: 1px solid #334155;
    margin: 8px 0;
}}
.equation {{
    background-color: #1E293B;
    border-left: 3px solid #38BDF8;
    padding: 6px 12px;
    margin: 6px 0;
    border-radius: 4px;
    font-family: 'Cambria Math', 'Segoe UI Symbol', 'DejaVu Sans', serif;
    font-size: 13px;
    color: #38BDF8;
    font-weight: 500;
}}
.math-inline {{
    font-family: 'Cambria Math', 'Segoe UI Symbol', 'DejaVu Sans', serif;
    color: #F8FAFC;
    font-weight: 500;
}}
pre, code {{
    background-color: #1E293B;
    color: #38BDF8;
    font-family: 'Consolas', 'Courier New', monospace;
    padding: 1px 4px;
    border-radius: 4px;
    font-size: 11px;
}}
pre {{
    padding: 6px 8px;
    border: 1px solid #334155;
    margin: 6px 0;
}}
ul {{
    margin: 4px 0;
    padding-left: 18px;
}}
li {{
    margin-bottom: 2px;
}}
p {{
    margin: 4px 0;
}}
strong, b {{
    color: #F8FAFC;
}}
</style>
</head>
<body>
{body_content}
</body>
</html>
"""
