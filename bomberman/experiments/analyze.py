"""Analiza wyników: przedziały ufności Wilsona, wykresy, `summary.json` (ekran wyników w Godocie)
i `tables.md` (tabele do sprawozdania)."""

from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from bomberman.experiments.runner import RESULTS_DIR  # noqa: E402

BOT_ORDER = ["Random", "RandomSafe", "Planner", "Planner (bez czasu)", "Planner (bez fizyki)", "MonteCarlo"]
E3_ORDER = ["pełna", "bez czasu", "bez fizyki"]
COLORS = {"win": "#4caf50", "draw": "#9e9e9e", "loss": "#e57373"}


def wilson(k: float, n: float, z: float = 1.96) -> tuple[float, float, float]:
    """Odsetek k/n z 95% przedziałem ufności Wilsona."""
    if n == 0:
        return 0.0, 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    center = p + z * z / (2 * n)
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return p, max(0.0, (center - margin) / d), min(1.0, (center + margin) / d)


def _ordered(labels) -> list[str]:
    labels = list(labels)
    return sorted(labels, key=lambda b: (BOT_ORDER.index(b) if b in BOT_ORDER else len(BOT_ORDER), b))


def aggregate_matches(df: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Metryki dla grup wierszy (gra, gracz)."""
    rows = []
    for key, g in df.groupby(keys, sort=False):
        key = key if isinstance(key, tuple) else (key,)
        n = len(g)
        wins, draws, losses = (g["result"] == "win").sum(), (g["result"] == "draw").sum(), (g["result"] == "loss").sum()
        win, win_lo, win_hi = wilson(wins, n)
        loss, loss_lo, loss_hi = wilson(losses, n)
        esc, esc_lo, esc_hi = wilson(g["escapable_success"].sum(), g["escapable_episodes"].sum())
        hopeless = g["escape_episodes"].sum() - g["escapable_episodes"].sum()
        hopeless_ok = g["escape_success"].sum() - g["escapable_success"].sum()
        deaths = g["died"].sum()
        rows.append({
            **dict(zip(keys, key)),
            "games": n, "wins": int(wins), "draws": int(draws), "losses": int(losses),
            "win_rate": win, "win_lo": win_lo, "win_hi": win_hi,
            "draw_rate": draws / n, "loss_rate": loss, "loss_lo": loss_lo, "loss_hi": loss_hi,
            "suicides_per_100": 100 * g["suicides"].sum() / max(1, g["ticks"].sum()),
            "suicides_per_game": g["suicides"].mean(),
            "self_kill_rate": g["self_kill"].mean(),
            "escape_rate": esc, "escape_lo": esc_lo, "escape_hi": esc_hi,
            "escapable_episodes": int(g["escapable_episodes"].sum()),
            "hopeless_episodes": int(hopeless), "hopeless_survived": int(hopeless_ok),
            "escape_ticks": g["escape_ticks_sum"].sum() / max(1, g["escape_success"].sum()),
            "decision_ms": g["decision_ms_mean"].mean(), "decision_ms_max": g["decision_ms_max"].max(),
            "ticks": g["ticks"].mean(), "kicks_per_game": g["kicks"].mean(),
            "bombs_per_game": g["bombs_placed"].mean(),
            "deaths": int(deaths), "physics_death_share": g["death_physics"].sum() / deaths if deaths else 0.0,
        })
    return pd.DataFrame(rows)


def aggregate_escape(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (variant, bot), g in df.groupby(["variant", "bot"], sort=False):
        rate, lo, hi = wilson(g["success"].sum(), len(g))
        e = g[g["escapable"] == 1]
        e_rate, e_lo, e_hi = wilson(e["success"].sum(), len(e))
        ok = g[g["success"] == 1]
        rows.append({"variant": variant, "bot": bot, "scenarios": len(g), "success_rate": rate,
                     "success_lo": lo, "success_hi": hi, "escapable": len(e), "escapable_rate": e_rate,
                     "escapable_lo": e_lo, "escapable_hi": e_hi,
                     "hopeless": len(g) - len(e), "hopeless_survived": int(g[g["escapable"] == 0]["success"].sum()),
                     "ticks_to_safety": ok["ticks"].mean() if len(ok) else 0.0})
    return pd.DataFrame(rows)


# --- wykresy ---

def _chart(cid: str, title: str, ylabel: str, labels: list[str], series: list[dict[str, Any]],
           percent: bool = True) -> dict[str, Any]:
    return {"id": cid, "title": title, "ylabel": ylabel, "labels": labels, "series": series, "percent": percent}


def _series(name: str, values, lo=None, hi=None) -> dict[str, Any]:
    s = {"name": name, "values": [round(float(v), 4) for v in values]}
    if lo is not None:
        s["ci_low"] = [round(float(v), 4) for v in lo]
        s["ci_high"] = [round(float(v), 4) for v in hi]
    return s


def _plot_grouped(chart: dict[str, Any], path: Path) -> None:
    labels, series = chart["labels"], chart["series"]
    fig, ax = plt.subplots(figsize=(max(6.0, 1.3 * len(labels) + 2), 4.2))
    width = 0.8 / len(series)
    scale = 100 if chart["percent"] else 1
    for i, s in enumerate(series):
        xs = [j + (i - (len(series) - 1) / 2) * width for j in range(len(labels))]
        vals = [v * scale for v in s["values"]]
        err = None
        if "ci_low" in s:
            err = [[(v - lo) * scale for v, lo in zip(s["values"], s["ci_low"])],
                   [(hi - v) * scale for v, hi in zip(s["values"], s["ci_high"])]]
        ax.bar(xs, vals, width, yerr=err, capsize=3, label=s["name"])
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels, rotation=15 if len(labels) > 4 else 0, ha="right" if len(labels) > 4 else "center")
    ax.set_ylabel(chart["ylabel"])
    ax.set_title(chart["title"])
    if chart["percent"]:
        ax.set_ylim(0, 118 if len(series) > 1 else 105)
    if len(series) > 1:
        ax.legend(loc="upper center", ncol=len(series), fontsize=9, framealpha=0.95)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def _plot_matchups(agg: pd.DataFrame, title: str, path: Path) -> dict[str, Any]:
    """Wygrane / remisy / porażki pierwszego bota z pary, para po parze (słupki skumulowane)."""
    pairs = []
    for matchup, g in agg.groupby("matchup", sort=False):
        first = matchup.split(" vs ")[0]
        r = g[g["bot"] == first].iloc[0]
        pairs.append((matchup, r["win_rate"], r["draw_rate"], r["loss_rate"]))
    fig, ax = plt.subplots(figsize=(8, 0.6 * len(pairs) + 1.5))
    for i, (label, w, d, l) in enumerate(pairs):
        ax.barh(i, w * 100, color=COLORS["win"])
        ax.barh(i, d * 100, left=w * 100, color=COLORS["draw"])
        ax.barh(i, l * 100, left=(w + d) * 100, color=COLORS["loss"])
    ax.set_yticks(range(len(pairs)))
    ax.set_yticklabels([p[0] for p in pairs])
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("% gier (zielony: wygrywa pierwszy bot, szary: remis, czerwony: wygrywa drugi)")
    ax.set_title(title)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return _chart(path.stem, title, "% gier", [p[0] for p in pairs],
                  [_series("wygrana pierwszego", [p[1] for p in pairs]), _series("remis", [p[2] for p in pairs]),
                   _series("wygrana drugiego", [p[3] for p in pairs])])


def _sort_kd(agg: pd.DataFrame) -> pd.DataFrame:
    """Warianty E4 w kolejności liczbowej (K, potem D), a nie alfabetycznej."""
    agg = agg.copy()
    agg["K"] = agg["variant"].str.extract(r"K=(\d+)", expand=False).astype(int)
    agg["D"] = agg["variant"].str.extract(r"D=(\d+)", expand=False).astype(int)
    return agg.sort_values(["K", "D"]).reset_index(drop=True)


def _plot_e4(agg: pd.DataFrame, path: Path) -> list[dict[str, Any]]:
    fig, axes = plt.subplots(1, 3, figsize=(13, 4))
    for d, g in agg.sort_values("K").groupby("D"):
        axes[0].plot(g["K"], g["loss_rate"] * 100, marker="o", label=f"D={d}")
        axes[1].plot(g["K"], g["suicides_per_100"], marker="o", label=f"D={d}")
        axes[2].plot(g["K"], g["decision_ms"], marker="o", label=f"D={d}")
    titles = ["Porażki Monte Carlo [%]", "Ruchy samobójcze na 100 ticków", "Czas decyzji [ms]"]
    for ax, t in zip(axes, titles):
        ax.set_xscale("log")
        ax.set_xticks([10, 30, 100])
        ax.set_xticklabels(["10", "30", "100"])
        ax.set_xlabel("liczba symulacji K")
        ax.set_title(t)
        ax.grid(alpha=0.3)
        ax.legend()
    axes[2].set_yscale("log")
    fig.suptitle("E4: Monte Carlo przeciw Plannerowi, kompromis jakość / czas")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
    labels = list(agg["variant"])
    return [
        _chart("E4_outcomes", "E4: wyniki Monte Carlo przeciw Plannerowi", "% gier", labels,
               [_series("wygrane MC", agg["win_rate"], agg["win_lo"], agg["win_hi"]),
                _series("porażki MC", agg["loss_rate"], agg["loss_lo"], agg["loss_hi"])]),
        _chart("E4_time", "E4: czas decyzji Monte Carlo", "ms", labels,
               [_series("czas decyzji [ms]", agg["decision_ms"])], percent=False),
    ]


# --- główna funkcja ---

def analyze(results_dir: Path = RESULTS_DIR) -> dict[str, Any]:
    plots = results_dir / "plots"
    plots.mkdir(parents=True, exist_ok=True)
    charts: list[dict[str, Any]] = []
    tables: dict[str, list[dict[str, Any]]] = {}
    md: list[str] = ["# Wyniki eksperymentów", ""]

    def load(name: str) -> pd.DataFrame | None:
        path = results_dir / f"{name}.csv"
        return pd.read_csv(path) if path.exists() else None

    per_bot = []
    for name, title in (("E1", "E1: bez fizyki"), ("E2", "E2: z fizyką")):
        df = load(name)
        if df is None:
            continue
        pairs = aggregate_matches(df, ["matchup", "bot"])
        charts.append(_plot_matchups(pairs, f"{title}, wyniki par", plots / f"{name}_matchups.png"))
        bots = aggregate_matches(df, ["bot"])
        bots["experiment"] = name
        per_bot.append(bots)
        tables[f"{name}_pairs"] = _records(pairs)
        tables[f"{name}_bots"] = _records(bots)
        md += _md_table(f"{title}: wyniki par (z perspektywy pierwszego bota w nazwie pary)",
                        pairs[pairs.apply(lambda r: r["matchup"].startswith(r["bot"] + " vs"), axis=1)],
                        ["matchup", "games", "win_rate", "draw_rate", "loss_rate"])
        md += _md_table(f"{title}: metryki botów (wszystkie gry)", bots,
                        ["bot", "games", "win_rate", "win_lo", "win_hi", "suicides_per_100", "self_kill_rate",
                         "escape_rate", "escape_ticks", "decision_ms", "kicks_per_game", "physics_death_share"])

    if per_bot:
        both = pd.concat(per_bot)
        labels = _ordered(both["bot"].unique())
        for metric, cid, title, ylabel, ci in (
            ("win_rate", "E1_E2_winrate", "Odsetek zwycięstw (95% CI), wszystkie pary", "% gier", ("win_lo", "win_hi")),
            ("escape_rate", "E1_E2_escape", "Skuteczność ucieczki z sytuacji, z których dało się uciec",
             "% epizodów", ("escape_lo", "escape_hi")),
            ("suicides_per_100", "E1_E2_suicides", "Ruchy samobójcze na 100 ticków", "liczba", None),
        ):
            series = []
            for exp, g in both.groupby("experiment"):
                g = g.set_index("bot").reindex(labels).fillna(0)
                series.append(_series("bez fizyki" if exp == "E1" else "z fizyką", g[metric],
                                      g[ci[0]] if ci else None, g[ci[1]] if ci else None))
            chart = _chart(cid, title, ylabel, labels, series, percent=metric != "suicides_per_100")
            _plot_grouped(chart, plots / f"{cid}.png")
            charts.append(chart)

    df = load("E3")
    if df is not None:
        agg = aggregate_matches(df[~df["bot"].str.startswith("MonteCarlo")], ["variant"])
        agg = agg.sort_values("variant", key=lambda s: s.map(
            lambda v: E3_ORDER.index(v) if v in E3_ORDER else len(E3_ORDER))).reset_index(drop=True)
        labels = list(agg["variant"])
        chart = _chart("E3_variants", "E3: wersje predykcji Plannera przeciw Monte Carlo (z fizyką)", "% gier",
                       labels, [_series("wygrane", agg["win_rate"], agg["win_lo"], agg["win_hi"]),
                                _series("porażki", agg["loss_rate"], agg["loss_lo"], agg["loss_hi"]),
                                _series("ucieczki udane", agg["escape_rate"], agg["escape_lo"], agg["escape_hi"])])
        _plot_grouped(chart, plots / "E3_variants.png")
        charts.append(chart)
        tables["E3"] = _records(agg)
        md += _md_table("E3: Planner (różne predykcje) przeciw Monte Carlo, fizyka włączona", agg,
                        ["variant", "games", "win_rate", "draw_rate", "loss_rate", "suicides_per_100",
                         "self_kill_rate", "escape_rate", "physics_death_share", "decision_ms"])

    df = load("E4")
    if df is not None:
        agg = _sort_kd(aggregate_matches(df[df["bot"].str.startswith("MC")], ["variant"]))
        charts += _plot_e4(agg, plots / "E4_grid.png")
        tables["E4"] = _records(agg)
        md += _md_table("E4: Monte Carlo (K, D) przeciw Plannerowi, bez fizyki", agg,
                        ["variant", "games", "win_rate", "draw_rate", "loss_rate", "suicides_per_100",
                         "escape_rate", "decision_ms", "decision_ms_max"])

    df = load("E5")
    if df is not None:
        agg = aggregate_escape(df)
        labels = _ordered(agg["bot"].unique())
        for metric, cid, title in (("success_rate", "E5_all", "E5: przeżyte sytuacje zagrożenia (wszystkie)"),
                                   ("escapable_rate", "E5_escapable", "E5: przeżyte sytuacje, z których dało się uciec")):
            series = []
            prefix = metric.split("_")[0]
            for variant, g in agg.groupby("variant", sort=False):
                g = g.set_index("bot").reindex(labels).fillna(0)
                series.append(_series(variant, g[metric], g[f"{prefix}_lo"], g[f"{prefix}_hi"]))
            chart = _chart(cid, title, "% sytuacji", labels, series)
            _plot_grouped(chart, plots / f"{cid}.png")
            charts.append(chart)
        tables["E5"] = _records(agg)
        md += _md_table("E5: ucieczka z 500 losowych sytuacji zagrożenia", agg,
                        ["variant", "bot", "scenarios", "success_rate", "escapable", "escapable_rate",
                         "hopeless", "hopeless_survived", "ticks_to_safety"])

    meta = {}
    for path in sorted(results_dir.glob("E*.meta.json")):
        with open(path, encoding="utf-8") as f:
            m = json.load(f)
        meta[path.name.split(".")[0]] = {"title": m["config"].get("title", ""), "seconds": m["seconds"],
                                         "tasks": m["tasks"], "workers": m["workers"], "scale": m["scale"]}
    summary = {"generated": time.strftime("%Y-%m-%d %H:%M"), "experiments": meta, "charts": charts,
               "tables": tables}
    with open(results_dir / "summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
    with open(results_dir / "tables.md", "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")
    print(f"Analiza: {len(charts)} wykresów w {plots}, podsumowanie w {results_dir / 'summary.json'}")
    return summary


def _records(df: pd.DataFrame) -> list[dict[str, Any]]:
    out = []
    for rec in df.to_dict("records"):
        out.append({k: (round(v, 4) if isinstance(v, float) else (int(v) if hasattr(v, "item") else v))
                    for k, v in rec.items()})
    return out


PERCENT_COLUMNS = {"win_rate", "win_lo", "win_hi", "draw_rate", "loss_rate", "self_kill_rate", "escape_rate",
                   "physics_death_share", "success_rate", "escapable_rate"}
HEADERS = {
    "matchup": "para", "bot": "bot", "variant": "wariant", "games": "gry", "win_rate": "wygrane",
    "win_lo": "CI od", "win_hi": "CI do", "draw_rate": "remisy", "loss_rate": "porażki",
    "suicides_per_100": "samobójcze/100 t.", "self_kill_rate": "śmierć od własnej bomby",
    "escape_rate": "udane ucieczki", "escape_ticks": "ticki do bezp. pola", "decision_ms": "decyzja [ms]",
    "decision_ms_max": "max decyzja [ms]", "kicks_per_game": "kopnięcia/grę",
    "physics_death_share": "śmierci z fizyką", "scenarios": "sytuacje", "success_rate": "przeżyte",
    "escapable": "do uniknięcia", "escapable_rate": "przeżyte (do uniknięcia)", "hopeless": "bez wyjścia",
    "hopeless_survived": "przeżyte bez wyjścia", "ticks_to_safety": "ticki do bezp. pola",
}


def _md_table(title: str, df: pd.DataFrame, columns: list[str]) -> list[str]:
    lines = [f"## {title}", "", "| " + " | ".join(HEADERS.get(c, c) for c in columns) + " |",
             "|" + "---|" * len(columns)]
    for rec in df.to_dict("records"):
        cells = []
        for c in columns:
            v = rec[c]
            if c in PERCENT_COLUMNS:
                cells.append(f"{100 * v:.1f}%")
            elif isinstance(v, float):
                cells.append(f"{v:.2f}")
            else:
                cells.append(str(v))
        lines.append("| " + " | ".join(cells) + " |")
    return lines + [""]
