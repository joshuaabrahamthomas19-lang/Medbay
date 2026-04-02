#!/usr/bin/env python3
"""
Medbay Model Inference Demo
============================
Shows:
1. How the trained GraphSAGE model makes predictions
2. BFS vs DFS neighborhood sampling visualization
3. Drug-drug interaction graph
4. Model decision-making process (embeddings → decoder → probability)
"""

import os
import pickle
import torch
import torch.nn as nn
import torch.nn.functional as F
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
from torch_geometric.nn import SAGEConv


def _first_existing(*paths):
    for path in paths:
        if os.path.exists(path):
            return path
    return paths[0]


# ============================================================================
# 1. LOAD PRE-TRAINED MODEL
# ============================================================================

class GraphSAGEEncoder(nn.Module):
    def __init__(self, in_dim: int, hidden_dim: int = 128, out_dim: int = 64, dropout: float = 0.2):
        super().__init__()
        self.conv1 = SAGEConv(in_dim, hidden_dim)
        self.conv2 = SAGEConv(hidden_dim, out_dim)
        self.dropout = nn.Dropout(dropout)

    def forward(self, x, edge_index):
        h = self.conv1(x, edge_index)
        h = F.relu(h)
        h = self.dropout(h)
        z = self.conv2(h, edge_index)
        return z


class PairDecoder(nn.Module):
    def __init__(self, dim: int = 64, hidden: int = 192):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(dim * 2, hidden),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(hidden, 64),
            nn.ReLU(),
            nn.Linear(64, 1),
        )

    def forward(self, z1, z2):
        pair = torch.cat([z1 * z2, torch.abs(z1 - z2)], dim=-1)
        return self.net(pair).squeeze(-1)


def load_trained_model(model_path, embeddings_path):
    """Load the trained GraphSAGE decoder and pre-computed embeddings."""
    print(f"Loading trained model from {model_path}...")
    
    checkpoint = torch.load(model_path, map_location='cpu', weights_only=False)
    input_dim = int(checkpoint.get('input_dim', 64))
    
    model = PairDecoder(dim=input_dim)
    state_dict = checkpoint.get('state_dict', checkpoint)
    model.load_state_dict(state_dict, strict=False)
    model.eval()
    
    print(f"Loading pre-computed embeddings from {embeddings_path}...")
    embeddings = torch.load(embeddings_path, map_location='cpu', weights_only=False)
    
    print(f"✓ Model loaded: {input_dim}-dim embeddings, Pair Decoder ready")
    print(f"  Total drugs in vocabulary: {embeddings.shape[0]}")
    print(f"  Embedding dimension: {embeddings.shape[1]}")
    
    return model, embeddings, checkpoint


# ============================================================================
# 2. BFS/DFS SAMPLING VISUALIZATION
# ============================================================================

def bfs_sample_neighbors(node, adjacency, fanouts=[25, 10], max_samples=100):
    """BFS sampling: level-by-level expansion."""
    frontier = {node}
    sampled_nodes = {node}
    sampled_edges = set()
    
    for fanout in fanouts:
        if not frontier:
            break
        next_frontier = set()
        for curr in frontier:
            neighbors = list(adjacency.get(curr, []))
            if not neighbors:
                continue
            chosen = neighbors[:min(fanout, len(neighbors))]
            for nbr in chosen:
                sampled_edges.add((curr, nbr))
                sampled_edges.add((nbr, curr))
                sampled_nodes.add(nbr)
                next_frontier.add(nbr)
        frontier = next_frontier
        if len(sampled_nodes) > max_samples:
            break
    
    return sampled_nodes, sampled_edges


def dfs_sample_neighbors(node, adjacency, fanouts=[25, 10], max_samples=100):
    """DFS sampling: depth-first expansion."""
    sampled_nodes = {node}
    sampled_edges = set()
    
    stack = [(node, 0)]
    while stack and len(sampled_nodes) < max_samples:
        curr, depth = stack.pop()
        if depth >= len(fanouts):
            continue
        
        neighbors = list(adjacency.get(curr, []))
        if not neighbors:
            continue
        
        fanout = fanouts[depth]
        chosen = neighbors[:min(fanout, len(neighbors))]
        
        for nbr in chosen:
            sampled_edges.add((curr, nbr))
            sampled_edges.add((nbr, curr))
            sampled_nodes.add(nbr)
            stack.append((nbr, depth + 1))
    
    return sampled_nodes, sampled_edges


# ============================================================================
# 3. INFERENCE AND DECISION VISUALIZATION
# ============================================================================

def infer_interaction(drug1_idx, drug2_idx, model, embeddings):
    """
    Infer drug-drug interaction probability.
    Shows the decision-making process step-by-step.
    """
    print(f"\n{'='*70}")
    print(f"INFERENCE PIPELINE: Drug {drug1_idx} vs Drug {drug2_idx}")
    print(f"{'='*70}")
    
    # Step 1: Extract embeddings
    z1 = embeddings[drug1_idx].unsqueeze(0)
    z2 = embeddings[drug2_idx].unsqueeze(0)
    
    print(f"\n[STEP 1] Extract Node Embeddings")
    print(f"  Drug {drug1_idx} embedding shape: {z1.shape}")
    print(f"  Drug {drug2_idx} embedding shape: {z2.shape}")
    print(f"  Sample values (z1): {z1[0, :5].tolist()}")
    print(f"  Sample values (z2): {z2[0, :5].tolist()}")
    
    # Step 2: Combine embeddings
    print(f"\n[STEP 2] Combine Embeddings (Pair Decoder Input)")
    hadamard = z1 * z2
    absolute_diff = torch.abs(z1 - z2)
    combined = torch.cat([hadamard, absolute_diff], dim=-1)
    print(f"  Hadamard product (element-wise multiply): {hadamard[0, :5].tolist()}")
    print(f"  Absolute difference: {absolute_diff[0, :5].tolist()}")
    print(f"  Combined pair features shape: {combined.shape}")
    
    # Step 3: Pair Decoder forward pass
    print(f"\n[STEP 3] Pair Decoder Forward Pass")
    with torch.no_grad():
        logit = model(z1, z2)
        prob = torch.sigmoid(logit).item()
    
    print(f"  Logit (raw decoder output): {logit.item():.6f}")
    print(f"  Probability (sigmoid(logit)): {prob:.6f}")
    print(f"  Interpretation: {prob*100:.2f}% likelihood of interaction")
    
    # Step 4: Decision
    threshold = 0.5
    decision = "INTERACTION" if prob > threshold else "NO INTERACTION"
    print(f"\n[STEP 4] Decision (threshold={threshold})")
    print(f"  ✓ Predicted: {decision}")
    print(f"  Confidence: {max(prob, 1-prob)*100:.2f}%")
    
    return prob


# ============================================================================
# 4. GRAPH VISUALIZATION
# ============================================================================

def visualize_drug_interaction_graph(drug_pairs, drug_map, sampled_nodes_bfs=None, sampled_nodes_dfs=None):
    """
    Create a visualization showing:
    1. Full drug interaction graph
    2. BFS sampled subgraph
    3. DFS sampled subgraph
    """
    print("\nCreating drug interaction graph visualization...")
    
    # Build graph
    G = nx.Graph()
    for drug1, drug2 in drug_pairs[:50]:  # Limit to first 50 for clarity
        G.add_edge(drug1, drug2)
    
    fig, axes = plt.subplots(1, 3, figsize=(18, 5))
    
    # Full graph
    ax = axes[0]
    pos = nx.spring_layout(G, k=0.5, iterations=50, seed=42)
    nx.draw_networkx_nodes(G, pos, node_color='lightblue', node_size=300, ax=ax)
    nx.draw_networkx_edges(G, pos, alpha=0.3, ax=ax)
    nx.draw_networkx_labels(G, pos, font_size=8, ax=ax)
    ax.set_title('Full Drug Interaction Graph\n(50 interaction pairs)', fontsize=12, fontweight='bold')
    ax.axis('off')
    
    # BFS subgraph
    if sampled_nodes_bfs:
        ax = axes[1]
        G_bfs = G.subgraph(sampled_nodes_bfs).copy()
        pos_bfs = {k: pos[k] for k in sampled_nodes_bfs if k in pos}
        if pos_bfs:
            nx.draw_networkx_nodes(G_bfs, pos_bfs, node_color='lightgreen', node_size=300, ax=ax)
            nx.draw_networkx_edges(G_bfs, pos_bfs, alpha=0.5, ax=ax)
            nx.draw_networkx_labels(G_bfs, pos_bfs, font_size=8, ax=ax)
        ax.set_title(f'BFS Sampled Subgraph\n({len(sampled_nodes_bfs)} nodes)', fontsize=12, fontweight='bold')
        ax.axis('off')
    
    # DFS subgraph
    if sampled_nodes_dfs:
        ax = axes[2]
        G_dfs = G.subgraph(sampled_nodes_dfs).copy()
        pos_dfs = {k: pos[k] for k in sampled_nodes_dfs if k in pos}
        if pos_dfs:
            nx.draw_networkx_nodes(G_dfs, pos_dfs, node_color='lightyellow', node_size=300, ax=ax)
            nx.draw_networkx_edges(G_dfs, pos_dfs, alpha=0.5, ax=ax)
            nx.draw_networkx_labels(G_dfs, pos_dfs, font_size=8, ax=ax)
        ax.set_title(f'DFS Sampled Subgraph\n({len(sampled_nodes_dfs)} nodes)', fontsize=12, fontweight='bold')
        ax.axis('off')
    
    fig.suptitle('Drug-Drug Interaction Graph: Full vs Sampled Neighborhoods', 
                 fontsize=14, fontweight='bold', y=1.00)
    fig.tight_layout()
    out_path = 'demo_drug_interaction_graph.png'
    fig.savefig(out_path, dpi=160, bbox_inches='tight')
    print(f"✓ Saved: {out_path}")
    return out_path


def visualize_inference_decision(probs_bfs, probs_dfs):
    """Show inference probability comparison."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 4))
    
    # Histogram of probabilities
    ax = axes[0]
    ax.hist(probs_bfs, bins=20, alpha=0.6, label='BFS Model', color='green', edgecolor='black')
    ax.hist(probs_dfs, bins=20, alpha=0.6, label='DFS Model', color='orange', edgecolor='black')
    ax.axvline(0.5, color='red', linestyle='--', linewidth=2, label='Decision Threshold')
    ax.set_xlabel('Interaction Probability')
    ax.set_ylabel('Frequency')
    ax.set_title('Probability Distribution Across Drug Pairs')
    ax.legend()
    ax.grid(True, alpha=0.3)
    
    # Decision breakdown
    ax = axes[1]
    bfs_intr = sum(1 for p in probs_bfs if p > 0.5)
    dfs_intr = sum(1 for p in probs_dfs if p > 0.5)
    
    categories = ['Interactions\n(prob > 0.5)', 'No Interactions\n(prob ≤ 0.5)']
    bfs_counts = [bfs_intr, len(probs_bfs) - bfs_intr]
    dfs_counts = [dfs_intr, len(probs_dfs) - dfs_intr]
    
    x = np.arange(len(categories))
    width = 0.35
    ax.bar(x - width/2, bfs_counts, width, label='BFS Model', color='green', alpha=0.7)
    ax.bar(x + width/2, dfs_counts, width, label='DFS Model', color='orange', alpha=0.7)
    ax.set_ylabel('Count')
    ax.set_title('Model Predictions: Interaction vs No Interaction')
    ax.set_xticks(x)
    ax.set_xticklabels(categories)
    ax.legend()
    ax.grid(True, alpha=0.3, axis='y')
    
    fig.suptitle('Model Decision-Making Analysis', fontsize=14, fontweight='bold')
    fig.tight_layout()
    out_path = 'demo_inference_decisions.png'
    fig.savefig(out_path, dpi=160, bbox_inches='tight')
    print(f"✓ Saved: {out_path}")
    return out_path


# ============================================================================
# 5. MAIN DEMO
# ============================================================================

def main():
    print("\n" + "="*70)
    print("MEDBAY MODEL INFERENCE DEMO")
    print("="*70)
    
    # Load oracle to get drug interactions
    print("\nLoading oracle interactions...")
    oracle_path = _first_existing('data/knowledge/clinical_knowledge_base.pkl', 'clinical_knowledge_base.pkl')
    with open(oracle_path, 'rb') as f:
        data = pickle.load(f)
    
    drug_pairs_raw = list(data.get('interactions', {}).keys())
    print(f"Found {len(drug_pairs_raw)} known drug interactions")
    
    # Build drug map
    names = sorted({d.lower() for pair in drug_pairs_raw for d in pair})
    drug_map = {name: i for i, name in enumerate(names)}
    
    # Convert to indices
    drug_pairs = []
    for a, b in drug_pairs_raw[:100]:  # Use first 100 for demo
        i, j = drug_map.get(a.lower()), drug_map.get(b.lower())
        if i is not None and j is not None:
            drug_pairs.append((min(i, j), max(i, j)))
    
    drug_pairs = sorted(set(drug_pairs))
    print(f"Using {len(drug_pairs)} drug pairs for demo")
    
    # Build adjacency for sampling demos
    adjacency = {idx: set() for idx in range(len(drug_map))}
    for i, j in drug_pairs:
        adjacency[i].add(j)
        adjacency[j].add(i)
    
    # Load BFS model
    print("\n" + "-"*70)
    print("LOADING BFS-TRAINED MODEL")
    print("-"*70)
    bfs_model_path = _first_existing('chchminer_pair_model_bfs.pth', 'artifacts/models/chchminer_pair_model.pth')
    bfs_embeddings_path = _first_existing('medbay_cache_embeddings_bfs.pt', 'artifacts/embeddings/medbay_cache_embeddings.pt')
    model_bfs, emb_bfs, ckpt_bfs = load_trained_model(
        bfs_model_path,
        bfs_embeddings_path
    )
    
    # Load DFS model
    print("\n" + "-"*70)
    print("LOADING DFS-TRAINED MODEL")
    print("-"*70)
    dfs_model_path = _first_existing('chchminer_pair_model_dfs.pth', 'artifacts/models/chchminer_pair_model.pth')
    dfs_embeddings_path = _first_existing('medbay_cache_embeddings_dfs.pt', 'artifacts/embeddings/medbay_cache_embeddings.pt')
    model_dfs, emb_dfs, ckpt_dfs = load_trained_model(
        dfs_model_path,
        dfs_embeddings_path
    )
    
    # Demonstrate sampling
    print("\n" + "-"*70)
    print("DEMONSTRATING BFS vs DFS SAMPLING")
    print("-"*70)
    seed_node = 10
    print(f"\nSeed node: {seed_node} (target drug for inference)")
    print(f"Fanouts: [25, 10] (25 neighbors per level, 2 levels)")
    
    sampled_bfs, edges_bfs = bfs_sample_neighbors(seed_node, adjacency)
    sampled_dfs, edges_dfs = dfs_sample_neighbors(seed_node, adjacency)
    
    print(f"\nBFS Results:")
    print(f"  Sampled nodes: {len(sampled_bfs)}")
    print(f"  Sampled edges: {len(edges_bfs)}")
    print(f"  Expansion pattern: 1 -> {min(25, len(adjacency[seed_node]))} -> ~250 (level-by-level)")
    
    print(f"\nDFS Results:")
    print(f"  Sampled nodes: {len(sampled_dfs)}")
    print(f"  Sampled edges: {len(edges_dfs)}")
    print(f"  Expansion pattern: deep first (explores neighborhoods exhaustively)")
    
    # Demonstrate inference
    print("\n" + "-"*70)
    print("DEMONSTRATING MODEL INFERENCE (DECISION-MAKING)")
    print("-"*70)
    
    probs_bfs = []
    probs_dfs = []
    
    num_demo = 5
    for i, (drug1, drug2) in enumerate(drug_pairs[:num_demo]):
        print(f"\n--- Example {i+1}/{num_demo} ---")
        prob_bfs = infer_interaction(drug1, drug2, model_bfs, emb_bfs)
        prob_dfs = infer_interaction(drug1, drug2, model_dfs, emb_dfs)
        
        probs_bfs.append(prob_bfs)
        probs_dfs.append(prob_dfs)
    
    # Full inference across all pairs
    print("\n" + "-"*70)
    print("BATCH INFERENCE ACROSS ALL PAIRS")
    print("-"*70)
    
    for drug1, drug2 in drug_pairs:
        with torch.no_grad():
            z1, z2 = emb_bfs[drug1].unsqueeze(0), emb_bfs[drug2].unsqueeze(0)
            probs_bfs.append(model_bfs(z1, z2).sigmoid().item())
            
            z1, z2 = emb_dfs[drug1].unsqueeze(0), emb_dfs[drug2].unsqueeze(0)
            probs_dfs.append(model_dfs(z1, z2).sigmoid().item())
    
    print(f"BFS probabilities: min={min(probs_bfs):.4f}, max={max(probs_bfs):.4f}, mean={np.mean(probs_bfs):.4f}")
    print(f"DFS probabilities: min={min(probs_dfs):.4f}, max={max(probs_dfs):.4f}, mean={np.mean(probs_dfs):.4f}")
    
    # Generate visualizations
    print("\n" + "-"*70)
    print("GENERATING VISUALIZATIONS")
    print("-"*70)
    
    visualize_drug_interaction_graph(drug_pairs, drug_map, sampled_bfs, sampled_dfs)
    visualize_inference_decision(probs_bfs, probs_dfs)
    
    print("\n" + "="*70)
    print("DEMO COMPLETE")
    print("="*70)
    print("\nGenerated files:")
    print("  1. demo_drug_interaction_graph.png - Shows BFS/DFS sampling on drug graph")
    print("  2. demo_inference_decisions.png - Shows model predictions and confidence")


if __name__ == '__main__':
    main()
