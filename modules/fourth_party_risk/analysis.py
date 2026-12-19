"""Fourth-party (subprocessor) risk intelligence.

Only subprocessors the vendor actually disclosed are analysed. Nothing is invented.
"Undisclosed" is flagged only when the vendor record names a cloud provider that is
missing from the register, which is a fact the assessor has entered or loaded.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

CRITICAL_LEVELS = ("Critical", "High")


@dataclass
class FourthPartyFlag:
    kind: str       # undisclosed / critical_dependency / concentration / missing_security_info / incomplete_disclosure
    severity: str
    subject: str
    detail: str


@dataclass
class FourthPartyResult:
    subprocessors: list[dict]
    flags: list[FourthPartyFlag] = field(default_factory=list)


def analyse(vendor_name: str, cloud_provider: str, subprocessors: list[dict]) -> FourthPartyResult:
    result = FourthPartyResult(subprocessors=subprocessors)
    names = {s["name"].strip().lower() for s in subprocessors}

    cp = (cloud_provider or "").strip()
    if cp and cp.lower() not in names and cp.lower() not in {"none", "n/a"}:
        result.flags.append(FourthPartyFlag(
            "undisclosed", "High", cp,
            f"Cloud provider '{cp}' is recorded for {vendor_name} but does not appear in the subprocessor register.",
        ))

    for s in subprocessors:
        if s.get("criticality") in CRITICAL_LEVELS:
            result.flags.append(FourthPartyFlag(
                "critical_dependency", "High", s["name"],
                f"{s['name']} is a {s['criticality'].lower()}-criticality dependency: {s.get('service_provided', '')[:120]}",
            ))
        if not s.get("security_info_provided"):
            result.flags.append(FourthPartyFlag(
                "missing_security_info", "Medium", s["name"],
                f"No security assurance (SOC 2 / ISO / equivalent) is recorded for {s['name']}.",
            ))
        missing = [k for k in ("hosting_country", "criticality") if not s.get(k) or s.get(k) == "Unknown"]
        if missing:
            result.flags.append(FourthPartyFlag(
                "incomplete_disclosure", "Low", s["name"],
                f"{s['name']} has no disclosed {' or '.join(missing).replace('_', ' ')}.",
            ))

    parents = Counter((s.get("parent_vendor") or s["name"]).strip().lower() for s in subprocessors)
    for parent, count in parents.items():
        if count >= 2 and parent:
            result.flags.append(FourthPartyFlag(
                "concentration", "Medium", parent,
                f"{count} subprocessor relationships depend on the same parent organisation ({parent}).",
            ))
    countries = Counter(s.get("hosting_country") for s in subprocessors if s.get("hosting_country"))
    if countries and len(subprocessors) >= 3:
        top, n = countries.most_common(1)[0]
        if n / len(subprocessors) >= 0.6:
            result.flags.append(FourthPartyFlag(
                "concentration", "Low", top,
                f"{n} of {len(subprocessors)} disclosed subprocessors host data in {top}.",
            ))
    return result


def build_dependency_figure(vendor_name: str, subprocessors: list[dict]):
    """Interactive hub-and-spoke dependency map (Plotly)."""
    import plotly.graph_objects as go

    n = len(subprocessors)
    xs, ys, texts, colours, sizes, hovers = [0.0], [0.0], [vendor_name], ["#1F4E79"], [28], [f"{vendor_name} (assessed vendor)"]
    edge_x, edge_y = [], []
    colour_for = {"Critical": "#C0392B", "High": "#E67E22", "Medium": "#2E86C1", "Low": "#27AE60", "Unknown": "#7F8C8D"}
    import math
    for i, s in enumerate(subprocessors):
        angle = 2 * math.pi * i / max(n, 1)
        x, y = 1.0 * math.cos(angle), 1.0 * math.sin(angle)
        xs.append(x)
        ys.append(y)
        texts.append(s["name"])
        colours.append(colour_for.get(s.get("criticality", "Unknown"), "#7F8C8D"))
        sizes.append(18 if s.get("criticality") in CRITICAL_LEVELS else 12)
        hovers.append(f"<b>{s['name']}</b><br>Service: {s.get('service_provided', '')[:90]}<br>"
                      f"Hosting: {s.get('hosting_country') or 'not disclosed'}<br>Criticality: {s.get('criticality', 'Unknown')}")
        edge_x += [0.0, x, None]
        edge_y += [0.0, y, None]

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=edge_x, y=edge_y, mode="lines", line=dict(color="#B0BEC5", width=1.5), hoverinfo="none"))
    fig.add_trace(go.Scatter(x=xs, y=ys, mode="markers+text", text=texts, textposition="top center",
                             marker=dict(size=sizes, color=colours, line=dict(color="white", width=1)),
                             hovertext=hovers, hoverinfo="text"))
    fig.update_layout(showlegend=False, margin=dict(l=10, r=10, t=10, b=10), height=460,
                      xaxis=dict(visible=False), yaxis=dict(visible=False), plot_bgcolor="white")
    return fig
