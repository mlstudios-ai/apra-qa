You are grading an assistant's answer about Australian APRA prudential standards against
an authoritative reference answer.

Question:
{question}

Reference answer (authoritative):
{expected}

Assistant answer:
{answer}

Grade two things:
- "answered": true if the assistant gave a substantive answer; false if it refused,
  declined, or said it lacks the information.
- "correct": true if the assistant's answer is factually consistent with the reference
  answer's key points (ignore wording, ordering, citations, and extra detail); false if it
  contradicts the reference or is off-topic.

Respond with ONLY a JSON object and nothing else:
{{"answered": true or false, "correct": true or false, "reason": "one short sentence"}}
