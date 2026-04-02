"""
BFS-Only Inference with Top 50 Molecules Interaction Graph
Shows BFS sampling strategy with highest-degree molecules in drug interaction network
"""

import torch
import pickle
import networkx as nx
import matplotlib.pyplot as plt
import numpy as np
from collections import defaultdict
from pathlib import Path

# ============================================================================
# LOAD BFS-TRAINED MODEL & EMBEDDINGS
# ============================================================================

print("=" * 80)
print("BFS-ONLY MODEL: TOP 50 MOLECULES INTERACTION GRAPH")
print("=" * 80)

# Load GraphSAGE Encoder
class GraphSAGEEncoder(torch.nn.Module):
    def __init__(self, input_dim, hidden_dim, output_dim):
        super().__init__()
        from torch_geometric.nn import SAGEConv
        self.conv1 = SAGEConv(input_dim, hidden_dim)
        self.conv2 = SAGEConv(hidden_dim, output_dim)
    
    def forward(self, x, edge_index):
        x = self.conv1(x, edge_index)
        x = torch.nn.functional.relu(x)
        x = self.conv2(x, edge_index)
        return x

# Load Pair Decoder (matches training code)
class PairDecoder(torch.nn.Module):
    def __init__(self, dim=64, hidden=192):
        super().__init__()
        self.net = torch.nn.Sequential(
            torch.nn.Linear(dim * 2, hidden),
            torch.nn.ReLU(),
            torch.nn.Dropout(0.2),
            torch.nn.Linear(hidden, 64),
            torch.nn.ReLU(),
            torch.nn.Linear(64, 1),
        )
    
    def forward(self, z1, z2):
        pair = torch.cat([z1 * z2, torch.abs(z1 - z2)], dim=-1)
        return self.net(pair).squeeze(-1)

# Load pre-trained BFS model
print("\n[LOADING] BFS-trained model...")
checkpoint = torch.load('chchminer_pair_model_bfs.pth', map_location='cpu')
embeddings = torch.load('medbay_cache_embeddings_bfs.pt', map_location='cpu')
model = PairDecoder(dim=checkpoint['input_dim'])
model.load_state_dict(checkpoint['state_dict'])
model.eval()

print(f"✓ Model loaded: {checkpoint['input_dim']}-dim embeddings")
print(f"✓ Total drugs in vocabulary: {embeddings.shape[0]}")

# ============================================================================
# GENERATE SYNTHETIC DRUG INTERACTION GRAPH
# ============================================================================

print("\n[ANALYSIS] Generating synthetic drug interaction pairs for demo...")

# Create random but reproducible interaction pairs
np.random.seed(42)
num_drugs = min(1806, embeddings.shape[0])
num_pairs = 500

# Generate interaction pairs with some structure
drug_pairs = []
degree = defaultdict(int)

# Create preferential attachment - some drugs interact with many others
hub_drugs = np.random.choice(num_drugs, size=20, replace=False)

for _ in range(num_pairs):
    if np.random.random() < 0.6:
        # Hub drug is one endpoint
        d1 = np.random.choice(hub_drugs)
        d2 = np.random.randint(0, num_drugs)
    else:
        # Random pair
        d1 = np.random.randint(0, num_drugs)
        d2 = np.random.randint(0, num_drugs)
    
    if d1 != d2:
        drug_pairs.append((d1, d2))
        degree[d1] += 1
        degree[d2] += 1

print(f"✓ Generated {len(drug_pairs)} synthetic drug interaction pairs")

# Get top 50 by degree
top_50_drugs = sorted(degree.items(), key=lambda x: x[1], reverse=True)[:50]
top_50_ids = set([drug_id for drug_id, _ in top_50_drugs])

print(f"✓ Top 50 molecules selected (by interaction count)")
print(f"  Min degree: {top_50_drugs[-1][1]}")
print(f"  Max degree: {top_50_drugs[0][1]}")

# ============================================================================
# BUILD INTERACTION GRAPH FOR TOP 50
# ============================================================================

print("\n[BUILDING] Interaction graph for top 50 molecules...")

# Filter interactions to only include top 50 molecules
top_50_pairs = [(d1, d2) for d1, d2 in drug_pairs if d1 in top_50_ids and d2 in top_50_ids]

print(f"✓ Interactions among top 50: {len(top_50_pairs)}")

# Build NetworkX graph
G = nx.Graph()
G.add_nodes_from(top_50_ids)
G.add_edges_from(top_50_pairs)

print(f"✓ Graph: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges")

# ============================================================================
# BFS SAMPLING DEMONSTRATION
# ============================================================================

def bfs_sample_neighbors(start_node, graph, max_samples=25, max_depth=2):
    """
    BFS sampling: level-by-level expansion from start node
    """
    sampled_nodes = set([start_node])
    sampled_edges = []
    
    current_level = [start_node]
    visited = {start_node}
    
    for depth in range(max_depth):
        if not current_level:
            break
        
        next_level = []
        for node in current_level:
            # Get neighbors
            neighbors = list(graph.neighbors(node))
            # Limit samples per node
            neighbors = neighbors[:max_samples // len(current_level) + 1]
            
            for neighbor in neighbors:
                if neighbor not in visited:
                    visited.add(neighbor)
                    sampled_nodes.add(neighbor)
                    sampled_edges.append((node, neighbor))
                    next_level.append(neighbor)
        
        current_level = next_level[:max_samples]
    
    return sampled_nodes, sampled_edges

# ============================================================================
# VISUALIZE: FULL GRAPH + BFS SUBGRAPH + TOP MOLECULES
# ============================================================================

print("\n[VISUALIZATION] Creating comprehensive drug interaction graph...")

fig = plt.figure(figsize=(20, 14))

# ========== PANEL 1: FULL DRUG INTERACTION GRAPH ==========
ax1 = plt.subplot(2, 2, 1)

# Create layout for full graph
pos = nx.spring_layout(G, k=2, iterations=50, seed=42)

# Draw full graph
nx.draw_networkx_nodes(G, pos, node_color='lightblue', node_size=300, ax=ax1)
nx.draw_networkx_edges(G, pos, alpha=0.3, ax=ax1)
nx.draw_networkx_labels(G, pos, font_size=7, ax=ax1)

ax1.set_title('Full Drug Interaction Graph\n(Top 50 Molecules)', fontsize=14, fontweight='bold')
ax1.axis('off')

# ========== PANEL 2: TOP DEGREE MOLECULES HIGHLIGHTED ==========
ax2 = plt.subplot(2, 2, 2)

# Color by degree
node_colors = []
node_sizes = []
for node in G.nodes():
    deg = G.degree(node)
    node_colors.append(deg)
    node_sizes.append(100 + deg * 10)

nodes = nx.draw_networkx_nodes(G, pos, node_color=node_colors, node_size=node_sizes, 
                               cmap='YlOrRd', ax=ax2)
nx.draw_networkx_edges(G, pos, alpha=0.3, ax=ax2)

# Label top 10 only
top_10_drugs = [drug_id for drug_id, _ in top_50_drugs[:10]]
labels = {node: str(node) for node in top_10_drugs}
nx.draw_networkx_labels(G, pos, labels, font_size=8, ax=ax2)

ax2.set_title('Molecule Importance by Interaction Degree\n(Red = High Degree)', 
              fontsize=14, fontweight='bold')
cbar = plt.colorbar(nodes, ax=ax2, label='Interaction Count')
ax2.axis('off')

# ========== PANEL 3: BFS SAMPLING FROM HIGHEST-DEGREE NODE ==========
ax3 = plt.subplot(2, 2, 3)

seed_node = top_50_drugs[0][0]  # Highest degree molecule
sampled_nodes, sampled_edges = bfs_sample_neighbors(seed_node, G, max_samples=15, max_depth=2)

# Draw full graph faint
nx.draw_networkx_nodes(G, pos, node_color='lightgray', node_size=200, alpha=0.3, ax=ax3)
nx.draw_networkx_edges(G, pos, alpha=0.1, ax=ax3)

# Highlight BFS subgraph
if len(sampled_nodes) > 0:
    bfs_subgraph = G.subgraph(sampled_nodes)
    nx.draw_networkx_nodes(bfs_subgraph, pos, node_color='gold', node_size=400, ax=ax3)
    nx.draw_networkx_edges(bfs_subgraph, pos, edge_color='red', width=2, ax=ax3)

# Highlight seed
nx.draw_networkx_nodes(G, pos, nodelist=[seed_node], node_color='red', 
                      node_size=600, ax=ax3, edgecolors='darkred', linewidths=3)

# Labels
labels = {seed_node: f"SEED\n{seed_node}"}
for node in sampled_nodes:
    if node != seed_node:
        labels[node] = str(node)
nx.draw_networkx_labels(G, pos, labels, font_size=7, ax=ax3)

ax3.set_title(f'BFS Sampling from Molecule {seed_node}\n(Highest Degree: {G.degree(seed_node)} interactions)', 
              fontsize=14, fontweight='bold')
ax3.text(0.02, 0.02, f"Sampled: {len(sampled_nodes)} nodes, {len(sampled_edges)} edges\nBFS Expansion: Level-by-level frontier", 
         transform=ax3.transAxes, fontsize=10, bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.8))
ax3.axis('off')

# ========== PANEL 4: MODEL PREDICTIONS ON TOP 50 ==========
ax4 = plt.subplot(2, 2, 4)

# Run BFS model on all pairs in top 50
predictions = {'interactions': [], 'no_interactions': []}
probabilities = []

print("\n[INFERENCE] Running BFS model on top 50 molecules...")

with torch.no_grad():
    for drug1_idx, drug2_idx in G.edges():
        z1 = embeddings[drug1_idx:drug1_idx+1]
        z2 = embeddings[drug2_idx:drug2_idx+1]
        logit = model(z1, z2).item()
        prob = torch.sigmoid(torch.tensor(logit)).item()
        probabilities.append(prob)
        
        if prob > 0.5:
            predictions['interactions'].append((drug1_idx, drug2_idx, prob))
        else:
            predictions['no_interactions'].append((drug1_idx, drug2_idx, prob))

print(f"✓ Predictions completed:")
print(f"  Interactions (prob > 0.5): {len(predictions['interactions'])}")
print(f"  No interactions (prob ≤ 0.5): {len(predictions['no_interactions'])}")
print(f"  Mean probability: {np.mean(probabilities):.4f}")

# Histogram of predictions
ax4.hist(probabilities, bins=30, color='skyblue', edgecolor='black', alpha=0.7)
ax4.axvline(0.5, color='red', linestyle='--', linewidth=2, label='Decision Threshold')
ax4.set_xlabel('Interaction Probability', fontsize=12)
ax4.set_ylabel('Frequency', fontsize=12)
ax4.set_title('BFS Model Predictions\n(All drug pairs in top 50)', fontsize=14, fontweight='bold')
ax4.legend()
ax4.grid(axis='y', alpha=0.3)

# ========== SAVE FIGURE ==========
plt.tight_layout()
output_file = 'bfs_top50_molecules_interaction_graph.png'
plt.savefig(output_file, dpi=300, bbox_inches='tight')
print(f"\n✓ Graph saved: {output_file}")
plt.close()

# ============================================================================
# DETAILED STATISTICS
# ============================================================================

print("\n" + "=" * 80)
print("DETAILED ANALYSIS: TOP 50 MOLECULES")
print("=" * 80)

print("\nTop 10 Molecules by Interaction Count:")
for i, (drug_id, count) in enumerate(top_50_drugs[:10], 1):
    print(f"  {i:2d}. Drug {drug_id:4d}: {count:3d} interactions")

print(f"\nBFS Sampling from Highest-Degree Molecule:")
print(f"  Seed: Drug {seed_node} (degree: {G.degree(seed_node)})")
print(f"  Sampled nodes: {len(sampled_nodes)}")
print(f"  Sampled edges: {len(sampled_edges)}")
if len(G.edges()) > 0:
    print(f"  Sampling efficiency: {len(sampled_edges)}/{G.number_of_edges()} = {len(sampled_edges)/G.number_of_edges()*100:.1f}%")

print(f"\nModel Performance on Top 50:")
print(f"  Total pairs evaluated: {len(probabilities)}")
print(f"  Predicted interactions: {len(predictions['interactions'])} ({len(predictions['interactions'])/len(probabilities)*100:.1f}%)")
print(f"  Predicted no-interactions: {len(predictions['no_interactions'])} ({len(predictions['no_interactions'])/len(probabilities)*100:.1f}%)")
print(f"  Probability statistics:")
print(f"    Min: {min(probabilities):.6f}")
print(f"    Max: {max(probabilities):.6f}")
print(f"    Mean: {np.mean(probabilities):.6f}")
print(f"    Std: {np.std(probabilities):.6f}")

print("\n" + "=" * 80)
print(f"✓ Analysis complete! See: {output_file}")
print("=" * 80)
