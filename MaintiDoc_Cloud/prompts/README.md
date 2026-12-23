Prompt version maintidoc-v1.0. Executable templates are deliberately colocated with their validation in maintidoc/workflow.py:
- plan(): allowlisted tool selection, JSON output
- answer(): sourced French response, untrusted-evidence instruction, JSON answer schema
Each run records prompt version, model identity, retrieved evidence IDs, response and human decision. Do not capture hidden chain-of-thought or credentials. For production separately version prompts, pin model commits, and record corpus fingerprint.
