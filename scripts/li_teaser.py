"""LinkedIn teaser GIF: first page clear, the other pages blurred under a fixed strip, then a closing page.
(Ali, 25 Dec 2026.) Usage: li_teaser.py <media dir>   Builds media/li-<series>-<date>.gif for the newest
clip of each series in SERIES (day-end and next-day outlook) if it is missing.
mode "pages": first page clear, the other pages blurred; "hours": the first nine hours clear, the rest blurred;
"scenes": the first pages clear, every later still page of a long clip blurred.
The site never uses these files; it keeps showing the full clips."""
import glob, os, re, shutil, subprocess, sys, tempfile
from datetime import date, timedelta
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1274
GOLD, WHITE, GREY = (245, 196, 81), (240, 244, 250), (139, 150, 168)
NOT_ADVICE = ["Descriptive analysis of published data, in a personal capacity.",
              "Not advice, not a forecast, and not a trading recommendation."]
SERIES = {
    "gb": dict(mode="pages", pages=7, hold=1.0, cover_y=892, page_y=126, page_ms=1100, name="GREAT BRITAIN · DAY-END SCORECARD",
               q="How did this day compare?", a="All seven days on Power Analytics", big="Seven days.",
               all="All seven are on Power Analytics.", foot=["Source: Elexon Insights."] + NOT_ADVICE),
    "tr": dict(mode="pages", pages=24, hold=0.6, cover_y=818, page_y=134, page_ms=440, name="TÜRKİYE · DAY-END SCORECARD",
               q="What set the price here?", a="All 24 hours on Power Analytics", big="24 hours.",
               all="All 24 are on Power Analytics.",
               foot=["Source: EPİAŞ Transparency Platform. PTF = day-ahead market price.",
                     "*Unlicensed = consumption − licensed generation, derived. Türkiye time."] + NOT_ADVICE),
    "tr-outlook": dict(mode="hours", step=1, name="TÜRKİYE · DAY-AHEAD OUTLOOK", x0=107, x1=1015,
               hide=[(118, 1274)], always=[(1140, 1274)], ahead=[(975, 1040)],
               q="When is net load lowest?", a="Full day on Power Analytics", big="24 hours.", big2="You saw nine.",
               all="The full day is on Power Analytics.",
               foot=["Source: EPİAŞ Transparency Platform. Net load = load plan − wind − solar.",
                     "Descriptive analysis of published data, in a personal capacity.", "Not advice, not a price forecast."]),
    "gb-outlook": dict(mode="hours", step=3, name="GREAT BRITAIN · DAY-AHEAD OUTLOOK", x0=0, x1=0,
               hide=[(285, 1274)], always=[], ahead=[],
               q="Which hour is the windiest?", a="Full day on Power Analytics", big="24 hours.", big2="You saw nine.",
               all="The full day is on Power Analytics.",
               foot=["Source: Elexon Insights, transmission-connected wind forecast."] + NOT_ADVICE),
    "res": dict(mode="scenes", clear=[2500, 5500], page_y=150, page_ms=1500, name="TÜRKİYE · WIND IMBALANCE SCORECARD",
               q="What did the errors cost?", a="Full scorecard on Power Analytics", big="One wind plant.", big2="What did it score?",
               all="The full scorecard is on Power Analytics.",
               foot=["Source: EPİAŞ Transparency Platform.", "One plant a day, picked at random, shown anonymously."] + NOT_ADVICE[:1] + ["Not investment advice."]),
    "fc": dict(mode="hours", step=0, dir="dpf", suffix="-en", out="dpf/li-dpf-blur-%s.gif", cover_y=760, x0=0, x1=0,
               name="TÜRKİYE · DAILY PRICE FORECAST", hide=[(215, 1274)], always=[], ahead=[],
               q="Which hour costs most?", a="Full day on Power Analytics", big="24 hours.", big2="You saw nine.",
               all="The full forecast is on Power Analytics.",
               foot=["Source: EPİAŞ Transparency Platform.", "A statistical forecast, made before the real price was known.",
                     "Published in a personal capacity. Not trading advice."])}


def font(size, bold=True):
    names = ["Inter-Bold", "Inter-Regular"]
    for ext in ("otf", "ttf", "ttc"):
        for p in glob.glob("/usr/share/fonts/**/%s.%s" % (names[0 if bold else 1], ext), recursive=True):
            return ImageFont.truetype(p, size)
    raise SystemExit("Inter font missing")


def blur(a, s):
    q = cv2.resize(a, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
    return cv2.resize(cv2.GaussianBlur(q, (0, 0), s / 4), (W, H), interpolation=cv2.INTER_CUBIC)


def build(kind, clip, day, out):
    c, tmp = SERIES[kind], tempfile.mkdtemp()
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", clip, "-fps_mode", "passthrough", tmp + "/f%04d.png"], check=True)
        probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "frame=pts_time",
                                "-of", "csv=p=0", clip], capture_output=True, text=True, check=True).stdout
        pts = [float(x.strip(",")) for x in probe.split()]
        files = sorted(glob.glob(tmp + "/f*.png"))
        assert len(files) == len(pts), "frame count"
        if c["mode"] == "scenes":  # still pages of 2 s or more, by frame difference; the last one is the method page
            small = [cv2.resize(cv2.imread(f, 0), (135, 159), interpolation=cv2.INTER_AREA).astype(np.int16) for f in files]
            hold, a = [], 0
            for i in range(1, len(small) + 1):
                if i == len(small) or np.abs(small[i] - small[i - 1]).max() > 3:
                    if pts[i - 1] - pts[a] >= 1.9:
                        hold.append(i - 1)
                    a = i
            assert 6 <= len(hold) <= 16, "layout changed: %d still pages" % len(hold)
        elif c["mode"] == "hours":
            hold = [0] + [1 + c["step"] * h if c["step"] else int(35 + 4.2 * h) + 2 for h in range(24)]  # step 0: price forecast, 0.42 s an hour
            assert len(files) == 406 if not c["step"] else len(files) == 1 + 24 * c["step"] + (2 if c["step"] == 1 else 0), "layout changed: %d frames" % len(files)
        else:
            hold = [i for i in range(len(pts) - 1) if pts[i + 1] - pts[i] >= c["hold"] - .01] + [len(pts) - 1]
            assert len(hold) >= c["pages"] + 2, "layout changed: %d held pages" % len(hold)  # cover, pages, closing
        rd = lambda i: cv2.cvtColor(cv2.imread(files[i]), cv2.COLOR_BGR2RGB)[:H]  # the source GIF is 1 px taller than its clip
        cover_src = rd(hold[0])
        assert cover_src.shape[:2] == (H, W), "size changed: %s" % (cover_src.shape,)

        def cover():
            o = cover_src.copy()
            o[c["cover_y"]:] = blur(cover_src, 34)[c["cover_y"]:]
            return o

        def page(n, k=1.0):  # n = 1.. pages; the last page is the day/hour already shown on the cover
            a = rd(hold[n])
            o = a.copy()
            o[c["page_y"]:] = blur(a, 10 + 32 * k)[c["page_y"]:]
            return o

        def strip(o, al=1.0):
            im, v, A = Image.fromarray(o).convert("RGBA"), Image.new("RGBA", (W, H), (0, 0, 0, 0)), int(255 * al)
            d = ImageDraw.Draw(v)
            d.rounded_rectangle((110, 540, 970, 748), 26, fill=(9, 14, 24, A), outline=GOLD + (int(160 * al),), width=2)
            d.text((W / 2, 614), c["q"], font=font(54), fill=WHITE + (A,), anchor="mm")
            d.text((W / 2, 686), c["a"], font=font(38, False), fill=GOLD + (A,), anchor="mm")
            return np.array(Image.alpha_composite(im, v).convert("RGB"))

        def closing():
            im = Image.new("RGB", (W, H), tuple(int(x) for x in cover_src[H - 6, 6]))
            d = ImageDraw.Draw(im)
            st = day - timedelta(days=6)
            when = f"{day.day} {day:%B %Y}" if kind != "gb" else f"{st.day} {st:%B} to {day.day} {day:%B %Y}"
            d.text((66, 58), c["name"], font=font(40), fill=WHITE)
            d.text((66, 112), when, font=font(32, False), fill=GREY)
            d.text((66, 400), c["big"], font=font(92 if len(c["big"]) < 16 else 80), fill=WHITE)
            d.text((66, 508), c.get("big2", "You saw one."), font=font(92 if len(c.get("big2", "")) < 16 else 80), fill=GOLD)
            d.text((66, 668), c["all"], font=font(46, False), fill=WHITE)
            d.text((66, 744), "Link in the post.", font=font(46), fill=GOLD)
            d.text((66, 826), "alibingul-dev.github.io/power-analytics", font=font(34, False), fill=GREY)
            for n, t in enumerate(c["foot"]):
                d.text((66, 1220 - 38 * (len(c["foot"]) - n)), t, font=font(26, False), fill=GREY)
            return np.array(im)

        def hour(h, k=None):  # k None: clear so far; else how far the blur has come in
            a = rd(hold[1 + h])
            o, b = a.copy(), blur(a, 30)
            for y0, y1 in c["always"]:
                o[y0:y1] = b[y0:y1]
            x = int(c["x0"] + (h + 1) * (c["x1"] - c["x0"]) / 24)
            for y0, y1 in c["ahead"]:
                o[y0:y1, x:] = b[y0:y1, x:]
            if k is not None:
                b = blur(a, 8 + 34 * k)
                for y0, y1 in c["hide"]:
                    o[y0:y1] = b[y0:y1]
            return o

        if c["mode"] == "pages":
            seq = [(cover(), 6000), (page(1, .3), 120), (strip(page(1, .7), .5), 120)]
            seq += [(strip(page(n)), c["page_ms"]) for n in range(1, c["pages"])]
        elif c["mode"] == "scenes":
            n0 = len(c["clear"])
            seq = [(rd(hold[n]), ms) for n, ms in enumerate(c["clear"])]
            seq += [(page(n0, .3), 120), (strip(page(n0, .7), .5), 120)]
            seq += [(strip(page(n)), c["page_ms"]) for n in range(n0, len(hold) - 1)]
        else:
            seq = [(cover(), 5000)] if "cover_y" in c else []
            seq += [(hour(0), 1500)] + [(hour(h), 480) for h in range(1, 8)] + [(hour(8), 3000)]
            seq += [(hour(9, .15), 160), (strip(hour(9, .5), .5), 160)] + [(strip(hour(h, 1)), 440) for h in range(9, 24)]
        seq.append((closing(), 9000))
        lines = []
        for n, (a, ms) in enumerate(seq):
            Image.fromarray(a).save("%s/o%02d.png" % (tmp, n))
            lines += ["file '%s/o%02d.png'" % (tmp, n), "duration %.3f" % (ms / 1000)]
        lines.append("file '%s/o%02d.png'" % (tmp, len(seq) - 1))
        open(tmp + "/l.txt", "w").write("\n".join(lines))
        t = tmp + "/out.gif"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", tmp + "/l.txt", "-fps_mode", "passthrough",
                        "-lavfi", "split[a][b];[a]palettegen=stats_mode=full[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle",
                        t], check=True)
        g, mb = Image.open(t), os.path.getsize(t) / 1e6
        assert g.n_frames <= 250 and mb <= 7.8, "too large: %d frames, %.2f MB" % (g.n_frames, mb)
        shutil.copyfile(t, out)
        print(out, g.n_frames, "frames", round(sum(ms for _, ms in seq) / 1000, 1), "s", round(mb, 2), "MB")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    media, failed = sys.argv[1], False
    if len(sys.argv) == 5:  # <media> <kind> <clip or GIF> <date>: build this one again even if it exists (gb-outlook, per attempt)
        kind, clip, d = sys.argv[2:]
        build(kind, clip, date.fromisoformat(d), os.path.join(media, "li-%s-%s.gif" % (kind, d)))
        sys.exit(0)
    for kind, c in SERIES.items():
        src = os.path.join(media, "..", c["dir"]) if c.get("dir") else media
        pat = re.escape(kind) + r"-(\d{4}-\d{2}-\d{2})" + re.escape(c.get("suffix", "")) + r"\.mp4"
        days = sorted(m.group(1) for m in (re.fullmatch(pat, f) for f in (os.listdir(src) if os.path.isdir(src) else [])) if m)
        if not days:
            continue
        d = days[-1]
        out = os.path.join(media, "..", c["out"] % d) if c.get("out") else os.path.join(media, "li-%s-%s.gif" % (kind, d))
        if os.path.exists(out):
            print("exists", out)
            continue
        try:
            build(kind, os.path.join(src, "%s-%s%s.mp4" % (kind, d, c.get("suffix", ""))), date.fromisoformat(d), out)
        except Exception as ex:  # one series never blocks the others; the publisher then posts the normal version
            failed = True
            print("::error::%s teaser: %s" % (kind, ex))
    sys.exit(1 if failed else 0)
