"""Growing crimson contribution snake.

Reads the user's contribution calendar from the GitHub GraphQL API and writes
two animated SVGs (dark and light). The snake darts from food to food on a
random, restless route, never leaves the grid, and grows by one segment for
every day with contributions.
"""
import json, os, random, sys, urllib.request

USER = os.environ.get("GH_USER", "MichelKachouh")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT = os.environ.get("OUT_DIR", "dist")

CELL, GAP, PAD = 12, 3, 10
STEP = CELL + GAP
DT = 0.04            # seconds per move
START_LEN = 3        # segments the snake starts with
HOLD = 25            # extra steps at the end before the loop restarts

CAPTION_H = 34       # room under the grid for the live stats

# Same copper palette as the rest of the profile. The dark levels are kept bright
# enough to read against the grid (the stock snk colours vanished into it).
THEMES = {
    "dark": {"empty": "#161b22", "levels": ["#7a4a2a", "#a8693b", "#c98a55", "#f0b57a"],
             "head": "#ffe3c4", "tail": "#c98a55", "text": "#c9d1d9", "muted": "#8b949e", "bar": "#c98a55"},
    "light": {"empty": "#ebedf0", "levels": ["#f3dcc4", "#e0a878", "#c98a55", "#7a4a2a"],
              "head": "#4a2a14", "tail": "#c98a55", "text": "#24292f", "muted": "#57606a", "bar": "#c98a55"},
}
LEVEL = {"FIRST_QUARTILE": 0, "SECOND_QUARTILE": 1, "THIRD_QUARTILE": 2, "FOURTH_QUARTILE": 3}


def fetch():
    if os.environ.get("FAKE_DATA"):
        return json.load(open(os.environ["FAKE_DATA"]))
    q = """query($u:String!){user(login:$u){contributionsCollection{totalCommitContributions
      contributionCalendar{totalContributions weeks{contributionDays{weekday contributionLevel contributionCount}}}}}}"""
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": q, "variables": {"u": USER}}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"})
    data = json.load(urllib.request.urlopen(req))
    if "errors" in data:
        sys.exit(f"GraphQL error: {data['errors']}")
    return data["data"]["user"]["contributionsCollection"]


def mix(a, b, t):
    a, b = [int(a[i:i + 2], 16) for i in (1, 3, 5)], [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def hunt(cells, rng):
    """Restless route: dart at a random nearby food, zig-zag on the way, take
    random detours, never leave the grid and never turn straight back."""
    food = {p for p, lvl in cells.items() if lvl is not None}
    nbrs = lambda p: [q for q in ((p[0] + 1, p[1]), (p[0] - 1, p[1]), (p[0], p[1] + 1), (p[0], p[1] - 1))
                      if q in cells]
    dist = lambda a, b: abs(a[0] - b[0]) + abs(a[1] - b[1])
    cur = rng.choice(list(cells))
    path, prev = [cur], None
    while food:
        near = sorted(food, key=lambda f: dist(cur, f))[:4]
        target = rng.choice(near)
        guard = 0
        while cur != target and guard < 400:
            guard += 1
            opts = [q for q in nbrs(cur) if q != prev]
            closer = [q for q in opts if dist(q, target) < dist(cur, target)]
            if closer and rng.random() > 0.18:
                nxt = rng.choice(closer)
            else:
                nxt = rng.choice(opts or nbrs(cur))
            prev, cur = cur, nxt
            path.append(cur)
            food.discard(cur)
        food.discard(cur)
    for _ in range(rng.randint(12, 24)):  # a last restless wander
        opts = [q for q in nbrs(cur) if q != prev] or nbrs(cur)
        prev, cur = cur, rng.choice(opts)
        path.append(cur)
    return path


def build(collection, theme, rng):
    th = THEMES[theme]
    cal = collection["contributionCalendar"]
    weeks = cal["weeks"]
    days = [d for w in weeks for d in w["contributionDays"]]
    active = sum(1 for d in days if d["contributionCount"] > 0)
    best = max((d["contributionCount"] for d in days), default=0)
    stats = (f'{cal["totalContributions"]} contributions  ·  {collection["totalCommitContributions"]} commits'
             f'  ·  {active} active days  ·  best day {best}')
    cells = {}  # (col,row) -> level or None
    for c, w in enumerate(weeks):
        for d in w["contributionDays"]:
            cells[(c, d["weekday"])] = LEVEL.get(d["contributionLevel"])
    cols = len(weeks)

    path = hunt(cells, rng)
    n = len(path)

    # a food is eaten the first time the head lands on it
    seen, foods = set(), []
    for i, p in enumerate(path):
        if cells[p] is not None and p not in seen:
            seen.add(p)
            foods.append(i)
    total_steps = n + START_LEN + len(foods) + HOLD
    T = total_steps * DT
    pct = lambda step: f"{min(step / total_steps * 100, 100):.4f}%"

    W = PAD * 2 + cols * STEP - GAP
    GRID_H = PAD * 2 + 7 * STEP - GAP
    H = GRID_H + CAPTION_H
    xy = lambda p: (PAD + p[0] * STEP, PAD + p[1] * STEP)

    css = []
    # shared movement keyframes: position of the head at every step
    kf = []
    for i in range(n):
        x, y = xy(path[i])
        kf.append(f"{pct(i)}{{transform:translate({x}px,{y}px)}}")
    x, y = xy(path[-1])
    kf.append(f"100%{{transform:translate({x}px,{y}px)}}")
    css.append("@keyframes mv{" + "".join(kf) + "}")

    body, grid = [], []
    # grid cells
    for p, lvl in cells.items():
        x, y = xy(p)
        if lvl is None:
            grid.append(f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2.5" fill="{th["empty"]}"/>')
    for k, i in enumerate(foods):
        x, y = xy(path[i])
        col = th["levels"][cells[path[i]]]
        css.append(f"@keyframes f{k}{{0%{{fill:{col}}}{pct(i)}{{fill:{th['empty']}}}100%{{fill:{th['empty']}}}}}")
        grid.append(f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2.5" fill="{col}" '
                    f'style="animation:f{k} {T:.2f}s step-end infinite"/>')

    # snake segments, drawn tail first so the head is on top
    seg_count = START_LEN + len(foods)
    for s in range(seg_count - 1, -1, -1):
        t = s / max(seg_count - 1, 1)
        fill = mix(th["head"], th["tail"], t ** 0.6)
        size = CELL + 2 if s == 0 else CELL
        off = -1 if s == 0 else 0
        anims = [f"mv {T:.2f}s step-end {s * DT:.2f}s infinite"]
        if s >= START_LEN:
            eat_step = foods[s - START_LEN]
            css.append(f"@keyframes g{s}{{0%{{opacity:0}}{pct(eat_step)}{{opacity:1}}"
                       f"{pct(total_steps - 1)}{{opacity:1}}100%{{opacity:0}}}}")
            anims.append(f"g{s} {T:.2f}s step-end infinite")
        else:
            css.append(f"@keyframes g{s}{{0%{{opacity:0}}{pct(s)}{{opacity:1}}"
                       f"{pct(total_steps - 1)}{{opacity:1}}100%{{opacity:0}}}}")
            anims.append(f"g{s} {T:.2f}s step-end infinite")
        body.append(f'<rect x="{off}" y="{off}" width="{size}" height="{size}" rx="{4 if s == 0 else 3}" '
                    f'fill="{fill}" opacity="0" style="animation:{",".join(anims)}"/>')

    # live caption: real totals from the API plus a bar that fills as the snake eats
    bar_w = W - PAD * 2
    bar_kf = ["0%{width:0}"] + [f"{pct(i)}{{width:{(k + 1) / max(len(foods), 1) * bar_w:.1f}px}}" for k, i in enumerate(foods)]
    css.append("@keyframes bar{" + "".join(bar_kf) + f"100%{{width:{bar_w}px}}}}")
    cy = GRID_H + 6
    caption = (f'<text x="{PAD}" y="{cy + 12}" font-family="ui-monospace,Consolas,monospace" font-size="12" '
               f'fill="{th["text"]}">{stats}</text>'
               f'<rect x="{PAD}" y="{cy + 20}" width="{bar_w}" height="3" rx="1.5" fill="{th["empty"]}"/>'
               f'<rect x="{PAD}" y="{cy + 20}" width="0" height="3" rx="1.5" fill="{th["bar"]}" '
               f'style="animation:bar {T:.2f}s step-end infinite"/>')

    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
            f'<style>{"".join(css)}</style>{"".join(grid)}{"".join(body)}{caption}</svg>')


def main():
    collection = fetch()
    os.makedirs(OUT, exist_ok=True)
    seed = random.randrange(1 << 30)  # same route for both themes, new route every run
    for theme in THEMES:
        with open(os.path.join(OUT, f"snake-{theme}.svg"), "w", encoding="utf-8") as f:
            f.write(build(collection, theme, random.Random(seed)))
    print("wrote", os.listdir(OUT))


if __name__ == "__main__":
    main()
