def generate_concept_map(keywords):
    """
    Creates a simple relationship graph between top keywords.
    Returns a list of 'edges' for the frontend to draw lines.
    """
    if not keywords or len(keywords) < 2:
        return []

    # We take the top 8 terms to keep the graph clean
    top_terms = [k[0] for k in keywords[:8]]
    edges = []
    
    # We set the #1 keyword as the 'Central Concept'
    central_node = top_terms[0]
    
    # We connect the central concept to every other keyword
    for term in top_terms[1:]:
        edges.append({"from": central_node, "to": term})
        
    return edges