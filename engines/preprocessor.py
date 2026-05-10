import spacy
import re

# Load the "Brain" we downloaded earlier
nlp = spacy.load("en_core_web_sm")

def clean_text(raw_text):
    # 1. Remove URLs and Emails
    text = re.sub(r'\S+@\S+', '', raw_text)
    text = re.sub(r'http\S+', '', text)
    
    # 2. Process with spaCy
    doc = nlp(text)
    
    # 3. Lemmatization & Stopword removal
    # We keep only alphabetic tokens and remove "the", "is", etc.
    cleaned_tokens = [
        token.lemma_.lower() 
        for token in doc 
        if not token.is_stop and token.is_alpha
    ]
    
    return " ".join(cleaned_tokens)

def get_sentences(raw_text):
    """Utility for the Summarizer: splits text into proper sentences."""
    doc = nlp(raw_text)
    return [sent.text.strip() for sent in doc.sents]