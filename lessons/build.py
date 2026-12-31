"""Keep the lesson files tidy: write each file's index and bookmarks, the README, and the zip.

Edit the lessons themselves by hand, then run:  python lessons/build.py
Written by this script, so don't edit: everything above lesson 1, the <a id> bookmarks,
the quoted boxes (what the app draws on its board) and the "Back to the index" links.
"""
import io
import json
import re
import zipfile
from pathlib import Path

HERE = Path(__file__).parent
ZIP = HERE / "stats-galaxy-lessons.zip"
LIGHTS = {"g:": "🟢 ", "y:": "🟡 ", "r:": "🔴 "}


def planets():
    """Names, topics and facts live in the app, so they are written once."""
    source = (HERE.parent / "frontend/src/galaxy/planets.ts").read_text("utf-8")
    text = r"(?:'([^']*)'|\"([^\"]*)\")"
    found = re.findall(rf"\{{ id: '(\w+)', name: '(\w+)', topic: {text}.*?fact: {text}", source)
    return [(i, name, a or b, c or d) for i, name, a, b, c, d in found]


def cell(value):
    value = str(value)
    light = LIGHTS.get(value[:2], "")
    return (light + (value[2:] if light else value)).replace("|", "/").strip()


def grid(head, rows):
    lines = [head, ["---"] * len(head), *rows]
    return ["| " + " | ".join(cell(c) if c != "---" else c for c in line) + " |" for line in lines]


def drawing(kind, b):
    """What the board shows, in words, for people who read the file and not the app."""
    unit = str(b.get("unit", ""))
    if kind == "table":
        return grid(b["head"], b["rows"])
    if kind == "cards":
        return [f"- **{c[0]}:** {c[1]}" for c in b["cards"]]
    if kind == "sort":
        return [f"- **{name}:** " + "; ".join(i[0] for i in b["items"] if i[1] == n) for n, name in enumerate(b["bins"])]
    if kind == "flow":
        return [f"- **{title}** {text}" for title, text in b["steps"]]
    if kind == "bars":
        return grid(["", unit.strip() or "Number"], [bar[:2] for bar in b["bars"]])
    if kind == "forest":
        head = ["", "Best guess", "From", "To"]
        sides = [f"Left: {b['left']}. " if b.get("left") else "", f"Right: {b['right']}." if b.get("right") else ""]
        cum = ["", "The app shows each row together with all rows before it."] if b.get("cum") else []
        return [*grid(head, b["rows"]), "", "".join(sides), *cum]
    if kind == "faces":
        out = []
        for g in b["groups"]:
            quiet = g.get("quiet", [])
            heard = [str(v) for i, v in enumerate(g["v"]) if i not in quiet]
            silent = [str(v) for i, v in enumerate(g["v"]) if i in quiet]
            out.append(f"- **{g['name']}**, stars: {', '.join(heard)}" + (f". Quiet at first: {', '.join(silent)}" if silent else ""))
        return out
    if kind == "people":
        return [f"- **{g['name']}:** {g['on']} of {g['n']} {b['on']}" for g in b["groups"]]
    if kind == "dots":
        rows = b.get("rows") or [{"name": "Values", "v": b["v"]}]
        return [f"- **{r['name']}:** {', '.join(map(str, r['v']))} {unit}" for r in rows]
    if kind == "histogram":
        return [f"Values: {', '.join(map(str, b['v']))} {unit}"]
    if kind == "bell":
        return [f"- **{c['name']}:** mean {c['m']}, SD {c['sd']} {unit}" for c in b["curves"]]
    if kind == "bayes":
        names = b.get("names", ["Prior", "Data"])
        return [f"- **{names[i]}:** about {b[k][0]} {unit}, give or take {b[k][1]}" for i, k in enumerate(["prior", "data"]) if k in b.get("show", [k])]
    if kind == "funnel":
        extra = f" {len(b['quiet'])} more were quiet." if b.get("quiet") else ""
        return [f"A funnel plot with {len(b['pts'])} dots. Left: {b['left']}. Right: {b['right']}.{extra}"]
    if kind == "cutoff":
        return [f"Two hills, **{b['names'][0]}** and **{b['names'][1]}**, with a line between them that you can move."]
    if kind == "scale":
        low, rows = b["min"], []
        for to, label, meaning in b["zones"]:
            rows.append([f"{low} to {to}{unit}", label, meaning])
            low = to
        return grid([b["name"], "", "What it means"], rows)
    if kind == "venn":
        a, both, only = b["n"]
        return [f"- Only **{b['a']}:** {a}", f"- **Both:** {both}", f"- Only **{b['b']}:** {only}"]
    if kind == "net":
        names = [n[0] for n in b["nodes"]]
        return [f"- **{names[e[0]]} – {names[e[1]]}:** {e[3] if len(e) > 3 else e[2]}" for e in b["edges"]]
    if kind == "calc":
        return ["Sliders you can move:", "", *[f"- {s[0]}: {s[4]}{s[5] if len(s) > 5 else ''}" for s in b["slides"]]]
    if kind == "plot":
        sides = [t for t in (b.get("xn"), b.get("yn")) if t]
        lines = [f"- **{line['name']}:** " + ", ".join(f"({x}, {y})" for x, y in line["pts"][:9]) + (" …" if len(line["pts"]) > 9 else "") for line in b.get("lines", [])]
        if b.get("pts"):
            lines.append("- **Dots:** " + ", ".join(f"({p[0]}, {p[1]})" for p in b["pts"]))
        return [f"A picture. Across: {sides[0]}. Up: {sides[1]}." if len(sides) == 2 else "A picture with dots.", "", *lines]
    raise ValueError(f"unknown board: {kind}")


def tidy(text, at, all_planets):
    """One file, with its index, bookmarks and drawings written again."""
    _, name, topic, fact = all_planets[at]
    body = text[re.search(r"^## 1\. ", text, re.M).start():]
    body = re.sub(r"^(?:<a id=|\[|>|---).*\n+", "", body + "\n", flags=re.M)
    index, out, lesson, part = [], [], 0, 0
    for block in re.split(r"\n\s*\n", body.strip()):
        title = re.match(r"## \d+\. (.*)", block)
        section = re.match(r"### (.*)", block)
        board = re.match(r"<!--board (\w+)\s*([\s\S]*?)-->$", block)
        if title:
            if lesson:
                out += ["[↑ Back to the index](#index)", "---"]
            lesson, part = lesson + 1, 0
            index.append((title[1], []))
            out += [f'<a id="lesson-{lesson}"></a>', f"## {lesson}. {title[1]}"]
        elif section:
            part += 1
            index[-1][1].append((section[1], f"lesson-{lesson}-{part}"))
            out += [f'<a id="lesson-{lesson}-{part}"></a>', block]
        else:
            out.append(block)
        if board:
            spec = json.loads(board[2] or "{}")
            lines = [f"**On the board{': ' + spec['title'] if spec.get('title') else ''}**", "", *drawing(board[1], spec)]
            if spec.get("note"):
                lines += ["", spec["note"]]
            out.append("\n".join(f"> {line}".rstrip() for line in lines))
    before = file_name(at - 1, all_planets) if at else None
    after = file_name(at + 1, all_planets) if at + 1 < len(all_planets) else None
    nav = " · ".join(filter(None, [
        f"[← {all_planets[at - 1][1]}]({before})" if before else "",
        "[All planets](README.md)",
        f"[{all_planets[at + 1][1]} →]({after})" if after else ""]))
    outline = []
    for n, (title, parts) in enumerate(index, 1):
        outline.append(f"{n}. **[{title}](#lesson-{n})**")
        outline.append("   " + " · ".join(f"[{p}](#{link})" for p, link in parts))
    head = [f"# {name}: {topic}", f"*{fact}*", nav, '<a id="index"></a>', f"**Index: {len(index)} lessons**", "\n".join(outline), "---"]
    return "\n\n".join([*head, *out, "[↑ Back to the index](#index)", nav]) + "\n", [t for t, _ in index]


def file_name(at, all_planets):
    return f"{at + 1:02d}-{all_planets[at][0]}.md"


def build():
    """Every file as it should be: {name: text}."""
    world, files, readme = planets(), {}, []
    total = 0
    for at, (_, name, topic, _) in enumerate(world):
        file = file_name(at, world)
        files[file], titles = tidy((HERE / file).read_text("utf-8"), at, world)
        total += len(titles)
        readme += [f"## {at + 1}. [{name}: {topic}]({file})", "\n".join(f"{n}. [{t}]({file}#lesson-{n})" for n, t in enumerate(titles, 1))]
    intro = [
        "# Stats Galaxy: all lessons",
        f"{len(world)} planets, {total} lessons. Statistics and meta-analysis from the very beginning, in easy words. The app shows the same lessons on an interactive board.",
        "Every lesson goes the same way: a first everyday example from start to finish, a second one where you do more yourself, **in short** (what it tells you, and what to do with each answer), then medicine, then questions. In the questions, the right answer has a tick.",
        "**Most trials and numbers in the lessons are made up**, to learn with. They aren’t medical advice.",
        "**[Download all lessons as a zip](stats-galaxy-lessons.zip)**",
    ]
    files["README.md"] = "\n\n".join([*intro, *readme]) + "\n"
    return files


def pack(files):
    """The same files always give the same zip."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name in sorted(files):
            info = zipfile.ZipInfo(f"stats-galaxy-lessons/{name}", (2026, 1, 1, 0, 0, 0))
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            z.writestr(info, files[name].encode("utf-8"))
    return out.getvalue()


if __name__ == "__main__":
    done = build()
    for name, text in done.items():
        (HERE / name).write_text(text, "utf-8")
    ZIP.write_bytes(pack(done))
    print(f"{len(done)} files, {ZIP.stat().st_size // 1024} KB zip")
