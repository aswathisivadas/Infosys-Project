"""Short, local topic labels for saved mentor conversations."""
import re
from collections import Counter

TOPICS = [
    (r"\b(weekly|week|check.in|progress|complete|completed|pending)\b", "Weekly progress"),
    (r"\b(architecture|system design|data flow|dfd|component design)\b", "System architecture"),
    (r"\b(timeline|schedule|deadline|roadmap|milestones?)\b", "Timeline planning"),
    (r"\b(risks?|blockers?|challenges?)\b", "Project risks"),
    (r"\b(technolog\w*|tech stack|frameworks?|libraries|library)\b", "Technology choices"),
    (r"\b(synopsis|proposal)\b", "Project proposal"),
    (r"\b(document\w*|report|srs|requirements specification)\b", "Project documentation"),
    (r"\b(test\w*|evaluation|metrics|validation)\b", "Testing and evaluation"),
    (r"\b(scope|objectives?|goals?)\b", "Project scope and goals"),
    (r"\b(database|sql|schema|tables?)\b", "Database design"),
    (r"\b(implement\w*|code|coding|debug\w*|error)\b", "Implementation help"),
    (r"\b(skills?|learn\w*|tutorials?|study)\b", "Skills and learning"),
    (r"\b(dataset|data collection|data preparation)\b", "Data preparation"),
    (r"\b(mentor|meeting|feedback)\b", "Mentor feedback"),
]
STOP = set("the a an and or to of in on for with my me i is are be can could would should do does how what why please help tell explain about this that it have has want need give show from by we you your our project something more some today now".split())


def conversation_title(messages):
    """Summarize topics across student turns, keeping labels short."""
    turns = [m for m in messages if isinstance(m, str) and m.strip()]
    if not turns:
        return "New conversation"
    scores = []
    for pattern, label in TOPICS:
        count = sum(bool(re.search(pattern, turn, re.I)) for turn in turns)
        if count:
            scores.append((count, label))
    if scores:
        scores.sort(key=lambda pair: -pair[0])
        first = scores[0][1]
        if len(scores) > 1 and scores[1][0] >= 2:
            return (first + " · " + scores[1][1])[:60]
        return first
    words = re.findall(r"[A-Za-z][A-Za-z0-9-]{2,}", " ".join(turns))
    meaningful = [w.lower() for w in words if w.lower() not in STOP]
    if not meaningful:
        return "Project discussion"
    counts = Counter(meaningful)
    chosen = sorted(counts, key=lambda word: -counts[word])[:4]
    return " ".join(chosen).capitalize()[:55]
