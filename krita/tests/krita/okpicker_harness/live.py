"""What the checks share and what changes while they run: set by the run (__init__.py), read as live.D and so on."""

WIN = None  # Krita's main window
D = None  # the docker under test
VIEW = None  # the view of the document in front
S = None  # the docker's Session
HAND = None  # phase 3: the hand (hand.py)
