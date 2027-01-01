"""Wait for layout in async browser tests. Leave hit testing and overlap checks to the caller."""
import asyncio


_MEASURE = """async selectors => {
    await document.fonts.ready;
    // Use the browser's frames even when a test has paused the app clock.
    const timer = globalThis.__pwClock?.builtins || globalThis;
    await new Promise(resolve => timer.requestAnimationFrame(resolve));
    return selectors.map(selector => {
        const rect = document.querySelector(selector)?.getBoundingClientRect();
        return rect?.width && rect.height ? [rect.x, rect.y, rect.width, rect.height] : null;
    });
}"""


async def still_boxes(page, *selectors):
    """Require two consecutive frames with the same nonempty boxes within five seconds."""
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
