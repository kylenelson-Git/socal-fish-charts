"""Wait for layout in async browser tests. Leave hit testing and overlap checks to the caller."""
import asyncio


_MEASURE = """async selectors => {
    await document.fonts.ready;
    // Use the browser's frames even when a test has paused the app clock.
    const timer = globalThis.__pwClock?.builtins || globalThis;
    await new Promise(resolve => timer.requestAnimationFrame(resolve));
    return selectors.map(selector => {
        const node = document.querySelector(selector);
        // A compositor animation can report the same box on two frames mid-motion.
        // Wait out finite transitions (including a sliding parent), not looping indicators.
        for (let el = node; el; el = el.parentElement) {
            if (el.getAnimations().some(a => a.playState === 'running' &&
                Number.isFinite(a.effect?.getComputedTiming().endTime))) return null;
        }
        const rect = node?.getBoundingClientRect();
        return rect?.width && rect.height ? [rect.x, rect.y, rect.width, rect.height] : null;
    });
}"""


async def still_boxes(page, *selectors):
    """Require two consecutive frames with the same nonempty boxes within five seconds.

    Wait for the action to take effect before calling this helper. Two frames
    can agree while the page is still showing the previous layout.
    """
    async def watch():
        previous = None
        while True:
            boxes = await page.evaluate(_MEASURE, selectors)
            if boxes == previous and all(boxes):
                return
            previous = boxes

    try:
        await asyncio.wait_for(watch(), timeout=5)
    except asyncio.TimeoutError:
        raise TimeoutError(f"Layout did not settle within 5 s for {', '.join(selectors)}") from None
