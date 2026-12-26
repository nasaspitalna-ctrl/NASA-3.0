class ContextOptimizer:
    """Limits conversation history without modifying persistent memory."""

    MAX_MESSAGES = 20
    MAX_TOTAL_CHARS = 12000
    MAX_MESSAGE_CHARS = 6000

    def optimize(self, history):
        if not isinstance(history, (list, tuple)):
            history = []

        valid = []

        for item in history:
            if not isinstance(item, dict):
                continue

            role = item.get("role")
            content = item.get("content")

            if role not in ("user", "assistant"):
                continue

            if not isinstance(content, str) or not content.strip():
                continue

            if len(content) > self.MAX_MESSAGE_CHARS:
                continue

            valid.append({
                "role": role,
                "content": content
            })

        selected = []
        total_chars = 0

        for item in reversed(valid):
            size = len(item["content"])

            if len(selected) >= self.MAX_MESSAGES:
                break

            if total_chars + size > self.MAX_TOTAL_CHARS:
                continue

            selected.append(item)
            total_chars += size

        selected.reverse()

        stats = {
            "input_count": len(history),
            "valid_count": len(valid),
            "selected_count": len(selected),
            "total_chars": total_chars,
            "skipped_count": len(history) - len(selected)
        }

        return selected, stats