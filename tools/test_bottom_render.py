"""Bottom in 3-D appearance, memory and render budget. Same fixtures as the screen checks."""
from test_bottom_screen import (
    main, credits, north_reduced_motion, app_transition, contrast,
    resources, swap_resources, drawing_memory, render_budget,
)


TESTS = {
    "10-width-and-credits": credits,
    "11-north-reduced-motion": north_reduced_motion,
    "12-app-transition": app_transition,
    "13-readable-contrast": contrast,
    "14-disposal": resources,
    "14-one-drawing-and-svg-overlay": swap_resources,
    "14-memory": drawing_memory,
    "15-render-budget": render_budget,
}


if __name__ == "__main__":
    raise SystemExit(main(TESTS))
