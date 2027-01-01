"""Poll map and print checks directly, including on pages that forbid script evaluation by string."""
from time import monotonic


def _pause(deadline, condition, timeout):
    remaining = (deadline - monotonic()) * 1000
    if remaining <= 0:
        raise TimeoutError(f"Still false after {timeout} ms: {condition}")
    return min(50, remaining)


def until(page, condition, *, arg=None, timeout=30000):
    deadline = monotonic() + timeout / 1000
    while not page.evaluate(condition, arg):
        page.wait_for_timeout(_pause(deadline, condition, timeout))


async def until_async(page, condition, *, arg=None, timeout=30000):
    deadline = monotonic() + timeout / 1000
    while not await page.evaluate(condition, arg):
        await page.wait_for_timeout(_pause(deadline, condition, timeout))
