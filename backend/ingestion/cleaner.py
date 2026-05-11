import re


class TextCleaner:
    def clean(self, text: str) -> str:
        # Normalize unicode whitespace variants
        text = text.replace(" ", " ").replace("​", "")
        # Collapse runs of 3+ blank lines to two
        text = re.sub(r"\n{3,}", "\n\n", text)
        # Collapse multiple spaces/tabs on a single line (preserve newlines)
        text = re.sub(r"[ \t]{2,}", " ", text)
        # Drop lines that are pure navigation noise (≤3 non-space chars)
        lines = text.splitlines()
        cleaned = [ln for ln in lines if len(ln.strip()) > 3 or ln.strip() == ""]
        return "\n".join(cleaned).strip()
