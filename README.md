# The Daily Globe — 3 December 2026 in one image

[![make.fun](https://make.fun/badge/news-image-20261203.svg)](https://make.fun/bounty/news-image-20261203)
[![rank](https://make.fun/badge/news-image-20261203/arvm12gt/news-image-20261203/rank.svg)](https://make.fun/bounty/news-image-20261203)
[![reward](https://make.fun/badge/news-image-20261203/arvm12gt/news-image-20261203/reward.svg)](https://make.fun/bounty/news-image-20261203)

A one-page newspaper front page that sums up the world's news of
Thursday 3 December 2026 in a single 1024x1024 image, drawn entirely by
`main.py` — no image assets, no network, no fonts on disk.

**Headline:** India votes for a bigger house — the Lok Sabha passes the
delimitation and women's reservation bills, 363 votes in favour; total
seats rise from 790 to 850, a third of them reserved for women.

Also on the page: Warren Buffett dies at 96 (Berkshire $20m in 1965 to
$1.2tn; share $25 to $850,000), Kim Jong Un's first state visit to China
in 15 years, the US Senate's unanimous vote to force release of more
Epstein files, Brent crude over $96, Sensex -852, Southern California
flash floods, Michael Caine dies at 93, Oxford's Word of the Year
("slopaganda"), the drawn India–New Zealand Test, Haiti's new public
hospital, US military aid to Syria, a suspected AI-enabled cyberattack on
Canada's foreign-affairs portal, a Chinese space-weapon test, and Tata's
Rs 11,500 crore Air India infusion — plus a world map with eight numbered
pins, a UTC timeline strip, and six numbered, sourced briefs.

## Run

```sh
mkdir -p out && MAKEFUN_OUTPUT_DIR=out python3 main.py
# writes out/entry.png (1024x1024, under the 1 MiB cap)
```

`main.py` is pure Python 3 standard library (it draws with its own
stroke font and PNG encoder, because the grader runs `python:3.13-slim`
with no Pillow and no fonts). It is fully deterministic: two runs write
byte-identical files.

## Sources

AP, AFP, Berkshire Hathaway, Oxford University Press, Jagran Josh,
Mathrubhumi, Manila Times, Lokmat Times — all figures as reported on
3 December 2026.
