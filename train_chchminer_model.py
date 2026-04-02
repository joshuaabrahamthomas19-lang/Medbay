import argparse
import csv
import gzip
import hashlib
import importlib
import json
import os
import pickle
import random
import re
import shutil
import xml.etree.ElementTree as ET
from datetime import UTC, datetime

import torch
import torch.nn as nn
import torch.nn.functional as F
from torch_geometric.nn import SAGEConv


ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_RAW_DIR = os.path.join('data', 'raw')
DATA_KNOWLEDGE_DIR = os.path.join('data', 'knowledge')
ARTIFACT_MODELS_DIR = os.path.join('artifacts', 'models')
ARTIFACT_EMBEDDINGS_DIR = os.path.join('artifacts', 'embeddings')
ARTIFACT_BRIDGES_DIR = os.path.join('artifacts', 'bridges')


def _ensure_parent_dir(path: str):
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)


# End-to-end trainer for Medbay DDI link prediction.
# It learns drug embeddings from graph structure and then scores drug pairs.

class GraphSAGEEncoder(nn.Module):
    def __init__(self, in_dim: int, hidden_dim: int = 128, out_dim: int = 64, dropout: float = 0.2):
        super().__init__()
        self.conv1 = SAGEConv(in_dim, hidden_dim)
        self.conv2 = SAGEConv(hidden_dim, out_dim)
        self.dropout = nn.Dropout(dropout)

    def forward(self, x, edge_index):
        # Two rounds of neighborhood aggregation create context-aware node embeddings.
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
        # Pair features: elementwise interaction + absolute distance signal.
        pair = torch.cat([z1 * z2, torch.abs(z1 - z2)], dim=-1)
        return self.net(pair).squeeze(-1)


class DDILinkPredictor(nn.Module):
    def __init__(
        self,
        in_dim: int,
        hidden_dim: int = 128,
        out_dim: int = 64,
        dropout: float = 0.2,
        decoder_hidden: int = 192,
    ):
        super().__init__()
        self.encoder = GraphSAGEEncoder(in_dim=in_dim, hidden_dim=hidden_dim, out_dim=out_dim, dropout=dropout)
        self.decoder = PairDecoder(dim=out_dim, hidden=decoder_hidden)

    def forward(self, x, edge_index, edge_label_index):
        z = self.encoder(x, edge_index)
        z1 = z[edge_label_index[0]]
        z2 = z[edge_label_index[1]]
        return self.decoder(z1, z2)


def normalize_name(value: str) -> str:
    text = (value or '').strip().lower()
    text = re.sub(r'\(.*?\)', ' ', text)
    text = re.sub(r'[^a-z0-9\s\-]', ' ', text)
    return re.sub(r'\s+', ' ', text).strip()


def parse_drugbank_reference(xml_path: str):
    if not os.path.exists(xml_path):
        return {}, {}
    id_to_name = {}
    name_to_smiles = {}

    # Stream parse keeps memory stable even for very large DrugBank XML dumps.
    for _, elem in ET.iterparse(xml_path, events=("end",)):
        if elem.tag.rsplit('}', 1)[-1] != 'drug':
            continue
        primary_id, name, smiles = None, None, None
        for child in list(elem):
            tag = child.tag.rsplit('}', 1)[-1]
            if tag == 'drugbank-id' and child.attrib.get('primary') == 'true' and child.text:
                primary_id = child.text.strip()
            elif tag == 'name' and child.text:
                name = child.text.strip()
            elif tag == 'calculated-properties':
                for prop in list(child):
                    prop_tag = prop.tag.rsplit('}', 1)[-1]
                    if prop_tag != 'property':
                        continue
                    kind_text, value_text = '', ''
                    for prop_child in list(prop):
                        p_tag = prop_child.tag.rsplit('}', 1)[-1]
                        if p_tag == 'kind' and prop_child.text:
                            kind_text = prop_child.text.strip().lower()
                        elif p_tag == 'value' and prop_child.text:
                            value_text = prop_child.text.strip()
                    if kind_text == 'smiles' and value_text:
                        smiles = value_text
                        break
        if primary_id and name:
            normalized_name = normalize_name(name)
            id_to_name[primary_id.upper()] = normalized_name
            if smiles:
                name_to_smiles[normalized_name] = smiles
        elem.clear()
    return id_to_name, name_to_smiles


def resolve_token(token: str, id_to_name):
    raw = (token or '').strip()
    if not raw:
        return ''
    upper = raw.upper()
    if re.fullmatch(r'DB\d{5}', upper):
        return id_to_name.get(upper, '')
    return normalize_name(raw)


def load_chchminer_pairs(tsv_path: str, id_to_name):
    opener = gzip.open if str(tsv_path).lower().endswith('.gz') else open
    pairs = set()

    # Load all rows once so we can safely detect/skip header lines.
    with opener(tsv_path, 'rt', encoding='utf-8', newline='') as handle:
        reader = csv.reader(handle, delimiter='\t')
        rows = list(reader)
    if not rows:
        return pairs

    start = 1 if {'drug1', 'drug2'} & {str(x).strip().lower() for x in rows[0]} else 0
    for row in rows[start:]:
        if len(row) < 2:
            continue
        a, b = resolve_token(row[0], id_to_name), resolve_token(row[1], id_to_name)
        if a and b and a != b:
            pairs.add(tuple(sorted((a, b))))
    return pairs


def export_bridge_map(tsv_path: str, id_to_name, drug_map, output_csv: str):
    opener = gzip.open if str(tsv_path).lower().endswith('.gz') else open
    token_set = set()

    with opener(tsv_path, 'rt', encoding='utf-8', newline='') as handle:
        reader = csv.reader(handle, delimiter='\t')
        rows = list(reader)

    if rows:
        start = 1 if {'drug1', 'drug2'} & {str(x).strip().lower() for x in rows[0]} else 0
        for row in rows[start:]:
            if len(row) < 2:
                continue
            token_set.add((row[0] or '').strip())
            token_set.add((row[1] or '').strip())

    records = []
    in_vocab_count = 0
    id_count = 0

    # This bridge file helps backend name canonicalization and debugging coverage gaps.
    for token in sorted(token_set):
        if not token:
            continue
        normalized = normalize_name(token)
        resolved = resolve_token(token, id_to_name)
        token_upper = token.upper()
        token_type = 'drugbank_id' if re.fullmatch(r'DB\d{5}', token_upper) else 'name'
        if token_type == 'drugbank_id':
            id_count += 1

        in_vocab = bool(resolved and resolved in drug_map)
        if in_vocab:
            in_vocab_count += 1

        records.append(
            {
                'source_token': token,
                'token_type': token_type,
                'normalized_token': normalized,
                'resolved_name': resolved,
                'in_medbay_vocab': 'yes' if in_vocab else 'no',
            }
        )

    _ensure_parent_dir(output_csv)
    with open(output_csv, 'w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=['source_token', 'token_type', 'normalized_token', 'resolved_name', 'in_medbay_vocab']
        )
        writer.writeheader()
        writer.writerows(records)

    print(
        f'Bridge map saved: {output_csv} | tokens={len(records)} | '
        f'in_vocab={in_vocab_count} | drugbank_ids={id_count}'
    )


def build_drug_map(oracle_path: str):
    with open(oracle_path, 'rb') as handle:
        data = pickle.load(handle)
    names = sorted({d.lower() for pair in data.get('interactions', {}).keys() for d in pair})
    return {name: i for i, name in enumerate(names)}


def build_adjacency_list(num_nodes, edge_ids):
    adjacency = {idx: set() for idx in range(num_nodes)}
    for i, j in edge_ids:
        if i == j:
            continue
        adjacency[i].add(j)
        adjacency[j].add(i)
    return adjacency


def build_row_normalized_sparse(num_nodes, edge_ids):
    undirected = set()
    for i, j in edge_ids:
        if i == j:
            continue
        undirected.add((i, j))
        undirected.add((j, i))

    neigh_map = {node: [] for node in range(num_nodes)}
    for a, b in undirected:
        neigh_map[a].append(b)

    rows, cols = [], []
    for node in range(num_nodes):
        neighbors = neigh_map.get(node, [])
        if not neighbors:
            rows.append(node)
            cols.append(node)
            continue
        for nbr in neighbors:
            rows.append(node)
            cols.append(nbr)

    rows_t = torch.tensor(rows, dtype=torch.long)
    cols_t = torch.tensor(cols, dtype=torch.long)
    deg = torch.bincount(rows_t, minlength=num_nodes).float().clamp(min=1.0)
    vals = 1.0 / deg[rows_t]
    return torch.sparse_coo_tensor(torch.stack([rows_t, cols_t]), vals, (num_nodes, num_nodes)).coalesce()


def bfs_sample_subgraph(seed_nodes, adjacency, fanouts, rng):
    # Breadth-first expansion around current training pairs.
    frontier = set(seed_nodes)
    sampled_nodes = set(seed_nodes)
    sampled_edges = set()

    for fanout in fanouts:
        if not frontier:
            break
        next_frontier = set()
        for node in frontier:
            neighbors = list(adjacency.get(node, []))
            if not neighbors:
                continue
            if fanout and fanout > 0 and len(neighbors) > fanout:
                chosen = rng.sample(neighbors, fanout)
            else:
                chosen = neighbors
            for nbr in chosen:
                sampled_edges.add((node, nbr))
                sampled_edges.add((nbr, node))
                sampled_nodes.add(nbr)
                next_frontier.add(nbr)
        frontier = next_frontier

    if not sampled_edges:
        for node in sampled_nodes:
            sampled_edges.add((node, node))

    ordered_nodes = sorted(sampled_nodes)
    local_map = {g: i for i, g in enumerate(ordered_nodes)}
    local_edges = {(local_map[a], local_map[b]) for a, b in sampled_edges if a in local_map and b in local_map}
    return ordered_nodes, local_map, local_edges


def dfs_sample_subgraph(seed_nodes, adjacency, fanouts, rng):
    # Depth-first expansion is sometimes faster but can bias local exploration.
    sampled_nodes = set(seed_nodes)
    sampled_edges = set()

    for seed in seed_nodes:
        stack = [(seed, 0)]
        while stack:
            node, depth = stack.pop()
            if depth >= len(fanouts):
                continue

            neighbors = list(adjacency.get(node, []))
            if not neighbors:
                continue

            fanout = fanouts[depth]
            if fanout and fanout > 0 and len(neighbors) > fanout:
                chosen = rng.sample(neighbors, fanout)
            else:
                chosen = neighbors

            for nbr in chosen:
                sampled_edges.add((node, nbr))
                sampled_edges.add((nbr, node))
                sampled_nodes.add(nbr)
                stack.append((nbr, depth + 1))

    if not sampled_edges:
        for node in sampled_nodes:
            sampled_edges.add((node, node))

    ordered_nodes = sorted(sampled_nodes)
    local_map = {g: i for i, g in enumerate(ordered_nodes)}
    local_edges = {(local_map[a], local_map[b]) for a, b in sampled_edges if a in local_map and b in local_map}
    return ordered_nodes, local_map, local_edges


def build_local_row_normalized_sparse(num_nodes, local_edges):
    if not local_edges:
        local_edges = {(i, i) for i in range(num_nodes)}

    rows_t = torch.tensor([a for a, _ in local_edges], dtype=torch.long)
    cols_t = torch.tensor([b for _, b in local_edges], dtype=torch.long)
    deg = torch.bincount(rows_t, minlength=num_nodes).float().clamp(min=1.0)
    vals = 1.0 / deg[rows_t]
    return torch.sparse_coo_tensor(torch.stack([rows_t, cols_t]), vals, (num_nodes, num_nodes)).coalesce()


def build_local_edge_index(num_nodes, local_edges):
    if not local_edges:
        local_edges = {(i, i) for i in range(num_nodes)}
    rows = [a for a, _ in local_edges]
    cols = [b for _, b in local_edges]
    return torch.tensor([rows, cols], dtype=torch.long)


def sample_random_negatives(nodes, positive_set, n_samples, rng, blocked=None):
    node_list = list(nodes)
    blocked_set = set(blocked or [])
    negatives = set()
    attempts, max_attempts = 0, max(2000, n_samples * 40)
    while len(negatives) < n_samples and attempts < max_attempts and len(node_list) >= 2:
        i, j = rng.sample(node_list, 2)
        pair = (i, j) if i < j else (j, i)
        if pair in positive_set or pair in blocked_set or pair in negatives:
            attempts += 1
            continue
        negatives.add(pair)
        attempts += 1
    return list(negatives)


def sample_hard_negatives(nodes, adjacency, positive_set, n_samples, rng, blocked=None):
    blocked_set = set(blocked or [])
    candidates = [node for node in nodes if adjacency.get(node)]
    negatives = set()

    # Hard negatives: 2-hop candidates that look plausible but are not known positives.
    attempts, max_attempts = 0, max(4000, n_samples * 100)
    while len(negatives) < n_samples and attempts < max_attempts and candidates:
        src = rng.choice(candidates)
        hop1 = list(adjacency.get(src, []))
        if not hop1:
            attempts += 1
            continue

        via = rng.choice(hop1)
        hop2 = adjacency.get(via, set()) - adjacency.get(src, set()) - {src}
        if not hop2:
            attempts += 1
            continue

        dst = rng.choice(tuple(hop2))
        pair = (src, dst) if src < dst else (dst, src)

        if pair in positive_set or pair in blocked_set or pair in negatives:
            attempts += 1
            continue

        negatives.add(pair)
        attempts += 1

    return list(negatives)


def sample_negatives(nodes, positive_set, adjacency, n_samples, rng, hard_ratio=0.0):
    n_samples = int(max(0, n_samples))
    if n_samples == 0:
        return []

    ratio = float(max(0.0, min(1.0, hard_ratio)))
    hard_target = int(round(n_samples * ratio))

    # Mix hard negatives with random negatives for stable but challenging training.
    hard = sample_hard_negatives(
        nodes=nodes,
        adjacency=adjacency,
        positive_set=positive_set,
        n_samples=hard_target,
        rng=rng,
        blocked=None,
    )

    random_target = max(0, n_samples - len(hard))
    random_negs = sample_random_negatives(
        nodes=nodes,
        positive_set=positive_set,
        n_samples=random_target,
        rng=rng,
        blocked=hard,
    )

    combined = hard + random_negs
    if len(combined) < n_samples:
        backfill = sample_random_negatives(
            nodes=nodes,
            positive_set=positive_set,
            n_samples=n_samples - len(combined),
            rng=rng,
            blocked=combined,
        )
        combined.extend(backfill)

    return combined[:n_samples]


def to_tensors(pos_pairs, neg_pairs):
    pairs = pos_pairs + neg_pairs
    labels = [1.0] * len(pos_pairs) + [0.0] * len(neg_pairs)
    a = torch.tensor([p[0] for p in pairs], dtype=torch.long)
    b = torch.tensor([p[1] for p in pairs], dtype=torch.long)
    y = torch.tensor(labels, dtype=torch.float32)
    return a, b, y


def _hashed_name_fingerprint(name: str, dim: int = 1024):
    # Deterministic fallback fingerprint when RDKit or SMILES is unavailable.
    vec = torch.zeros(dim, dtype=torch.float32)
    cleaned = normalize_name(name).replace(' ', '')
    grams = {cleaned[i:i + k] for k in (2, 3, 4) for i in range(max(0, len(cleaned) - k + 1))}
    if not grams:
        grams = {cleaned or 'drug'}

    for gram in grams:
        digest = hashlib.sha256(gram.encode('utf-8')).hexdigest()
        idx = int(digest[:8], 16) % dim
        vec[idx] = 1.0
    return vec


def build_feature_matrix(drug_map, name_to_smiles, fingerprint_dim=1024):
    names_by_idx = [None] * len(drug_map)
    for name, idx in drug_map.items():
        names_by_idx[idx] = name

    rdkit_available = False
    chem_module = None
    all_chem_module = None

    # Prefer chemistry-aware Morgan fingerprints when RDKit is installed.
    try:
        chem_module = importlib.import_module('rdkit.Chem')
        all_chem_module = importlib.import_module('rdkit.Chem.AllChem')
        rdkit_available = True
    except Exception:
        rdkit_available = False

    features = []
    rdkit_count = 0
    fallback_count = 0

    for drug_name in names_by_idx:
        smiles = name_to_smiles.get(drug_name)
        fp_tensor = None

        if rdkit_available and smiles:
            try:
                mol = chem_module.MolFromSmiles(smiles)
                if mol is not None:
                    bit_vect = all_chem_module.GetMorganFingerprintAsBitVect(mol, radius=2, nBits=fingerprint_dim)
                    fp_tensor = torch.tensor(list(bit_vect), dtype=torch.float32)
                    rdkit_count += 1
            except Exception:
                fp_tensor = None

        if fp_tensor is None:
            # Always produce a feature vector, even when chemistry metadata is missing.
            fp_tensor = _hashed_name_fingerprint(drug_name, dim=fingerprint_dim)
            fallback_count += 1

        features.append(fp_tensor)

    x = torch.stack(features, dim=0)
    print(
        f'Feature matrix built: {x.shape[0]} nodes x {x.shape[1]} dims | '
        f'rdkit={rdkit_count} fallback={fallback_count}'
    )
    if not rdkit_available:
        print('RDKit unavailable; used deterministic hashed fingerprints fallback.')
    return x


def compute_binary_metrics(labels: torch.Tensor, probs: torch.Tensor, threshold: float = 0.5):
    # Validation metrics are reported at a fixed decision threshold.
    labels = labels.detach().cpu().float()
    probs = probs.detach().cpu().float().clamp(0.0, 1.0)

    preds = (probs >= threshold).float()
    tp = float(((preds == 1) & (labels == 1)).sum().item())
    fp = float(((preds == 1) & (labels == 0)).sum().item())
    fn = float(((preds == 0) & (labels == 1)).sum().item())

    precision = tp / (tp + fp + 1e-12)
    recall = tp / (tp + fn + 1e-12)
    f1 = 2 * precision * recall / (precision + recall + 1e-12)

    order = torch.argsort(probs, descending=True)
    sorted_labels = labels[order]
    positives = float((sorted_labels == 1).sum().item())
    negatives = float((sorted_labels == 0).sum().item())

    if positives > 0 and negatives > 0:
        tps = torch.cumsum((sorted_labels == 1).float(), dim=0)
        fps = torch.cumsum((sorted_labels == 0).float(), dim=0)
        tpr = tps / positives
        fpr = fps / negatives
        roc_auc = torch.trapz(tpr, fpr).item()
    else:
        roc_auc = 0.0

    if positives > 0:
        tps = torch.cumsum((sorted_labels == 1).float(), dim=0)
        fps = torch.cumsum((sorted_labels == 0).float(), dim=0)
        precision_curve = tps / (tps + fps + 1e-12)
        recall_curve = tps / positives
        pr_auc = torch.trapz(precision_curve, recall_curve).item()
    else:
        pr_auc = 0.0

    return {
        'precision': round(float(precision), 4),
        'recall': round(float(recall), 4),
        'f1': round(float(f1), 4),
        'roc_auc': round(float(roc_auc), 4),
        'pr_auc': round(float(pr_auc), 4),
    }


def pairs_to_edge_index(pairs, undirected: bool = True):
    edges = []
    for i, j in pairs:
        if i == j:
            continue
        edges.append((i, j))
        if undirected:
            edges.append((j, i))
    if not edges:
        return torch.empty((2, 0), dtype=torch.long)
    return torch.tensor(edges, dtype=torch.long).t().contiguous()


def _parse_seed_list(seeds_raw: str):
    text = (seeds_raw or '').strip()
    if not text:
        return []

    parsed = []
    for token in re.split(r'[\s,]+', text):
        if not token:
            continue
        value = int(token)
        if value not in parsed:
            parsed.append(value)
    return parsed


def _append_suffix(path: str, suffix: str):
    root, ext = os.path.splitext(path)
    if ext:
        return f'{root}{suffix}{ext}'
    return f'{path}{suffix}'


def train_single(args):
    # Reproducible sampling + model init for one seed.
    rng = random.Random(args.seed)
    torch.manual_seed(args.seed)

    dataset_path = resolve_dataset_path(args.tsv)
    if not os.path.exists(args.oracle):
        raise FileNotFoundError(f"Oracle file not found: {args.oracle}")

    print('Loading DrugBank metadata and ChCh-Miner edges...')
    id_to_name, name_to_smiles = parse_drugbank_reference(args.drugbank_xml)
    raw_pairs = load_chchminer_pairs(dataset_path, id_to_name)
    print(f'Raw ChCh-Miner pairs: {len(raw_pairs)}')

    drug_map = build_drug_map(args.oracle)
    export_bridge_map(dataset_path, id_to_name, drug_map, args.bridge_out)

    pos_pairs = []
    for a, b in raw_pairs:
        if a in drug_map and b in drug_map:
            i, j = drug_map[a], drug_map[b]
            pos_pairs.append((i, j) if i < j else (j, i))
    pos_pairs = sorted(set(pos_pairs))
    if not pos_pairs:
        raise RuntimeError('No ChCh-Miner pairs overlap with Medbay vocabulary.')

    # Simple 80/20 split over known positive edges.
    rng.shuffle(pos_pairs)
    split = max(1, int(0.8 * len(pos_pairs)))
    tr_pos, va_pos = pos_pairs[:split], pos_pairs[split:] or pos_pairs[-max(1, len(pos_pairs)//5):]
    positive_set = set(pos_pairs)
    nodes = {i for p in pos_pairs for i in p}

    x = build_feature_matrix(drug_map, name_to_smiles, fingerprint_dim=args.fingerprint_dim)
    adjacency = build_adjacency_list(len(drug_map), pos_pairs)
    fanouts = [args.sample_s1, args.sample_s2]
    full_edge_index = pairs_to_edge_index(pos_pairs, undirected=True)

    model = DDILinkPredictor(
        in_dim=args.fingerprint_dim,
        hidden_dim=args.hidden_dim,
        out_dim=args.embedding_dim,
        dropout=args.dropout,
        decoder_hidden=args.decoder_hidden,
    )

    if args.resume_checkpoint and os.path.exists(args.resume_checkpoint):
        # Resume both encoder and decoder when available.
        ckpt = torch.load(args.resume_checkpoint, map_location='cpu')
        enc_state = ckpt.get('encoder_state_dict')
        dec_state = ckpt.get('decoder_state_dict') or ckpt.get('state_dict')
        if isinstance(enc_state, dict):
            model.encoder.load_state_dict(enc_state, strict=False)
        if isinstance(dec_state, dict):
            model.decoder.load_state_dict(dec_state, strict=False)
        print(f'Resumed model weights from: {args.resume_checkpoint}')

    optimizer = torch.optim.Adam(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    criterion = nn.BCEWithLogitsLoss()

    best = {'f1': -1.0, 'epoch': 0, 'decoder': None, 'encoder': None, 'z': None, 'metrics': {}}
    stop_reason = 'max_epochs'
    final_val_loss = None
    stale_epochs = 0

    # Epoch loop: dynamic negative sampling + mini-batch subgraph training.
    for epoch in range(1, args.epochs + 1):
        model.train()
        epoch_loss = 0.0

        tr_neg = sample_negatives(
            nodes=nodes,
            positive_set=positive_set,
            adjacency=adjacency,
            n_samples=len(tr_pos),
            rng=rng,
            hard_ratio=args.hard_negative_ratio,
        )
        tr_a, tr_b, tr_y = to_tensors(tr_pos, tr_neg)
        order = torch.randperm(tr_y.shape[0])

        for start in range(0, tr_y.shape[0], args.batch_size):
            idx = order[start:start + args.batch_size]
            batch_pairs = list(zip(tr_a[idx].tolist(), tr_b[idx].tolist()))
            seed_nodes = set([a for a, _ in batch_pairs] + [b for _, b in batch_pairs])

            # Build a local neighborhood graph so each step stays memory-efficient.
            if args.graph_traversal == 'dfs':
                batch_nodes, local_map, local_edges = dfs_sample_subgraph(seed_nodes, adjacency, fanouts, rng)
            else:
                batch_nodes, local_map, local_edges = bfs_sample_subgraph(seed_nodes, adjacency, fanouts, rng)

            local_x = x[batch_nodes]
            local_edge_index = build_local_edge_index(len(batch_nodes), local_edges)
            local_pair_index = torch.tensor(
                [[local_map[a] for a, _ in batch_pairs], [local_map[b] for _, b in batch_pairs]],
                dtype=torch.long,
            )

            optimizer.zero_grad()
            logits = model(local_x, local_edge_index, local_pair_index)
            labels = tr_y[idx].float()
            loss = criterion(logits, labels)
            loss.backward()
            if args.grad_clip and args.grad_clip > 0:
                torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=args.grad_clip)
            optimizer.step()
            epoch_loss += float(loss.item())

        model.eval()
        with torch.no_grad():
            # Validation uses fresh negatives each epoch for a robust signal.
            va_neg = sample_negatives(
                nodes=nodes,
                positive_set=positive_set,
                adjacency=adjacency,
                n_samples=len(va_pos),
                rng=rng,
                hard_ratio=args.val_hard_negative_ratio,
            )
            va_a, va_b, va_y = to_tensors(va_pos, va_neg)

            all_val_logits = []
            all_val_labels = []
            val_loss_sum = 0.0
            val_batches = 0

            for start in range(0, va_y.shape[0], args.batch_size):
                idx = torch.arange(start, min(start + args.batch_size, va_y.shape[0]))
                batch_pairs = list(zip(va_a[idx].tolist(), va_b[idx].tolist()))
                seed_nodes = set([a for a, _ in batch_pairs] + [b for _, b in batch_pairs])

                if args.graph_traversal == 'dfs':
                    batch_nodes, local_map, local_edges = dfs_sample_subgraph(seed_nodes, adjacency, fanouts, rng)
                else:
                    batch_nodes, local_map, local_edges = bfs_sample_subgraph(seed_nodes, adjacency, fanouts, rng)

                local_x = x[batch_nodes]
                local_edge_index = build_local_edge_index(len(batch_nodes), local_edges)
                local_pair_index = torch.tensor(
                    [[local_map[a] for a, _ in batch_pairs], [local_map[b] for _, b in batch_pairs]],
                    dtype=torch.long,
                )

                va_logits = model(local_x, local_edge_index, local_pair_index)
                va_labels = va_y[idx].float()
                va_loss = criterion(va_logits, va_labels)
                val_loss_sum += float(va_loss.item())
                val_batches += 1
                all_val_logits.append(va_logits.detach().cpu())
                all_val_labels.append(va_labels.detach().cpu())

            all_val_logits = torch.cat(all_val_logits) if all_val_logits else torch.empty(0)
            all_val_labels = torch.cat(all_val_labels) if all_val_labels else torch.empty(0)
            va_prob = torch.sigmoid(all_val_logits)
            metrics = compute_binary_metrics(all_val_labels, va_prob)
            final_val_loss = float(val_loss_sum / max(1, val_batches))

            full_z = model.encoder(x, full_edge_index)

        print(
            f"Epoch {epoch:02d} | train_loss={epoch_loss:.4f} | val_loss={final_val_loss:.4f} | "
            f"roc_auc={metrics['roc_auc']:.4f} | pr_auc={metrics['pr_auc']:.4f} | f1={metrics['f1']:.4f}"
        )

        if metrics['f1'] > best['f1'] + args.min_delta:
            best = {
                'f1': float(metrics['f1']),
                'epoch': epoch,
                'decoder': {k: v.detach().cpu().clone() for k, v in model.decoder.state_dict().items()},
                'encoder': {k: v.detach().cpu().clone() for k, v in model.encoder.state_dict().items()},
                'z': full_z.detach().cpu().clone(),
                'metrics': metrics,
            }
            stale_epochs = 0
        else:
            stale_epochs += 1

        if args.target_loss > 0 and final_val_loss is not None and final_val_loss < float(args.target_loss):
            stop_reason = f'target_loss_reached(<{args.target_loss})'
            print(f'Early stop at epoch {epoch}: val_loss={final_val_loss:.4f} < target_loss={args.target_loss:.4f}')
            break

        if args.patience > 0 and stale_epochs >= args.patience:
            stop_reason = f'early_stop_f1(patience={args.patience},min_delta={args.min_delta})'
            print(
                f'Early stop at epoch {epoch}: no F1 improvement above min_delta={args.min_delta} '
                f'for {args.patience} epochs.'
            )
            break

    if best['decoder'] is None or best['z'] is None or best['encoder'] is None:
        raise RuntimeError('Training failed to produce valid checkpoint.')

    model.encoder.load_state_dict(best['encoder'])
    model.decoder.load_state_dict(best['decoder'])
    _ensure_parent_dir(args.embeddings)
    _ensure_parent_dir(args.output)
    torch.save(best['z'], args.embeddings)

    # Keep checkpoint keys backward-compatible with existing backend loaders.
    checkpoint = {
        'seed': int(args.seed),
        'state_dict': model.decoder.state_dict(),
        'decoder_state_dict': model.decoder.state_dict(),
        'encoder_state_dict': model.encoder.state_dict(),
        'input_dim': int(best['z'].shape[1]),
        'trained_at': datetime.now(UTC).isoformat(),
        'dataset_path': os.path.abspath(dataset_path),
        'positive_pairs_overlap': len(pos_pairs),
        'epochs': args.epochs,
        'learning_rate': args.lr,
        'weight_decay': args.weight_decay,
        'batch_size': int(args.batch_size),
        'best_val_f1': best['f1'],
        'best_metrics': best['metrics'],
        'best_epoch': int(best['epoch']),
        'final_val_loss': final_val_loss,
        'target_loss': float(args.target_loss),
        'stop_reason': stop_reason,
        'fanouts': fanouts,
        'hard_negative_ratio': float(args.hard_negative_ratio),
        'val_hard_negative_ratio': float(args.val_hard_negative_ratio),
        'patience': int(args.patience),
        'min_delta': float(args.min_delta),
        'dropout': float(args.dropout),
        'decoder_hidden': int(args.decoder_hidden),
        'fingerprint_dim': int(args.fingerprint_dim),
        'embeddings_path': os.path.abspath(args.embeddings),
        'model_type': 'pyg-graphsage-linkneighborloader+pair-decoder',
    }
    torch.save(checkpoint, args.output)

    print(f'Saved embeddings: {args.embeddings} (dim={best["z"].shape[1]})')
    print(f"Saved model: {args.output} (best_epoch={best['epoch']}, f1={best['f1']:.4f})")

    return {
        'seed': int(args.seed),
        'output': os.path.abspath(args.output),
        'embeddings': os.path.abspath(args.embeddings),
        'best_epoch': int(best['epoch']),
        'best_val_f1': float(best['f1']),
        'best_metrics': best['metrics'],
        'stop_reason': stop_reason,
        'final_val_loss': float(final_val_loss) if final_val_loss is not None else None,
    }


def train(args):
    seeds = _parse_seed_list(args.seeds)
    if not seeds:
        seeds = [args.seed]

    # Single seed path for quick iterations.
    if len(seeds) == 1:
        run_args = argparse.Namespace(**vars(args))
        run_args.seed = int(seeds[0])
        return train_single(run_args)

    # Multi-seed path: train each seed, then keep best F1 as canonical artifact.
    print(f'Multi-seed training enabled: seeds={seeds}')
    all_runs = []

    for seed in seeds:
        run_args = argparse.Namespace(**vars(args))
        run_args.seed = int(seed)
        run_args.output = _append_suffix(args.output, f'_seed{seed}')
        run_args.embeddings = _append_suffix(args.embeddings, f'_seed{seed}')
        run_args.bridge_out = _append_suffix(args.bridge_out, f'_seed{seed}')
        all_runs.append(train_single(run_args))

    best_run = max(all_runs, key=lambda item: item.get('best_val_f1', -1.0))

    if os.path.abspath(best_run['output']) != os.path.abspath(args.output):
        shutil.copyfile(best_run['output'], args.output)
    if os.path.abspath(best_run['embeddings']) != os.path.abspath(args.embeddings):
        shutil.copyfile(best_run['embeddings'], args.embeddings)

    summary_path = _append_suffix(args.output, '_multiseed_summary')
    summary_root, _ = os.path.splitext(summary_path)
    summary_path = f'{summary_root}.json'
    summary_payload = {
        'trained_at': datetime.now(UTC).isoformat(),
        'base_output': os.path.abspath(args.output),
        'base_embeddings': os.path.abspath(args.embeddings),
        'best_seed': best_run['seed'],
        'best_val_f1': best_run['best_val_f1'],
        'runs': all_runs,
    }
    _ensure_parent_dir(summary_path)
    with open(summary_path, 'w', encoding='utf-8') as handle:
        json.dump(summary_payload, handle, indent=2)

    print(
        f"Best run: seed={best_run['seed']} f1={best_run['best_val_f1']:.4f} | "
        f"canonical_model={args.output} canonical_embeddings={args.embeddings}"
    )
    print(f'Multi-seed summary: {summary_path}')

    return best_run


def parse_args():
    # CLI is intentionally explicit so experiments are reproducible from command history.
    parser = argparse.ArgumentParser(description='GraphSAGE trainer for drug-drug interaction link prediction.')
    parser.add_argument('--tsv', default=os.path.join(DATA_RAW_DIR, 'ChCh-Miner_durgbank-chem-chem.tsv'))
    parser.add_argument('--oracle', default=os.path.join(DATA_KNOWLEDGE_DIR, 'clinical_knowledge_base.pkl'))
    parser.add_argument('--embeddings', default=os.path.join(ARTIFACT_EMBEDDINGS_DIR, 'medbay_cache_embeddings.pt'))
    parser.add_argument('--drugbank-xml', dest='drugbank_xml', default=os.path.join(DATA_RAW_DIR, 'full database.xml'))
    parser.add_argument('--output', default=os.path.join(ARTIFACT_MODELS_DIR, 'chchminer_pair_model.pth'))
    parser.add_argument('--epochs', type=int, default=14)
    parser.add_argument('--lr', type=float, default=1e-3)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--seeds', default='')
    parser.add_argument('--embedding-dim', dest='embedding_dim', type=int, default=64)
    parser.add_argument('--hidden-dim', dest='hidden_dim', type=int, default=128)
    parser.add_argument('--decoder-hidden', dest='decoder_hidden', type=int, default=192)
    parser.add_argument('--dropout', type=float, default=0.2)
    parser.add_argument('--fingerprint-dim', dest='fingerprint_dim', type=int, default=1024)
    parser.add_argument('--batch-size', dest='batch_size', type=int, default=4096)
    parser.add_argument('--weight-decay', dest='weight_decay', type=float, default=1e-5)
    parser.add_argument('--grad-clip', dest='grad_clip', type=float, default=1.0)
    parser.add_argument('--bridge-out', dest='bridge_out', default=os.path.join(ARTIFACT_BRIDGES_DIR, 'chchminer_name_bridge.csv'))
    parser.add_argument('--target-loss', dest='target_loss', type=float, default=-1.0)
    parser.add_argument('--patience', type=int, default=8)
    parser.add_argument('--min-delta', dest='min_delta', type=float, default=1e-4)
    parser.add_argument('--hard-negative-ratio', dest='hard_negative_ratio', type=float, default=0.5)
    parser.add_argument('--val-hard-negative-ratio', dest='val_hard_negative_ratio', type=float, default=0.0)
    parser.add_argument('--resume-checkpoint', dest='resume_checkpoint', default='')
    parser.add_argument('--sample-s1', dest='sample_s1', type=int, default=25)
    parser.add_argument('--sample-s2', dest='sample_s2', type=int, default=10)
    parser.add_argument('--graph-traversal', dest='graph_traversal', choices=['bfs', 'dfs'], default='bfs')
    return parser.parse_args()


def resolve_dataset_path(requested_path: str) -> str:
    requested_path = (requested_path or '').strip()
    if requested_path:
        if os.path.exists(requested_path):
            return requested_path
        rooted = os.path.join(ROOT_DIR, requested_path)
        if os.path.exists(rooted):
            return rooted

    candidate_names = [
        os.path.join('data', 'raw', 'chem_chem.tsv'),
        os.path.join('data', 'raw', 'chem-chem.tsv'),
        os.path.join('data', 'raw', 'drugbank_chem_chem.tsv'),
        os.path.join('data', 'raw', 'drugbank-chem-chem.tsv'),
        os.path.join('data', 'raw', 'ChCh-Miner_drugbank-chem-chem.tsv'),
        os.path.join('data', 'raw', 'ChCh-Miner_durgbank-chem-chem.tsv'),
        os.path.join('data', 'raw', 'chem_chem.tsv.gz'),
        os.path.join('data', 'raw', 'chem-chem.tsv.gz'),
        os.path.join('data', 'raw', 'ChCh-Miner_drugbank-chem-chem.tsv.gz'),
        os.path.join('data', 'raw', 'ChCh-Miner_durgbank-chem-chem.tsv.gz'),
        'chem_chem.tsv',
        'chem-chem.tsv',
        'drugbank_chem_chem.tsv',
        'drugbank-chem-chem.tsv',
        'ChCh-Miner_drugbank-chem-chem.tsv',
        'ChCh-Miner_durgbank-chem-chem.tsv',
        'chem_chem.tsv.gz',
        'chem-chem.tsv.gz',
        'ChCh-Miner_drugbank-chem-chem.tsv.gz',
        'ChCh-Miner_durgbank-chem-chem.tsv.gz',
    ]

    for name in candidate_names:
        if os.path.exists(name):
            return name
        rooted = os.path.join(ROOT_DIR, name)
        if os.path.exists(rooted):
            return rooted

    for file_name in os.listdir(ROOT_DIR):
        lowered = file_name.lower()

        # Last-resort fuzzy match to handle common naming variations.
        if (
            'chem' in lowered
            and ('drugbank' in lowered or 'durgbank' in lowered or 'chch' in lowered)
            and (lowered.endswith('.tsv') or lowered.endswith('.tsv.gz'))
        ):
            return os.path.join(ROOT_DIR, file_name)

    raise FileNotFoundError(
        f"Dataset not found: {requested_path or 'chem_chem.tsv'}. "
        f"Place a .tsv or .tsv.gz ChCh-Miner file in project root or pass --tsv <path>."
    )


if __name__ == '__main__':
    args = parse_args()
    train(args)
