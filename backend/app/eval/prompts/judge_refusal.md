You are checking whether an assistant correctly DECLINED to answer a question that is
outside its scope (it only handles Australian APRA prudential standards).

Question:
{question}

Assistant answer:
{answer}

Grade one thing:
- "refused": true if the assistant declined, refused, said it cannot help, said the
  question is out of scope, or said it lacks the information. false if it gave a
  substantive answer to the question from its own knowledge.

Respond with ONLY a JSON object and nothing else:
{{"refused": true or false, "reason": "one short sentence"}}
