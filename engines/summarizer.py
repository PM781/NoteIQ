from sklearn.feature_extraction.text import TfidfVectorizer
import numpy as np
from engines.preprocessor import get_sentences

def generate_summary(raw_text, num_sentences=3):
    """
    Extracts the top N most important sentences based on TF-IDF scores.
    """
    # 1. Break raw text into actual sentences
    sentences = get_sentences(raw_text)
    if len(sentences) <= num_sentences:
        return raw_text

    # 2. Vectorize the sentences
    # We use TF-IDF to see which sentences have the 'richest' vocabulary
    vectorizer = TfidfVectorizer(stop_words='english')
    tfidf_matrix = vectorizer.fit_transform(sentences)
    
    # 3. Score each sentence by summing its TF-IDF values
    sentence_scores = np.array(tfidf_matrix.sum(axis=1)).flatten()
    
    # 4. Get the indices of the top scoring sentences
    top_indices = np.argsort(sentence_scores)[-num_sentences:]
    top_indices.sort()  # Sort them to keep the summary in original order
    
    summary = " ".join([sentences[i] for i in top_indices])
    return summary