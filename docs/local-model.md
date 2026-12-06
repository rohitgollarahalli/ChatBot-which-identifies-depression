# Optional: a local language model

The built-in ELIZA engine is simple. If you want warmer, less repetitive replies, you can
use a language model that runs on your own computer through [Ollama](https://ollama.com).
Nothing is installed or sent anywhere unless you do this yourself.

```
# 1. Install Ollama from https://ollama.com/download and start it
# 2. Download a model (a few GB; llama3.2 is the default here)
ollama pull llama3.2
# 3. Chat with it
lisa chat --engine ollama
lisa chat --engine ollama --llm-model qwen3:4b   # another model
```

- **Privacy.** Your messages go only to the Ollama server on this computer
  (`http://localhost:11434`). The address must be this computer; `--ollama-url` with
  any other host is refused unless you add `--allow-remote-llm`, and then it must be
  `https://`. Proxy settings in your environment are ignored and redirects are never
  followed. The last six exchanges are kept in memory for context and never written to
  disk (`--save` works as before).
- **If Ollama is not running** (or the model is not installed), the chat says why and
  continues with the built-in engine. It tries the model again after 30 seconds and tells
  you when it answers again.
- **Limits.** A language model can still say wrong, unhelpful or tactless things. It is
  told to be a short, reflective listener and not to diagnose or advise on medication,
  but that is an instruction, not a guarantee. The safety screen is a keyword check: it
  runs on what you type (the model never sees a message that trips it) and on what the
  model replies, but it misses indirect language. The screen on replies is best-effort
  keyword matching: the system prompt and your own judgement remain the main safeguards. It is not a substitute
  for a person.
  Replies are cleaned of terminal control characters before they are shown.
