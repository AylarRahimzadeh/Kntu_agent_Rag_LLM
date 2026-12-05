"""PDF to Markdown prompt.

Ported verbatim from the thesis MVP (``D:\\Thesis\\MVP``, roadmap section 8).
The prompt is deliberately simple, explicit and deterministic: its purpose is
to reproduce the structure of the document, not to summarize it or answer
questions about it. Do not reword it — output quality is evaluated against it.
"""

MARKDOWN_PROMPT = """Convert the provided Persian PDF into structured Markdown.

Requirements:
1. Preserve the original content.
2. Do not summarize the document.
3. Do not add information.
4. Preserve the original order.
5. Convert headings into Markdown headings.
6. Convert lists into Markdown lists.
7. Convert tables into Markdown tables when possible.
8. Preserve mathematical expressions when possible.
9. Return only Markdown.
10. Do not add explanations outside the Markdown output.
"""