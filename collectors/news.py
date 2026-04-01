import asyncio
import feedparser
from typing import List
from pydantic import BaseModel
from collectors.gamma import Market


class NewsItem(BaseModel):
    title: str = ""
    summary: str = ""
    link: str = ""
    published: str = ""


class NewsCollector:
    async def fetch_rss_feeds(self, feed_urls: List[str]) -> List[NewsItem]:
        loop = asyncio.get_event_loop()
        tasks = [loop.run_in_executor(None, self._parse_feed, url) for url in feed_urls]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        items: List[NewsItem] = []
        seen_links = set()
        for result in results:
            if isinstance(result, Exception):
                print(f"[News] RSS error: {result}")
                continue
            for item in result:
                if item.link not in seen_links:
                    seen_links.add(item.link)
                    items.append(item)
        return items

    def _parse_feed(self, url: str) -> List[NewsItem]:
        feed = feedparser.parse(url)
        items = []
        for entry in feed.entries[:20]:
            items.append(NewsItem(
                title=entry.get("title", ""),
                summary=entry.get("summary", "")[:300],
                link=entry.get("link", ""),
                published=entry.get("published", ""),
            ))
        return items

    def generate_seed_document(self, market: Market, news_items: List[NewsItem]) -> str:
        question_words = set(market.question.lower().split())
        scored = []
        for item in news_items:
            text_words = set((item.title + " " + item.summary).lower().split())
            overlap = len(question_words & text_words)
            if overlap > 0:
                scored.append((overlap, item))

        scored.sort(key=lambda x: x[0], reverse=True)
        top_news = scored[:5]

        parts = [
            f"## Market Question\n{market.question}",
            f"\n## Description\n{market.description[:300]}",
            f"\n## Current YES Price: {market.yes_price:.1%}",
            f"## Current NO Price: {market.no_price:.1%}",
        ]

        if top_news:
            parts.append("\n## Related News")
            for _, item in top_news:
                parts.append(f"- {item.title}: {item.summary[:150]}")

        seed = "\n".join(parts)
        # 800 token approximation (~3200 chars)
        return seed[:3200]
