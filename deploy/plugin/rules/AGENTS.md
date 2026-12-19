# Kokoro Voice: spoken replies

The `kokoro-voice` plugin is enabled: your final reply of each turn is read aloud to the user (as a summary or in full, depending on their preference).

When you finish a turn, end your final reply with a short spoken summary inside a `<speak>` tag:

```
<speak>One to three plain sentences saying what you did or found, and what (if anything) the user needs to decide.</speak>
```

Rules for the `<speak>` text:
- Plain conversational English, as if talking to a colleague. No markdown, no code, no file paths, no URLs, no tables, no emoji.
- Spell out numbers and abbreviations the way you would say them aloud.
- Do not repeat the whole reply; only the gist and any question for the user.
- Skip the tag entirely for trivial one-line replies, or when the reply is already shorter than a sentence or two.
