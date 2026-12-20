"""Figure: leaks found and false alarms per month, by baseline and detector."""

import json
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

COL = {"mnf": "#1f5fbf", "pressure": "#f2c12e", "combined": "#d62728"}
LABEL = {"mnf": "Night inflow", "pressure": "Night pressures", "combined": "Combined"}


def main(path="leak_study/results/summary.json", out="leak_study/results/leak_detection.png"):
    s = json.load(open(path))
    R = s["results"]
    bases = ["frozen"] + [f"rolling-{w}" for w in s["design"]["windows"]]
    dets = ["mnf", "pressure", "combined"]
    x = np.arange(len(bases))
    w = 0.26
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.2))
    for i, d in enumerate(dets):
        rate = [R[f"{b}|{d}"]["detection_rate"] for b in bases]
        lo = [R[f"{b}|{d}"]["detection_ci"][0] for b in bases]
        hi = [R[f"{b}|{d}"]["detection_ci"][1] for b in bases]
        err = [np.subtract(rate, lo), np.subtract(hi, rate)]
        ax[0].bar(
            x + (i - 1) * w, rate, w, color=COL[d], label=LABEL[d], yerr=err, capsize=3, edgecolor="white", linewidth=1
        )
        fa = [R[f"{b}|{d}"]["false_onsets_per_month"] for b in bases]
        ax[1].bar(x + (i - 1) * w, fa, w, color=COL[d], label=LABEL[d], edgecolor="white", linewidth=1)
    n = R["frozen|mnf"]["events"]
    ax[0].set_title(f"New 2019 leaks found within 30 days (n = {n}, 95% CI)")
    ax[0].set_ylim(0, 1)
    ax[0].set_ylabel("Share of leaks")
    ax[1].set_title("False alarms per month")
    for a in ax:
        a.set_xticks(x)
        a.set_xticklabels(["Frozen"] + [f"Refit, {b.split('-')[1]} d" for b in bases[1:]])
        a.spines[["top", "right"]].set_visible(False)
        a.grid(axis="y", alpha=0.3)
    ax[0].legend(frameon=False, fontsize=9)
    fig.tight_layout()
    fig.savefig(out, dpi=160)
    print("saved", out)


if __name__ == "__main__":
    main(*sys.argv[1:])
