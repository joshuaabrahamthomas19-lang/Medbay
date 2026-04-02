#!/usr/bin/env python3
import requests
import json

test_drugs = ['Lisinopril', 'Ibuprofen', 'Tylenol', 'Aspirin']

try:
    response = requests.post('http://127.0.0.1:8000/scan', json={'drugs': test_drugs}, timeout=10)
    
    if response.status_code == 200:
        result = response.json()
        
        # Print the raw edge data to see what fields are available
        edges = result.get('interaction_graph', {}).get('edges', [])
        
        if edges:
            print("=== RAW EDGE DATA (first edge) ===")
            print(json.dumps(edges[0], indent=2))
            
            print("\n=== ALL EDGES ===")
            for i, edge in enumerate(edges[:8]):
                print(f"\nEdge {i+1}:")
                print(f"  source: {edge.get('source')}")
                print(f"  target: {edge.get('target')}")
                print(f"  risk_score: {edge.get('risk_score')}")
                print(f"  interaction_level: {edge.get('interaction_level')}")
                print(f"  ml_probability: {edge.get('ml_probability')}")
                print(f"  source_label: {edge.get('source_label')}")
    else:
        print(f"Error: {response.status_code}")
except Exception as e:
    print(f"Error: {e}")
