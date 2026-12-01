"""Render tools/diagram/agents.html to results/figures/agent_workflow.png with headless Chrome (Playwright).

  python -m tools.render_diagram
"""
from __future__ import annotations

import asyncio
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


async def main() -> None:
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(channel="chrome")
        page = await b.new_page(viewport={"width": 1600, "height": 1200}, device_scale_factor=2)
        await page.goto((ROOT / "tools" / "diagram" / "agents.html").as_uri())
        await page.wait_for_timeout(300)
        await page.locator("#fig").screenshot(path=str(ROOT / "results" / "figures" / "agent_workflow.png"))
        await b.close()


if __name__ == "__main__":
    asyncio.run(main())
