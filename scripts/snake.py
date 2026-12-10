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

THEMES = {
    "dark": {"empty": "#161b22", "levels": ["#3d0611", "#8b0a1e", "#dc143c", "#ff1f4b"],
             "head": "#ffe3e9", "tail": "#ff1f4b"},
    "light": {"empty": "#ebedf0", "levels": ["#ffc2cc", "#ff6b81", "#dc143c", "#8b0a1e"],
              "head": "#5c0614", "tail": "#dc143c"},
}
LEVEL = {"FIRST_QUARTILE": 0, "SECOND_QUARTILE": 1, "THIRD_QUARTILE": 2, "FOURTH_QUARTILE": 3}


def fetch():
    if os.environ.get("FAKE_DATA"):
        return json.load(open(os.environ["FAKE_DATA"]))
    q = """query($u:String!){user(login:$u){contributionsCollection{contributionCalendar{
      weeks{contributionDays{weekday contributionLevel}}}}}}"""
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": q, "variables": {"u": USER}}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"})
    data = json.load(urllib.request.urlopen(req))
    if "errors" in data:
        sys.exit(f"GraphQL error: {data['errors']}")
    return data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]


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


def build(weeks, theme, rng):
    th = THEMES[theme]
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
    H = PAD * 2 + 7 * STEP - GAP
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

    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
            f'<style>{"".join(css)}</style>{"".join(grid)}{"".join(body)}</svg>')


def main():
    weeks = fetch()
    os.makedirs(OUT, exist_ok=True)
    seed = random.randrange(1 << 30)  # same route for both themes, new route every run
    for theme in THEMES:
        with open(os.path.join(OUT, f"snake-{theme}.svg"), "w") as f:
            f.write(build(weeks, theme, random.Random(seed)))
    print("wrote", os.listdir(OUT))


if __name__ == "__main__":
    main()
