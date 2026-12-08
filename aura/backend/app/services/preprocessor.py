import re
import unicodedata

# Contraction map for expansion
_CONTRACTIONS: dict[str, str] = {
    "i'm": "i am", "you're": "you are", "he's": "he is", "she's": "she is",
    "it's": "it is", "we're": "we are", "they're": "they are",
    "i've": "i have", "you've": "you have", "we've": "we have", "they've": "they have",
    "i'd": "i would", "you'd": "you would", "he'd": "he would", "she'd": "she would",
    "we'd": "we would", "they'd": "they would",
    "i'll": "i will", "you'll": "you will", "he'll": "he will", "she'll": "she will",
    "we'll": "we will", "they'll": "they will",
    "isn't": "is not", "aren't": "are not", "wasn't": "was not", "weren't": "were not",
    "haven't": "have not", "hasn't": "has not", "hadn't": "had not",
    "won't": "will not", "wouldn't": "would not", "don't": "do not",
    "doesn't": "does not", "didn't": "did not", "can't": "cannot",
    "couldn't": "could not", "shouldn't": "should not", "mightn't": "might not",
    "mustn't": "must not", "that's": "that is", "there's": "there is",
    "what's": "what is", "who's": "who is", "how's": "how is",
    "let's": "let us", "here's": "here is",
}

_CONTRACTION_RE = re.compile(
    r'\b(' + '|'.join(re.escape(k) for k in _CONTRACTIONS) + r')\b',
    re.IGNORECASE,
)


def _expand_contractions(text: str) -> str:
    def replace(match: re.Match) -> str:
        return _CONTRACTIONS.get(match.group(0).lower(), match.group(0))
    return _CONTRACTION_RE.sub(replace, text)


def _normalize_unicode(text: str) -> str:
    return unicodedata.normalize("NFKC", text)


def _remove_noise(text: str) -> str:
    # Remove URLs
    text = re.sub(r'https?://\S+|www\.\S+', '', text)
    # Remove @mentions (Twitter-style)
    text = re.sub(r'@\w+', '', text)
    # Remove HTML tags
    text = re.sub(r'<[^>]+>', '', text)
    # Remove excessive punctuation repetition (!!!!! → !)
    text = re.sub(r'([!?.]){2,}', r'\1', text)
    # Remove non-printable characters
    text = re.sub(r'[^\x20-\x7E\n]', ' ', text)
    # Collapse multiple spaces
    text = re.sub(r'\s+', ' ', text)
    return text.strip()


def preprocess(text: str) -> str:
    """Full preprocessing pipeline: normalize → expand contractions → remove noise → lowercase."""
    if not text or not text.strip():
        return ""
    text = _normalize_unicode(text)
    text = _expand_contractions(text)
    text = _remove_noise(text)
    text = text.lower().strip()
    return text

