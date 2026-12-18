"""Draw report illustrations and a replay of the presentation's window plot."""
import csv
import sys
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

out = Path(sys.argv[1] if len(sys.argv) > 1 else "measured")
ink, red, teal, muted = "#142d42", "#ad4324", "#05685f", "#425566"
grid = "#dbe3e5"
plt.rcParams.update({"font.size": 12, "text.color": ink, "axes.labelcolor": ink,
                     "xtick.color": ink, "ytick.color": ink, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.edgecolor": muted})


def save(fig, filename):
    fig.savefig(out / filename, dpi=250, facecolor="white")
    plt.close(fig)


def feedback():
    fig = plt.figure(figsize=(7, 1.88))
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, 7), ylim=(0, 1.88))
    ax.axis("off")
    for x, text in [(1.04, "Resident pages"), (3.74, "Ghost IDs"), (5.99, "If requested again")]:
        ax.text(x, 1.69, text, ha="center", va="center", weight="bold", fontsize=11.5)
    for y, src, dest, change, col in [(.99, "T1   Recent", "B1", "Raise p", teal),
                                        (.27, "T2   Reused", "B2", "Lower p", red)]:
        for x, width, label, color in [(0.03, 2.02, src, col), (3.24, 1, dest, col),
                                        (5.10, 1.79, change, ink)]:
            ax.add_patch(Rectangle((x, y-.24), width, .49, facecolor=color, edgecolor="none"))
            ax.text(x+width/2, y, label, color="white", ha="center", va="center", weight="bold")
        for start, end, label in [(2.05, 3.24, "evict"), (4.24, 5.10, "miss")]:
            ax.annotate("", (end, y-.04), (start, y-.04),
                        arrowprops=dict(arrowstyle="->", lw=1.6, color=muted))
            ax.text((start+end)/2, y+.06, label, ha="center", fontsize=10.5)
    save(fig, "feedback.png")


def scan(rows):
    # Categorical positions keep the one-page threshold visible.
    fig, ax = plt.subplots(figsize=(7, 2.78))
    fig.subplots_adjust(left=.088, right=.975, bottom=.25, top=.79)
    lengths = [0, 3, 4, 5, 16, 32]
    for scenario, policy, color, offset, marker, label in [
            ("ordered", "LRU", ink, -.17, "o", "LRU ordered"),
            ("shuffled", "LRU", red, 0, "D", "LRU shuffled"),
            ("ordered", "ARC", teal, .17, "s", "ARC ordered")]:
        for i, length in enumerate(lengths):
            values = [int(r["pass1"]) for r in rows if r["capacity"] == "16"
                      and r["scenario"] == scenario and r["policy"] == policy
                      and int(r["scan_length"]) == length]
            avg = mean(values)
            ax.errorbar(i+offset, avg, yerr=[[avg-min(values)], [max(values)-avg]],
                        fmt=marker, ms=7, color=color, lw=1.8, capsize=4 if min(values) != max(values) else 0,
                        label=label if i == 0 else None)
    ax.axvline(2.5, linestyle="--", lw=1.0, color=muted)
    ax.text(3.14, 3.4, "3.4", color=red, va="center", weight="bold", fontsize=11)
    ax.set(xticks=range(6), xticklabels=lengths, xlim=(-.48, 5.48), ylim=(-1, 13),
           yticks=[0, 3, 6, 9, 12], ylabel="Misses", xlabel="Distinct pages scanned")
    ax.grid(axis="y", color=grid)
    ax.set_axisbelow(True)
    ax.legend(loc="lower center", bbox_to_anchor=(.5, 1.02), ncol=3, frameon=False,
              columnspacing=1.1, handletextpad=.3, fontsize=11)
    save(fig, "scan.png")


def baseline(rows):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), layout="constrained")
    for ax, name in zip(axes, ["scan", "shift"]):
        for policy, color, marker in [("LRU", ink, "o"), ("ARC", red, "x")]:
            r = next(r for r in rows if r["workload"] == name and r["seed"] == "11"
                     and r["capacity"] == "16" and r["policy"] == policy)
            ax.plot(range(1, 13), [int(v)/10 for v in r["windows"].split(";")],
                    marker=marker, color=color, label=policy)
        for x in ([4.5, 8.5] if name == "scan" else [6.5]):
            ax.axvline(x, color=muted, linestyle="--")
        ax.set(title=name.capitalize()+" (seed 11, capacity 16)", xlabel="Window (1,000 requests)",
               ylabel="Hit rate (%)", ylim=(-5, 105), xticks=range(1, 13))
        ax.grid(axis="y", color=grid)
        ax.legend()
    save(fig, "windows.png")


with (out / "summary.csv").open(newline="") as f:
    scan(list(csv.DictReader(f)))
with (out / "baseline.csv").open(newline="") as f:
    baseline(list(csv.DictReader(f)))
feedback()


def capacities(rows):
    fig, ax = plt.subplots(figsize=(9, 4.35), layout="constrained")
    for policy, color, symbol, size, fill in [
        ("LRU", ink, "o", 6, ink), ("Integer", red, "s", 10, "white"),
        ("Fractional", teal, "D", 5, teal)
    ]:
        series = [r for r in rows if r["policy"] == policy]
        x = [int(r["capacity"]) for r in series]
        y = [100 * int(r["hits"]) / int(r["requests"]) for r in series]
        ax.plot(x, y, color=color, marker=symbol, ms=size, markerfacecolor=fill, lw=1.5,
                label="LRU" if policy == "LRU" else policy+" ARC")
    ax.set_xscale("log", base=2)
    ax.set_yscale("log")
    ax.set_xticks(x, [f"{n:,}" for n in x], rotation=27, ha="right")
    y_ticks = [.0001, .001, .01, .1, 1, 10, 100]
    ax.set_yticks(y_ticks, [f"{y:g}" for y in y_ticks])
    ax.set(ylim=(.0001, 100), xlabel="Capacity in pages (log scale)",
           ylabel="Hit rate in percent (log scale)")
    ax.grid(color=grid)
    ax.set_axisbelow(True)
    ax.legend(loc="upper left", frameon=False, fontsize=11)
    save(fig, "s1capacity.png")


def windows_s1(rows):
    cap = 524288
    series = {p: [r for r in rows if r["policy"] == p and int(r["capacity"]) == cap]
              for p in ("Integer", "Fractional")}
    x = list(range(1, len(series["Integer"])+1))
    gain = [int(b["hits"]) - int(a["hits"]) for a,b in zip(*series.values())]
    fig, (top, bottom) = plt.subplots(2, 1, sharex=True, figsize=(7.15, 3.22))
    fig.subplots_adjust(left=.145, bottom=.17, right=.973, top=.94, hspace=.27)
    for ax in (top, bottom):
        ax.set_axisbelow(True)
        ax.grid(axis="y", color=grid)
        ax.axvspan(19.5, 22.5, color="#f8ebda", zorder=0)
        ax.tick_params(labelsize=10.5)
        ax.set_xlim(.5, 40.5)
    top.bar(x, gain, width=.82, color=teal)
    top.axhline(0, color=muted, lw=.7)
    top.set(yticks=[0, 1000, 2000, 3000], ylim=(-100, 3100))
    top.set_ylabel("Extra hits", fontsize=11)
    top.text(24, 2150, f"{sum(gain[19:22]):,} extra hits\nin windows 20–22", va="center",
             fontsize=11, weight="bold", color=teal)
    for policy, color, style in [("Integer", red, "-"), ("Fractional", ink, "--")]:
        bottom.plot(x, [100*float(r["p_end"])/cap for r in series[policy]],
                    color=color, linestyle=style, lw=1.8, label=policy+" ARC")
    bottom.set(xticks=[1,5,10,15,20,25,30,35,40], ylim=(-1, 35), yticks=[0, 15, 30])
    bottom.set_ylabel("p / c (%)", fontsize=11)
    bottom.set_xlabel("Window number", fontsize=11, labelpad=1)
    bottom.legend(loc="upper right", fontsize=10, frameon=False, borderaxespad=.1)
    save(fig, "s1windows.png")


if (out / "s1-summary.csv").exists():
    with (out / "s1-summary.csv").open(newline="") as f:
        capacities(list(csv.DictReader(f)))
    with (out / "s1-windows.csv").open(newline="") as f:
        windows_s1(list(csv.DictReader(f)))
