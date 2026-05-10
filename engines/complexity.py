from readability import Readability

def analyze_complexity(text):
    """Calculates complexity using the py-readability-metrics library."""
    # Ensure there's enough text; these algorithms need a sample size
    if not text or len(text.split()) < 100:
        return {"score": 0, "level": "Short Text (N/A)"}

    try:
        r = Readability(text)
        fk = r.flesch_kincaid()
        
        # Extracting the numerical grade and score
        grade = float(fk.grade_level)
        score = float(fk.score)

        if grade <= 6:
            level = "Basic"
        elif grade <= 12:
            level = "Intermediate"
        elif grade <= 16:
            level = "Advanced"
        else:
            level = "Very Technical"
            
        return {"score": round(score, 1), "level": level}
    except Exception as e:
        print(f"Complexity Engine Error: {e}")
        return {"score": 0, "level": "Processing Error"}