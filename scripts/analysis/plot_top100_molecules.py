"""
Create an interactive molecule interaction graph from the Medbay oracle.

Default behavior: top 25 interacting molecules and save to
molecule_interactions_top25_interactive.html.
"""

from __future__ import annotations

import argparse
import pickle
from collections import Counter
from pathlib import Path

import networkx as nx
from pyvis.network import Network


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate an interactive molecule interaction graph from the Medbay oracle."
    )
    parser.add_argument(
        "--oracle",
        default="data/knowledge/clinical_knowledge_base.pkl",
        help="Path to oracle pickle file (default: data/knowledge/clinical_knowledge_base.pkl)",
    )
    parser.add_argument(
        "--top-n",
        type=int,
        default=25,
        help="Number of top interacting molecules to include (default: 25)",
    )
    parser.add_argument(
        "--extra-isolates",
        type=int,
        default=0,
        help="Extra molecules with no known interactions to include as isolated nodes (default: 0)",
    )
    parser.add_argument(
        "--label-count",
        type=int,
        default=25,
        help="How many molecules to show as text labels (default: 25)",
    )
    parser.add_argument(
        "--output",
        default="molecule_interactions_top25_interactive.html",
        help="Output HTML path (default: molecule_interactions_top25_interactive.html)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for graph layout (default: 42)",
    )
    parser.add_argument(
        "--canvas-height",
        default="980px",
        help="Interactive canvas height (default: 980px)",
    )
    parser.add_argument(
        "--canvas-width",
        default="100%",
        help="Interactive canvas width (default: 100%)",
    )
    parser.add_argument(
        "--spring-length",
        type=int,
        default=300,
        help="Physics spring length to increase node spacing (default: 300)",
    )
    parser.add_argument(
        "--gravity",
        type=int,
        default=-24000,
        help="Physics gravity value for spread (default: -24000)",
    )
    parser.add_argument(
        "--circle-radius",
        type=int,
        default=260,
        help="Radius of fixed circular layout in pixels (default: 260)",
    )
    return parser.parse_args()


def load_oracle_data(oracle_path: Path) -> tuple[dict, dict, dict]:
    with oracle_path.open("rb") as handle:
        data = pickle.load(handle)

    interactions = data.get("interactions", {})
    if not isinstance(interactions, dict):
        raise ValueError("Oracle file does not contain a dictionary under key 'interactions'.")

    brand_map = data.get("brand_map", {})
    dosages = data.get("dosages", {})
    if not isinstance(brand_map, dict):
        brand_map = {}
    if not isinstance(dosages, dict):
        dosages = {}

    return interactions, brand_map, dosages


def normalize_name(value: str) -> str:
    return str(value or "").strip().lower()


def extract_severity(value: object) -> str:
    if isinstance(value, dict):
        for key in ("severity", "level", "risk", "category", "classification", "type"):
            candidate = str(value.get(key) or "").strip().lower()
            if candidate:
                break
        else:
            candidate = "unknown"
    elif isinstance(value, str):
        candidate = value.strip().lower() or "unknown"
    else:
        candidate = "unknown"

    if "major" in candidate:
        return "major"
    if "moderate" in candidate:
        return "moderate"
    if "minor" in candidate:
        return "minor"
    return "unknown"


def pick_isolated_molecules(
    interacting_nodes: set[str],
    brand_map: dict,
    dosages: dict,
    isolate_count: int,
) -> list[str]:
    if isolate_count <= 0:
        return []

    brand_values = {normalize_name(v) for v in brand_map.values() if normalize_name(v)}
    dosage_keys = {normalize_name(k) for k in dosages.keys() if normalize_name(k)}

    candidates = (brand_values & dosage_keys) - interacting_nodes

    def is_reasonable(name: str) -> bool:
        if not (4 <= len(name) <= 40):
            return False
        if any(ch.isdigit() for ch in name):
            return False
        if "/" in name or "," in name:
            return False
        return True

    filtered = [name for name in candidates if is_reasonable(name)]

    def score(name: str) -> tuple[int, int, int, str]:
        words = len(name.split())
        return (words > 3, words, len(name), name)

    filtered.sort(key=score)
    return filtered[:isolate_count]


def build_top_graph(
    interactions: dict,
    brand_map: dict,
    dosages: dict,
    top_n: int,
    extra_isolates: int,
) -> tuple[nx.Graph, Counter, dict, list[str], list[str]]:
    degree = Counter()
    interacting_nodes = set()
    edges = set()
    edge_severity = {}
    severity_rank = {"unknown": 0, "minor": 1, "moderate": 2, "major": 3}

    for pair, interaction_info in interactions.items():
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            continue

        a = normalize_name(pair[0])
        b = normalize_name(pair[1])
        if not a or not b or a == b:
            continue

        interacting_nodes.add(a)
        interacting_nodes.add(b)

        left, right = sorted((a, b))
        degree[left] += 1
        degree[right] += 1
        edges.add((left, right))

        severity = extract_severity(interaction_info)
        current = edge_severity.get((left, right), "unknown")
        if severity_rank[severity] >= severity_rank[current]:
            edge_severity[(left, right)] = severity

    if not degree:
        raise ValueError("No valid molecule interactions found in oracle data.")

    top_nodes = [name for name, _ in degree.most_common(max(1, top_n))]
    top_set = set(top_nodes)
    isolated_nodes = pick_isolated_molecules(
        interacting_nodes=interacting_nodes,
        brand_map=brand_map,
        dosages=dosages,
        isolate_count=extra_isolates,
    )

    graph = nx.Graph()
    graph.add_nodes_from(top_nodes)
    graph.add_nodes_from(isolated_nodes)
    graph.add_edges_from((a, b) for (a, b) in edges if a in top_set and b in top_set)
    top_edge_severity = {
        (a, b): edge_severity.get((a, b), "unknown")
        for (a, b) in edges
        if a in top_set and b in top_set
    }
    return graph, degree, top_edge_severity, top_nodes, isolated_nodes


def save_interactive_graph(
    graph: nx.Graph,
    degree: Counter,
    edge_severity: dict,
    output_path: Path,
    label_count: int,
    top_nodes: list[str],
    isolated_nodes: list[str],
    seed: int,
    canvas_height: str,
    canvas_width: str,
    spring_length: int,
    gravity: int,
    circle_radius: int,
) -> None:
    net = Network(
        height=canvas_height,
        width=canvas_width,
        bgcolor="#ffffff",
        font_color="#1f1f1f",
        directed=False,
        neighborhood_highlight=True,
    )

    net.heading = (
        f"Interactive Molecule Interactions: Top {len(top_nodes)} + {len(isolated_nodes)} Isolated"
        "<br><span style='font-size:14px;color:#444'>"
        "Line colors: Major=Red, Moderate=Orange, Minor=Blue, Unknown=Gray"
        "</span>"
    )

    label_targets = set(
        sorted(graph.nodes(), key=lambda n: degree[n], reverse=True)[: max(0, label_count)]
    )

    # Use a fixed circular layout so the graph stays visually stable without shaking.
    circular_positions = nx.circular_layout(graph, scale=max(10, circle_radius))

    for node in graph.nodes():
        interaction_type = "No interaction (isolated)" if graph.degree(node) == 0 else "Interacting"
        x, y = circular_positions[node]
        node_title = "<br>".join(
            [
                f"Molecule: {node.title()}",
                f"Degree in graph: {graph.degree(node)}",
                f"Global interaction degree: {degree[node]}",
                f"Type: {interaction_type}",
            ]
        )
        net.add_node(
            n_id=node,
            label=node.title() if node in label_targets else "",
            title=node_title,
            size=4.5 + graph.degree(node) * 0.45,
            x=float(x),
            y=float(y),
            color={
                "background": "#f4f4f4",
                "border": "#2f2f2f",
                "highlight": {"background": "#ffffff", "border": "#111111"},
            },
            physics=False,
        )

    edge_color = {
        "major": "#d73027",
        "moderate": "#fdae61",
        "minor": "#4575b4",
        "unknown": "#8f8f8f",
    }
    edge_width = {
        "major": 0.6,
        "moderate": 0.45,
        "minor": 0.35,
        "unknown": 0.25,
    }

    for left, right in graph.edges():
        severity = edge_severity.get(tuple(sorted((left, right))), "unknown")
        net.add_edge(
            left,
            right,
            color=edge_color.get(severity, "#8f8f8f"),
            width=edge_width.get(severity, 0.8),
            title=f"Severity: {severity.title()}",
            smooth={"enabled": True, "type": "dynamic"},
        )

    net.set_options(
        f"""
        var options = {{
            "layout": {{
                "randomSeed": {seed},
                "improvedLayout": false
            }},
            "interaction": {{
                "hover": true,
                "multiselect": true,
                "dragNodes": true,
                "dragView": true,
                "zoomView": true,
                "navigationButtons": true,
                "keyboard": true
            }},
            "physics": {{
                "enabled": false,
                "barnesHut": {{
                    "gravitationalConstant": {gravity},
                    "centralGravity": 0.14,
                    "springLength": {spring_length},
                    "springConstant": 0.02,
                    "damping": 0.2,
                    "avoidOverlap": 0.75
                }},
                "stabilization": {{
                    "enabled": true,
                    "iterations": 1400,
                    "updateInterval": 50
                }}
            }},
            "nodes": {{
                "font": {{
                    "size": 18,
                    "strokeWidth": 1,
                    "strokeColor": "#ffffff"
                }},
                "borderWidth": 0.3
            }},
            "edges": {{
                "inherit": false,
                "opacity": 0.8,
                "smooth": {{
                    "enabled": true,
                    "type": "dynamic"
                }}
            }}
        }}
        """
    )

    net.write_html(str(output_path), notebook=False)


def main() -> None:
    args = parse_args()
    oracle_path = Path(args.oracle)
    output_path = Path(args.output)

    if args.top_n <= 0:
        raise ValueError("--top-n must be greater than 0")
    if args.extra_isolates < 0:
        raise ValueError("--extra-isolates cannot be negative")

    interactions, brand_map, dosages = load_oracle_data(oracle_path)
    graph, degree, edge_severity, top_nodes, isolated_nodes = build_top_graph(
        interactions=interactions,
        brand_map=brand_map,
        dosages=dosages,
        top_n=args.top_n,
        extra_isolates=args.extra_isolates,
    )
    save_interactive_graph(
        graph=graph,
        degree=degree,
        edge_severity=edge_severity,
        output_path=output_path,
        label_count=args.label_count,
        top_nodes=top_nodes,
        isolated_nodes=isolated_nodes,
        seed=args.seed,
        canvas_height=args.canvas_height,
        canvas_width=args.canvas_width,
        spring_length=args.spring_length,
        gravity=args.gravity,
        circle_radius=args.circle_radius,
    )

    print("Done.")
    print(f"Output graph: {output_path.resolve()}")
    print(
        "Nodes: "
        f"{graph.number_of_nodes()} (interacting top={len(top_nodes)}, isolated={len(isolated_nodes)}) "
        f"| Edges: {graph.number_of_edges()}"
    )
    print(f"Top {len(top_nodes)} interacting molecules by global degree:")
    for rank, (name, count) in enumerate(degree.most_common(len(top_nodes)), start=1):
        print(f"  {rank:2d}. {name} ({count})")

    if isolated_nodes:
        print("Included no-interaction molecules:")
        for name in isolated_nodes:
            print(f"  - {name}")


if __name__ == "__main__":
    main()