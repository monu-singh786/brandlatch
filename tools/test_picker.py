"""Exercise the offline area picker in a fresh headless Chrome profile, then use its JSON in the CLI."""

import argparse
import base64
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

SKILL = Path(__file__).resolve().parents[1] / "skills" / "brandlatch"
CLI = SKILL / "scripts" / "brandlatch.py"

HARNESS = r"""
<script>
(async function(){
  const record = (result) => {
    const pre = document.createElement("pre");
    pre.id = "picker-result";
    pre.textContent = JSON.stringify(result);
    document.body.appendChild(pre);
  };
  function test(value, message) { if (!value) throw Error(message); }
  try {
    const file = new File([Uint8Array.from(atob("SAMPLE_DATA"), c=>c.charCodeAt(0))],
                          "fictional.png", {type:"image/png"});
    test(recipe() === null && el("save").disabled, "blank state");
    await loadPoster(file);
    test(view.width === 900 && view.height === 700 && fileHash === "SAMPLE_ID", "file identity");
    test(recipe() === null, "no default area");
    const rect = view.getBoundingClientRect();
    const eventAt = (x,y)=>({clientX:rect.left+x*rect.width/900,clientY:rect.top+y*rect.height/700,pointerId:7});
    start = {x:840,y:330,id:7};
    drag(eventAt(60,190)); start=null;refresh();
    test(JSON.stringify(box()) === "[60,190,780,140]", "reverse drag");
    el("pickFill").click();
    const {clientX,clientY} = eventAt(30,60);
    view.dispatchEvent(new PointerEvent("pointerdown",{clientX,clientY,button:0,pointerId:8}));
    test(el("fill").value==="#faedda", "cover sampler");
    el("pickInk").click();
    const dot = eventAt(100,90);
    view.dispatchEvent(new PointerEvent("pointerdown",{...dot,button:0}));
    test(el("ink").value==="#442139", "ink sampler");
    el("cover").click();
    test(cover && el("cover").getAttribute("aria-pressed")==="true","cover preview");
    el("x").value = "799";refresh();
    test(el("save").disabled && recipe()===null, "bounds");
    el("x").value = "60";el("baseline").value = "170";refresh();
    test(el("save").disabled, "baseline");
    el("baseline").value = "99"; el("size").value="98"; refresh();
    test(!el("save").disabled, "ready");
    let downloaded;
    const realCreate = URL.createObjectURL.bind(URL);
    URL.createObjectURL = blob=>{downloaded=blob;return realCreate(blob);};
    HTMLAnchorElement.prototype.click = function(){test(this.download==="brandlatch-area.json", "download name");};
    el("save").click();
    const saved = JSON.parse(await downloaded.text());
    test(JSON.stringify(saved) === JSON.stringify(recipe()), "saved JSON");
    test(!JSON.stringify(saved).includes("fictional"), "privacy");
    el("reset").click();
    test(recipe()===null && el("save").disabled,"clear");
    record({ok:true, saved});
  }catch(e){record({ok:false,message:String(e)});}
})();
</script>
"""


def run_chrome(chrome, url, profile):
    args = [
        chrome,
        "--headless",
        "--disable-background-networking",
        "--disable-extensions",
        "--disable-component-update",
        "--disable-sync",
        "--no-first-run",
        "--no-default-browser-check",
        "--user-data-dir=" + str(profile),
        "--virtual-time-budget=9000",
        "--dump-dom",
        url,
    ]
    p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=50)
    if p.returncode:
        raise RuntimeError("The isolated test browser could not run. Check the specified executable.")
    match = re.search(r'<pre id="picker-result">(.*?)</pre>', p.stdout.decode("utf-8"))
    if not match:
        raise RuntimeError("The local test did not finish in the browser time budget.")
    result = json.loads(unescape(match.group(1)))
    if not result["ok"]:
        raise AssertionError(result)
    return result["saved"]


def cli(*args):
    p = subprocess.run([sys.executable, "-B", str(CLI), *map(str, args)], capture_output=True, timeout=60)
    if p.returncode:
        raise RuntimeError(p.stderr.decode())
    return json.loads(p.stdout)


def test_picker(chrome):
    with tempfile.TemporaryDirectory(prefix="brandlatch picker ") as work:
        temp = Path(work)
        poster = temp / "original.png"
        canvas = Image.new("RGB", (900, 700), "#FAEDDA")
        drawing = ImageDraw.Draw(canvas)
        drawing.rectangle((60, 50, 140, 130), fill="#442139")
        font = ImageFont.truetype(str(SKILL / "assets/fonts/DMSerifDisplay-Regular.ttf"), 98)
        drawing.text((60, 289), "Morning walks", font=font, anchor="ls", fill="#442139")
        canvas.save(poster)
        template = (SKILL / "assets/area-picker.html").read_text(encoding="utf-8")
        code = HARNESS.replace("SAMPLE_DATA", base64.b64encode(poster.read_bytes()).decode())
        code = code.replace("SAMPLE_ID", sha256(poster.read_bytes()).hexdigest())
        page = temp / "test.html"
        page.write_text(template.replace("</body>", code + "</body>"), encoding="utf-8")
        saved = run_chrome(chrome, page.as_uri(), temp / "disposable profile")
        area = temp / "area.json"
        area.write_text(json.dumps(saved), encoding="utf-8")
        kit, review, lock, out = (temp / n for n in ["kit", "review", "lock", "result"])
        cli("init", "--flat", poster, "--area", area, "--out", kit)
        cli("preview", "--kit", kit, "--out", review)
        cli("lock", "--kit", kit, "--approve", review, "--out", lock)
        args = ["--lock", lock, "--set", "headline=Evening walks", "--only", "headline"]
        cli("render", *args, "--out", out)
        report = cli("verify", *args, "--result", out)
        assert report["changed_pixels"] > 0 and report["outside"] == 0
        print(
            "PASS · Browser selection, color sampling, bounds, saved JSON, reset, import, render and verification"
        )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--chrome",
        default=shutil.which("google-chrome")
        or shutil.which("chromium")
        or "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    )
    test_picker(ap.parse_args().chrome)
