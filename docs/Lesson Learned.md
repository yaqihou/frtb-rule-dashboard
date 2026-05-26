
## 1. General Lessons Learned

### 1.1. The Agent + Skill + Libs tripartite structure

+ but it requires discipline to maintain clear boundaries and avoid coupling. In this project, we found that keeping the ingestion pipeline's deterministic stages (parsing, enrichment, alignment) separate from the LLM-driven dictionary triage stage helped maintain clarity and testability. The agent harness can call into the deterministic pipeline as needed without the pipeline needing to know about the agent's existence.

### 1.2. How should we define a pipeline?

Tracable, Reusable, and Testable.


### 1.3. Deterministic Validation

Even with LLM-powered steps, e.g. semantic alignment, we can still define deterministic validation rules to check the outputs. For example, in the alignment task, we prompt the LLM to generate the structured output, and then we can use a script to check if the coverage is good.

In general terms, the deterministic validation could be used for tasks like:

1. Checking if the output follows the expected format (e.g. JSON schema validation).
2. Verifying that the output contains certain required fields or values.
3. Define the quantitative metrics to evaluate the quality of the output (e.g. coverage, length, authenticity).



## 2. Lessons on FRTB Rules

### 2.1. Semi-raw Data as the Source of Truth

Generated the parsed data from the raw texts and use them as the source of truth: the raw texts are complex and noisy, and the parsing process is non-trivial. By treating the parsed outputs as the source of truth for downstream stages, we can isolate the complexity of the raw inputs. Two key metrics in this step:
    1. keep orgiginal texts as the ground truth
    2. Apply the validation feedback loop to ensure the coverage and authenticity. 
    
One example: the EU rules in HTML version doesn't have the anchor point to jump to. With the parsed original texts, we can easily add the reference to the original text in the downstream

### 2.2. Hiearchical Processing

When perform the alignment, I found it is more effective to do it in a hierarchical way: first, we make coarse alignment at the section level, then we can do fine-grained alignment at the sentence level. This way, we can leverage the structure of the documents to guide the alignment process and reduce the search space for the LLM.

This way, we could reduce the issue like lost-in-the-middle when context is too long. However, there is still a technical challenge to address such as long-run agent could get "lazy". This could be mitigated by either:

1. Proper subagent dispatching and task assignment to provide clean context before degradation. For example, we can have a dedicated subagent for section-level alignment and another for sentence-level alignment. The main agent can monitor the performance of the subagents and intervene if it detects any signs of "laziness" (e.g. consistently low-quality outputs, lack of engagement with the task).
2. A validation feedback loop to ensure rerunning or refreshing the context.
3. A code-based customized pipeline when translated into a production environment, where we can have more control over the context, execution and state management of the agents. For example, we can implement a mechanism to track the performance of the agents and trigger alerts or interventions when certain thresholds are met (e.g. if an agent's output quality drops below a certain level for a sustained period). This is similar to the subagent dispatching approach, but with more control and flexibility in a code-based environment.