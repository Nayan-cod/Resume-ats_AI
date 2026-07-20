import re

def anonymize_text(text: str, candidate_name: str = None, candidate_email: str = None) -> str:
    """
    Redacts PII (Emails, Phone numbers, Social URLs, and Candidate Name) from the text.
    Uses regex for general PII and custom name matching for target candidate data.
    """
    if not text:
        return ""

    # 1. Redact LinkedIn and GitHub profiles first (to avoid name parts breaking URLs)
    linkedin_regex = re.compile(r'(?:https?://)?(?:www\.)?linkedin\.com/in/\S+\b', re.IGNORECASE)
    text = linkedin_regex.sub("[LINKEDIN]", text)

    github_regex = re.compile(r'(?:https?://)?(?:www\.)?github\.com/\S+\b', re.IGNORECASE)
    text = github_regex.sub("[GITHUB]", text)

    # 2. Redact other general URLs
    url_regex = re.compile(r'https?://(?:www\.)?\S+\b', re.IGNORECASE)
    text = url_regex.sub("[LINK]", text)

    # 3. Redact Candidate Email specifically (if provided)
    if candidate_email:
        email_pattern = re.compile(re.escape(candidate_email.strip()), re.IGNORECASE)
        text = email_pattern.sub("[EMAIL]", text)

    # 4. Redact any generic Email Addresses
    email_regex = re.compile(r'\b[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+\b')
    text = email_regex.sub("[EMAIL]", text)

    # 5. Redact Phone Numbers (handles optional leading '+' and formatting dashes/dots/spaces)
    phone_regex = re.compile(
        r'\+?(?:\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b|\b\d{10,12}\b'
    )
    text = phone_regex.sub("[PHONE]", text)

    # 6. Redact Candidate Name if provided (do full name first, then parts)
    if candidate_name:
        cleaned_name = candidate_name.strip()
        if len(cleaned_name) > 2:
            # Full Name (case-insensitive)
            name_pattern = re.compile(re.escape(cleaned_name), re.IGNORECASE)
            text = name_pattern.sub("[NAME]", text)

            # Individual parts (e.g., first/last name), avoiding common pronouns/verbs
            common_words = {"the", "and", "for", "with", "from", "not", "this", "that", "but", "are", "was", "were", "new", "old"}
            name_parts = [p.strip() for p in re.split(r'[-.\s]+', cleaned_name) if p.strip()]
            for part in name_parts:
                if len(part) > 2 and part.lower() not in common_words:
                    # Match full word boundaries for individual name parts
                    part_pattern = re.compile(r'\b' + re.escape(part) + r'\b', re.IGNORECASE)
                    text = part_pattern.sub("[NAME]", text)

    return text



