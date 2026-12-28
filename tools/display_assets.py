"""Serve a local display-test asset from a checkout or the gate's linked web tree."""
import os


def local_asset(web, name):
    relative = web / name
    if os.path.isabs(name) or not relative.is_relative_to(web):
        return False
    if '..' in relative.parts or not relative.is_file():
        return False
    resolved = relative.resolve()
    if resolved == relative:
        return True
    # run_gate links the shell and the minified code from two different roots.
    if os.environ.get('SCB_GATE') != '1':
        return False
    return any(resolved == (web / anchor).resolve().parent / name
               for anchor in ('index.html', 'app.js'))
