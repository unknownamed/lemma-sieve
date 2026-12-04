# Lemma Sieve

Lemma Sieve gives one open-weight model two independent attempts at the same mathematics problem, then asks it to audit the attempts and either return a proof or abstain. It is a research prototype for the First Proof fourth-batch call.

## Run

Install Python 3.10+ and [Ollama](https://ollama.com). Start Ollama on loopback and fetch the public [Qwen3-8B](https://huggingface.co/Qwen/Qwen3-8B) weights once. The default Ollama tag is `qwen3:8b` (Q4_K_M, model ID `500a1f067a9f`). The weights have their own Apache 2.0 license. Inputs and generations stay on the evaluator's machine. The harness uses only Python's standard library.

```sh
ollama pull qwen3:8b
python -m unittest -v
python lemma_sieve.py examples out
```

Place each UTF-8 LaTeX problem in a separate `.tex` file. The harness writes a separate standalone LaTeX article bearing the same filename in a fresh output directory. Use `--cpu` for a four-thread CPU run. `--tokens` bounds each response, `--context` selects model context, and `--hours` bounds the batch allocation. For the proposed research run these default to 3,500 output tokens per call, 32,768 context tokens and 22.5 hours. The evaluator can adjust the endpoint port using `--endpoint`. The endpoint must be local.

## Decision protocol

The constructive attempt receives only the problem. A second attempt receives the same problem with instructions to stress-test boundary cases and try an independent structural route. A referee examines both attempts for the first unsupported inference and missing hypotheses. A final pass receives all three outputs and returns an explicit submit/abstain decision. One model supplies all four responses, so agreement is not independent confirmation. The final pass can still hallucinate an argument.

Inputs initially receive a valid LaTeX abstention. Unusable final responses and exhausted allocations leave this document in place. Accepted text replaces it atomically. A restricted set of common math commands and environments is accepted. The runner does not execute model-generated code. For grading, add `--verify-pdf` with Tectonic, its warmed offline bundle and Poppler pdfinfo installed. This enables untrusted offline compilation, rejecting documents that fail to compile or exceed 20 pages. Without this switch the command and length filter runs without typesetting.

## Evidence and limits

Four contract tests exercise the separation of proposals, the review and final decision inputs, abstention handling, the LaTeX command filter and the transport of math backslashes in JSON.

A local four-pass CPU run of Qwen3:8b on the bundled parity exercise produced a proof by cases. Earlier trial runs abstained. The final pilot used four threads, an 8,192-token context and a 1,050-token output allowance per call. After correcting a JSON escape handling issue identified in the pilot, the exact recorded final response passed the parser and compiled to one page with the offline check. This elementary example tests transport and formatting. Research-instance correctness and improvement over the one-shot baseline require a controlled comparison on independent problems and have not been established.

The entrant used an AI coding assistant for the design, implementation, tests and documentation. The software is MIT-licensed. The public weights are downloaded separately.
