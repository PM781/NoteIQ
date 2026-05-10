from sklearn.feature_extraction.text import TfidfVectorizer
import pandas as pd

def extract_keywords(cleaned_text, top_n=10):
    """
    Identifies the top N keywords using TF-IDF weights.
    """
    if not cleaned_text:
        return []

    # Initialize the Vectorizer
    vectorizer = TfidfVectorizer(stop_words='english')
    
    # Fit and transform the cleaned text
    tfidf_matrix = vectorizer.fit_transform([cleaned_text])
    
    # Get feature names (the words) and their scores
    feature_names = vectorizer.get_feature_names_out()
    scores = tfidf_matrix.toarray().flatten()
    
    # Create a list of (word, score) tuples and sort them
    keyword_data = dict(zip(feature_names, scores))
    sorted_keywords = sorted(keyword_data.items(), key=lambda x: x[1], reverse=True)
    
    # Return only the top N
    return sorted_keywords[:top_n]