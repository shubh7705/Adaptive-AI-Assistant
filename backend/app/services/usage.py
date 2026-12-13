from dataclasses import dataclass, field

import tiktoken


@dataclass
class AttemptUsage:
    name: str
    provider: str
    parts: list[str] = field(default_factory=list)
    inputs: int | None = None
    outputs: int | None = None

    def observe(self, chunk):
        usage = getattr(chunk, "usage_metadata", None) or {}
        metadata = getattr(chunk, "response_metadata", None) or {}
        if not usage:
            usage = metadata.get("token_usage") or metadata.get("usage") or {}
        for attr, key, alternate in (("inputs", "input_tokens", "prompt_tokens"),
                                     ("outputs", "output_tokens", "completion_tokens")):
            value = usage.get(key, usage.get(alternate))
            if value is not None:
                setattr(self, attr, (getattr(self, attr) or 0) + value)

    def counts(self, prompt, history):
        if self.inputs is not None and self.outputs is not None:
            return self.inputs, self.outputs
        tokenizer = tiktoken.get_encoding("cl100k_base")
        inputs = self.inputs
        if inputs is None:
            inputs = sum(len(tokenizer.encode_ordinary(m["content"])) for m in history)
            inputs += len(tokenizer.encode_ordinary(prompt))
        outputs = self.outputs
        if outputs is None:
            outputs = len(tokenizer.encode_ordinary("".join(self.parts)))
        return inputs, outputs
