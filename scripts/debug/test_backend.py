#!/usr/bin/env python3
import requests
import json

test_drugs = ['Lisinopril', 'Ibuprofen', 'Tylenol', 'Aspirin', 'Warfarin', 'Amoxalan', 'Metformin']

try:
    response = requests.post('http://127.0.0.1:8000/scan', json={'drugs': test_drugs}, timeout=10)
    
    if response.status_code == 200:
        result = response.json()
        edges = result.get('interaction_graph', {}).get('edges', [])
        
        print(f"=== BACKEND TEST RESULTS ===")
        print(f"Test drugs: {', '.join(test_drugs)}\n")
        print(f"Total interactions: {len(edges)}")
        
        na_count = sum(1 for e in edges if e.get('ml_probability') == 'N/A')
        ml_found = len(edges) - na_count
        
        print(f"ML Probabilities found: {ml_found}/{len(edges)}")
        print(f"N/A results: {na_count}\n")
        
        print("Sample interactions (first 12):")
        print("-" * 100)
        
        for edge in edges[:12]:
            source = edge.get('source', '?')
            target = edge.get('target', '?')
            ml = edge.get('ml_probability', 'N/A')
            risk = edge.get('risk_score', 0)
            level = edge.get('interaction_level', 'None')
            
            ml_str = f"{ml:.4f}" if isinstance(ml, (int, float)) else str(ml)
            print(f"  {source:15} + {target:15} | ML: {ml_str:8} | Risk: {risk:6.3f} | {level}")
        
        print("-" * 100)
        
        if na_count == 0:
            print("\n✅ SUCCESS: NO N/A RESULTS! All drugs resolved successfully!")
        elif na_count <= 2:
            print(f"\n⚠️  GOOD: Only {na_count} N/A result(s) - brand mapping mostly working")
        else:
            print(f"\n❌ {na_count} N/A results - need better drug resolution")
            
    else:
        print(f"Error: {response.status_code}")
        print(response.text)
except Exception as e:
    print(f"Error: {e}")
