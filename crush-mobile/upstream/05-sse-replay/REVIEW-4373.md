Nice work on this. A similar branch was in progress here for a mobile client, so two observations from it, in case they're useful:

1. **Streaming turns can use up the window.** The ring keeps every message update it receives, and message updates are debounced at 33 ms and carry the whole message. A long streaming reply can therefore fill the 1000 events in about 30 seconds, or the 16 MiB sooner for a large message, so a client that drops for a moment during a long turn gets a resync instead of a resume. Letting a newer update of the same message replace the older one in the ring (the newer one keeps its later seq, so ids stay monotonic) makes a whole turn take one slot. Only the latest state of a message matters on resume anyway, which is also why the broker already coalesces them.
2. **Answered prompts in a replay.** When a permission request or question and its resolving notification fall in the same replay window, both are replayed, so a resuming client briefly shows a dialog that's already closed. Dropping the pair from the replay avoids that.

Happy to share the code for either if that helps.
