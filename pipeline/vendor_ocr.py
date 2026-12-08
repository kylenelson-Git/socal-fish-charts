"""The text reader for "Add spots from a screenshot" (web/vendor/ocr/): Tesseract OCR compiled to WebAssembly.

It runs on the phone, so a screenshot of someone's spots never leaves it. The engine is hosted with the app like Leaflet is
(the page's security settings allow code from the app's own address only), but its files are big (about 15 MB), so instead of
living in the repository they are fetched here, on the build machine, from the npm registry at exact versions. Every download is
checked against the hashes below (the package's sha512 as npm publishes it, and each file's sha256), so a changed or tampered
package can't ride along: on any mismatch or download problem nothing is installed, the build carries on, and the app shows the
screenshot reader as unavailable.

    python3 vendor_ocr.py            # fills ../web/vendor/ocr (skips what's already there and correct)
"""
import base64, hashlib, io, json, os, shutil, sys, tarfile, urllib.request

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web", "vendor", "ocr")
VERSION = "7.0.0"
PACKAGES = [  # tarball, sha512 (npm's integrity value), {file inside the package: (name here, sha256 in base64, bytes)}
    ("https://registry.npmjs.org/tesseract.js/-/tesseract.js-7.0.0.tgz",
     "exPBkd+z+wM1BuMkx/Bjv43OeLBxhL5kKWsz/9JY+DXcXdiBjiAch0V49QR3oAJqCaL5qURE0vx9Eo+G5YE7mA==",
     {"package/dist/tesseract.min.js": ("tesseract.min.js", "AAwn2c0N72Vfd7NscqOJwKsTeTqjHLTXqrVtCcCvvH4=", 62961),
      "package/dist/worker.min.js": ("worker.min.js", "V2t99+M5PhN+UYSTV8mttT/nrBu2m/oGzz1hUg8YLG0=", 111307)}),
    ("https://registry.npmjs.org/tesseract.js-core/-/tesseract.js-core-7.0.0.tgz",
     "WnNH518NzmbSq9zgTPeoF8c+xmilS8rFIl1YKbk/ptuuc7p6cLNELNuPAzcmsYw450ca6bLa8j3t0VAtq435Vw==",
     {"package/tesseract-core-lstm.wasm.js": ("tesseract-core-lstm.wasm.js", "7vX4svjiDhUGgLIK2uxKYLq6/uOtvoqUWDyB/uRuhoA=", 3896484),
      "package/tesseract-core-simd-lstm.wasm.js": ("tesseract-core-simd-lstm.wasm.js", "xYtGpMeWwLivzPd1kdW4dbaJa0XUArvOjKpvU2JEezg=", 3899472),
      "package/tesseract-core-relaxedsimd-lstm.wasm.js": ("tesseract-core-relaxedsimd-lstm.wasm.js", "hhpTbPnvjmPLZE1XurOcOI8399a29gAkt0HF9rOaWbM=", 3905767)}),
    ("https://registry.npmjs.org/@tesseract.js-data/eng/-/eng-1.0.0.tgz",
     "mbTumm6KQPUHyzTPQaF3ObXYnx0SqqfV2nabqFVQBwD6Kl7PhGSLSzOlfFTWy0P3BjghaSKA2W9GB19Jk+ZcTg==",
     {"package/4.0.0_best_int/eng.traineddata.gz": ("eng.traineddata.gz", "RbTLNGckrBd08cNvQvGCuIe82yjr5j5v/5CsQfP8/5E=", 2952873)}),
]
NOTICE = """Text reader for screenshots: Tesseract OCR, compiled to WebAssembly.

tesseract.js 7.0.0 and tesseract.js-core 7.0.0: Copyright the tesseract.js authors, Apache License 2.0.
  https://github.com/naptha/tesseract.js   https://github.com/naptha/tesseract.js-core
Tesseract OCR: Copyright Google Inc. and the Tesseract authors, Apache License 2.0. https://github.com/tesseract-ocr/tesseract
English language data (tessdata_best, integer): Apache License 2.0. https://github.com/tesseract-ocr/tessdata_best

The Apache License 2.0: https://www.apache.org/licenses/LICENSE-2.0 (the full text ships with the app: vendor/APACHE-LICENSE-2.0.txt)
These files are unmodified copies from the npm registry (tesseract.js, tesseract.js-core, @tesseract.js-data/eng).
"""
sha256 = lambda b: base64.b64encode(hashlib.sha256(b).digest()).decode()


def have():
    try:
        for _, _, files in PACKAGES:
            for name, h, n in files.values():
                p = os.path.join(OUT, name)
                if os.path.getsize(p) != n or sha256(open(p, "rb").read()) != h: return False
        return json.load(open(os.path.join(OUT, "ok.json"))).get("v") == VERSION
    except Exception:  # noqa: BLE001
        return False


def main():
    if have(): print("the text reader is already here and checks out"); return 0
    tmp = OUT + ".part"; shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
    try:
        for url, integrity, files in PACKAGES:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "SoCalFishCharts-build"}), timeout=120) as r: raw = r.read()
            if base64.b64encode(hashlib.sha512(raw).digest()).decode() != integrity: raise RuntimeError(f"{url}: the package doesn't match its published hash")
            with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tar:
                for member, (name, h, n) in files.items():
                    f = tar.extractfile(member)
                    if f is None: raise RuntimeError(f"{member}: not in the package")
                    b = f.read()
                    if len(b) != n or sha256(b) != h: raise RuntimeError(f"{member}: the file doesn't match its hash")
                    open(os.path.join(tmp, name), "wb").write(b); print(f"  {name}: {len(b):,} bytes, hash ok")
        open(os.path.join(tmp, "LICENSE.txt"), "w").write(NOTICE)
        json.dump({"v": VERSION, "bytes": sum(n for _, _, fs in PACKAGES for _, _, n in fs.values())}, open(os.path.join(tmp, "ok.json"), "w"))
        shutil.rmtree(OUT, ignore_errors=True); os.replace(tmp, OUT)
        print("the text reader is installed"); return 0
    except Exception as e:  # noqa: BLE001
        shutil.rmtree(tmp, ignore_errors=True); shutil.rmtree(OUT, ignore_errors=True)
        print(f"::warning::The screenshot text reader wasn't installed this run ({e}): the app will say it's unavailable")
        return 0


if __name__ == "__main__":
    sys.exit(main())
