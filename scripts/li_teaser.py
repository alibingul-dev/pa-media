"""LinkedIn teaser GIF: first page clear, the other pages blurred under a fixed strip, then a closing page.
(Ali, 25 Dec 2026.) Usage: li_teaser.py <media dir>   Builds media/li-<series>-<date>.gif for the newest
gb-<date>.mp4 (GB day-end, seven days) and tr-<date>.mp4 (Türkiye day-end, 24 hours) if it is missing.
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
    "gb": dict(pages=7, hold=1.0, cover_y=892, page_y=126, page_ms=1100, name="GREAT BRITAIN · DAY-END SCORECARD",
               q="How did this day compare?", a="All seven days on Power Analytics", big="Seven days.",
               all="All seven are on Power Analytics.", foot=["Source: Elexon Insights."] + NOT_ADVICE),
    "tr": dict(pages=24, hold=0.6, cover_y=818, page_y=134, page_ms=440, name="TÜRKİYE · DAY-END SCORECARD",
               q="What set the price here?", a="All 24 hours on Power Analytics", big="24 hours.",
               all="All 24 are on Power Analytics.",
               foot=["Source: EPİAŞ Transparency Platform. PTF = day-ahead market price.",
                     "*Unlicensed = consumption − licensed generation, derived. Türkiye time."] + NOT_ADVICE)}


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
        hold = [i for i in range(len(pts) - 1) if pts[i + 1] - pts[i] >= c["hold"] - .01] + [len(pts) - 1]
        assert len(hold) >= c["pages"] + 2, "layout changed: %d held pages" % len(hold)  # cover, pages, closing
        rd = lambda i: cv2.cvtColor(cv2.imread(files[i]), cv2.COLOR_BGR2RGB)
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
            when = f"{day.day} {day:%B %Y}" if kind == "tr" else f"{st.day} {st:%B} to {day.day} {day:%B %Y}"
            d.text((66, 58), c["name"], font=font(40), fill=WHITE)
            d.text((66, 112), when, font=font(32, False), fill=GREY)
            d.text((66, 400), c["big"], font=font(92), fill=WHITE)
            d.text((66, 508), "You saw one.", font=font(92), fill=GOLD)
            d.text((66, 668), c["all"], font=font(46, False), fill=WHITE)
            d.text((66, 744), "Link in the post.", font=font(46), fill=GOLD)
            d.text((66, 826), "alibingul-dev.github.io/power-analytics", font=font(34, False), fill=GREY)
            for n, t in enumerate(c["foot"]):
                d.text((66, 1220 - 38 * (len(c["foot"]) - n)), t, font=font(26, False), fill=GREY)
            return np.array(im)

        seq = [(cover(), 6000), (page(1, .3), 120), (strip(page(1, .7), .5), 120)]
        seq += [(strip(page(n)), c["page_ms"]) for n in range(1, c["pages"])] + [(closing(), 9000)]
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
    for kind in SERIES:
        days = sorted(m.group(1) for m in (re.fullmatch(kind + r"-(\d{4}-\d{2}-\d{2})\.mp4", f) for f in os.listdir(media)) if m)
        if not days:
            continue
        out = os.path.join(media, "li-%s-%s.gif" % (kind, days[-1]))
        if os.path.exists(out):
            print("exists", out)
            continue
        try:
            build(kind, os.path.join(media, "%s-%s.mp4" % (kind, days[-1])), date.fromisoformat(days[-1]), out)
        except Exception as ex:  # one series never blocks the other; the publisher then posts the normal version
            failed = True
            print("::error::%s teaser: %s" % (kind, ex))
    sys.exit(1 if failed else 0)
