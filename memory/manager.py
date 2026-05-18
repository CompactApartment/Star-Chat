"""MemoryManager — 记忆系统核心：日志记录、关键字检索、时间衰减、常青记忆."""

import re
from datetime import datetime
from pathlib import Path

from utils.time_decay import compute_decay_score


class MemoryManager:
    def __init__(
        self,
        memory_dir: str = "memory",
        half_life_days: float = 30.0,
        retrieval_top_k: int = 5,
    ):
        self.memory_dir = Path(memory_dir)
        self.logs_dir = self.memory_dir / "memory_logs"
        self.memory_md = self.memory_dir / "MEMORY.md"
        self.half_life_days = half_life_days
        self.retrieval_top_k = retrieval_top_k

        self.logs_dir.mkdir(parents=True, exist_ok=True)

    # ── 写入 ─────────────────────────────────────────────

    def log_conversation(
        self,
        session_id: str,
        user_msg: str,
        assistant_msg: str,
        date: datetime | None = None,
    ) -> None:
        if date is None:
            date = datetime.now()
        date_str = date.strftime("%Y-%m-%d")

        log_path = self.logs_dir / f"{date_str}_{session_id}.md"
        entry = (
            f"## {date.strftime('%H:%M:%S')}\n\n"
            f"**User:** {user_msg}\n\n"
            f"**Star:** {assistant_msg}\n\n"
        )
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(entry)

    def add_evergreen(self, content: str, date: datetime | None = None) -> None:
        if date is None:
            date = datetime.now()
        with open(self.memory_md, "a", encoding="utf-8") as f:
            f.write(f"\n- {content}  (added {date.strftime('%Y-%m-%d')})")

    # ── 读取 ─────────────────────────────────────────────

    def retrieve(
        self,
        query: str,
        top_k: int | None = None,
        current_date: datetime | None = None,
    ) -> str:
        if top_k is None:
            top_k = self.retrieval_top_k
        if current_date is None:
            current_date = datetime.now()

        # 提取查询关键词 + 中文单字拆解
        raw_keywords = re.findall(r"[\w一-鿿]+", query.lower())
        keywords = set(raw_keywords)
        char_weights: dict[str, float] = {}
        for kw in raw_keywords:
            if re.search(r"[一-鿿]", kw) and len(kw) >= 2:
                weight = 1.0 / len(kw)
                for ch in kw:
                    if ch not in char_weights or weight > char_weights[ch]:
                        char_weights[ch] = weight

        log_files = sorted(self.logs_dir.glob("*.md"), reverse=True)
        fragments: list[tuple[float, str]] = []

        for lf in log_files[:30]:
            date_str = lf.stem[:10]
            try:
                file_date = datetime.strptime(date_str, "%Y-%m-%d")
            except ValueError:
                file_date = current_date

            content = lf.read_text(encoding="utf-8")
            turns = re.split(r"\n## \d{2}:\d{2}:\d{2}\n", content)
            for turn in turns:
                turn = turn.strip()
                if not turn:
                    continue
                turn_lower = turn.lower()
                # 完整词匹配 + 中文字符匹配
                kw_hits = sum(1 for kw in keywords if kw in turn_lower)
                ch_hits = sum(w for ch, w in char_weights.items() if ch in turn_lower)
                total_hits = kw_hits + ch_hits
                if total_hits == 0:
                    continue
                max_possible = len(keywords) + sum(char_weights.values())
                raw_score = total_hits / max(max_possible, 1)
                decayed = compute_decay_score(
                    raw_score, file_date, current_date, self.half_life_days
                )
                if decayed > 0.01:
                    clean = re.sub(
                        r"\*\*User:\*\*|\*\*Star:\*\*|\n*## \d{2}:\d{2}:\d{2}\n*",
                        " ",
                        turn,
                    ).strip()
                    clean = re.sub(r"\s+", " ", clean)
                    fragments.append((decayed, clean[:300]))

        fragments.sort(key=lambda x: x[0], reverse=True)
        seen = set()
        unique = []
        for score, text in fragments:
            key = text[:80]
            if key not in seen:
                seen.add(key)
                unique.append((score, text))

        top = unique[:top_k]
        evergreen_text = self._read_evergreen_md()

        parts = []
        if evergreen_text:
            parts.append(f"## 常青记忆（长期有效）\n\n{evergreen_text}")
        if top:
            parts.append("## 近期相关记忆\n")
            for _, doc in top:
                parts.append(f"- {doc}")

        if not parts:
            return ""
        return "\n\n".join(parts)

    def raw_retrieve(self, query: str, top_k: int = 5) -> list[dict]:
        keywords = set(re.findall(r"[\w一-鿿]+", query.lower()))
        log_files = sorted(self.logs_dir.glob("*.md"), reverse=True)
        items = []

        for lf in log_files[:10]:
            date_str = lf.stem[:10]
            content = lf.read_text(encoding="utf-8")
            turns = re.split(r"\n## \d{2}:\d{2}:\d{2}\n", content)
            for turn in turns:
                turn = turn.strip()
                if not turn:
                    continue
                hits = sum(1 for kw in keywords if kw in turn.lower())
                if hits > 0:
                    clean = re.sub(r"\*\*User:\*\*|\*\*Star:\*\*", "", turn).strip()
                    items.append({
                        "content": clean[:100],
                        "date": date_str,
                        "evergreen": False,
                        "distance": round(1.0 - hits / max(len(keywords), 1), 4),
                    })
                    if len(items) >= top_k:
                        break
            if len(items) >= top_k:
                break
        return items

    def count(self) -> int:
        """返回日志文件数量（给 TUI 显示用）."""
        return len(list(self.logs_dir.glob("*.md")))

    def _read_evergreen_md(self) -> str:
        if self.memory_md.exists():
            content = self.memory_md.read_text(encoding="utf-8").strip()
            # 去掉注释行和空行
            lines = []
            for line in content.split("\n"):
                stripped = line.strip()
                if stripped.startswith("<!--") or stripped.startswith("#") or not stripped:
                    continue
                lines.append(line)
            filtered = "\n".join(lines).strip()
            if filtered:
                return filtered
        return ""

    def read_logs(self, date_str: str) -> str:
        logs = []
        for f in sorted(self.logs_dir.glob(f"{date_str}*.md")):
            logs.append(f.read_text(encoding="utf-8"))
        return "\n\n".join(logs)

    def get_log_dates(self, limit: int = 7) -> list[str]:
        dates = set()
        for f in self.logs_dir.glob("*.md"):
            name = f.stem
            date_part = name[:10]
            if len(date_part) == 10:
                dates.add(date_part)
        return sorted(dates, reverse=True)[:limit]
