                  OFFLINE EVALUATION

 evaluate/cases.json
 ┌─────────────────────────────────────────────┐
 │ Case 1                                      │
 │ question: "What concerns do customers have?"│
 │ expected facts: ["price concern"]           │
 │ expected source: interview-001              │
 └──────────────────────┬──────────────────────┘
                        │
                        ▼
                ┌───────────────┐
                │ Evaluation.py │
                └───────┬───────┘
                        │
              sends question to RAG
                        │
                        ▼
              ┌───────────────────┐
              │   YOUR RAG APP    │
              │                   │
              │ 1. Embed question │
              │ 2. Retrieve docs  │
              │ 3. Azure OpenAI   │
              │ 4. Answer         │
              └─────────┬─────────┘
                        │
                        ▼
             Actual RAG result
       ┌──────────────────────────────┐
       │ answer:                     │
       │ "Customers mention price..."│
       │                             │
       │ retrieved_sources:          │
       │ interview-001-chunk-003     │
       └──────────────┬───────────────┘
                      │
                      │ Evaluation code builds
                      │ JUDGE PROMPT
                      ▼
       ┌────────────────────────────────────┐
       │          LLM AS JUDGE              │
       │                                    │
       │ Question: ...                      │
       │ Expected facts: ...                │
       │ Retrieved context: ...             │
       │ Actual answer: ...                 │
       │                                    │
       │ "Score groundedness 1-5..."        │
       │ "Score correctness 1-5..."         │
       └──────────────────┬─────────────────┘
                          │
                          ▼
                 Evaluation result
             correctness: 5
             groundedness: 5
             relevance: 4
             reason: "Answer is supported..."
------------------------------------------------
cases.json

question
   │
   ▼
YOUR REAL RAG SYSTEM
   │
   ├── retrieval
   ├── Azure OpenAI
   └── citations
   │
   ▼
actual result
---------------------------------------
3. What exactly do we send to the LLM judge?
Your code explicitly creates a judge prompt.
Simplified:
judge_prompt = f"""
You are evaluating a RAG system.

QUESTION:
{case["question"]}

EXPECTED FACTS:
{case["expected_facts"]}

RETRIEVED CONTEXT:
{result["sources"]}

RAG ANSWER:
{result["answer"]}

Evaluate the answer.

Return scores from 1-5 for:

1. Correctness:
Does the answer contain the expected facts?

2. Groundedness:
Is the answer supported by the retrieved context?

3. Relevance:
Does the answer directly answer the question?

Return JSON only.
"""

You are an evaluator.

QUESTION:
What concerns did participants have about the product?

EXPECTED FACTS:
Some participants were concerned about price.

RETRIEVED CONTEXT:
"I liked the product but the price felt quite high."

RAG ANSWER:
Several participants mentioned that the
product felt expensive.

Evaluate:

Correctness: 1-5
Groundedness: 1-5
Relevance: 1-5

Explain your scores.

---------------------------------------------
cases.json
    │
    │ Python reads file
    ▼
run_eval.py
    │
    ├── case["question"]
    ├── case["expected_facts"]
    │
    │
    ├── RAG result["answer"]
    └── RAG result["sources"]
             │
             ▼
        Judge Prompt
             │
             ▼
          Judge LLM

------------------------------------------------------

evaluation code:

import json


def evaluate_case(case):

    # ---------------------------
    # STEP 1
    # Run actual RAG application
    # ---------------------------

    rag_result = ask_rag(
        case["question"]
    )


    # ---------------------------
    # STEP 2
    # Build judge prompt
    # ---------------------------

    judge_prompt = f"""
You are evaluating a RAG system.

QUESTION:
{case["question"]}

EXPECTED FACTS:
{json.dumps(case["expected_facts"])}

RETRIEVED CONTEXT:
{json.dumps(rag_result["sources"])}

GENERATED ANSWER:
{rag_result["answer"]}


Evaluate independently:

CORRECTNESS
Does the generated answer contain the expected facts?

GROUNDEDNESS
Is every factual claim in the answer supported
by the retrieved context?

RELEVANCE
Does the answer directly address the question?


Return JSON:

{{
  "correctness": 1-5,
  "groundedness": 1-5,
  "relevance": 1-5,
  "reason": "..."
}}
"""


    # ---------------------------
    # STEP 3
    # Ask judge LLM
    # ---------------------------

    judge_response = call_judge_llm(
        judge_prompt
    )

    return judge_response



                    cases.json
                        │
                        ▼
               ┌────────────────┐
               │ evaluation.py  │
               └───────┬────────┘
                       │
                 case.question
                       │
                       ▼
              ┌─────────────────┐
              │    RAG SYSTEM   │
              └────────┬────────┘
                       │
          ┌────────────┴────────────┐
          ▼                         ▼
      Answer                  Retrieved chunks
          │                         │
          └────────────┬────────────┘
                       │
                       ▼
                evaluation.py
                       │
          combines information:
                       │
          ┌────────────┼────────────┐
          │            │            │
       Question    Expected facts   │
                                   │
                         Actual answer
                                   │
                         Retrieved context
                                   │
          └────────────┬────────────┘
                       ▼
              ┌─────────────────┐
              │    LLM JUDGE    │
              │                 │
              │ correctness     │
              │ groundedness    │
              │ relevance       │
              └────────┬────────┘
                       ▼
                  eval result



                        RAG TEST CASE
                             │
                             ▼
                         RAG system
                             │
             ┌───────────────┴────────────────┐
             │                                │
             ▼                                ▼
       RETRIEVAL EVAL                  GENERATION EVAL
             │                                │
      deterministic                    LLM-as-Judge
             │                                │
     Recall@K / Hit@K                  Correctness
     source matching                   Groundedness
                                      Relevance
             │                                │
             └──────────────┬─────────────────┘
                            ▼
                      Final eval report

                 Retrieval Hit@K: 92%
                 Correctness:     4.6/5
                 Groundedness:    4.8/5
                 Relevance:       4.7/5

