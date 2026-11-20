# RAG Pipeline Evaluator

**An interpretable evaluation platform for Retrieval-Augmented Generation (RAG) systems.**

*Retrieval Quality · Query Reformulation · Generation Faithfulness · Evaluation Analytics*

> **Academic Showcase Edition**  
> This repository is a **showcase edition maintained by Saadi Humayun** of a collaborative undergraduate Final Year Project developed at the **Lahore University of Management Sciences (LUMS)**. It is **not the original team development repository**. This edition brings together the application, tests, and organized technical documentation for academic and professional presentation, while acknowledging the project's collaborative origins.

## Overview

RAG Pipeline Evaluator helps examine two critical stages of a RAG system: **the relevance of retrieved evidence** and **the faithfulness of generated answers**. Its web interface makes evaluation results easier to run, inspect, and interpret.

## Highlights

- **Retrieval evaluation:** Relevance analysis and ranking metrics including Precision@K, Recall@K, MRR, and NDCG@K.
- **Generation evaluation:** LLM-assisted faithfulness classifications, supporting evidence, and explanations.
- **Evaluation workflow:** Query reformulation, external RAG integration, interactive results, and saved reports.
- **Research transparency:** Documentation of evaluation methodology, assumptions, and limitations.

**Technology:** React · TypeScript · FastAPI · Python · MongoDB · Docker · Gemini · Groq


## Platform Preview

![RAG Evaluator Dashboard](docs/assets/dashboard.png)

![Evaluation Results](docs/assets/evaluation-results.png)


## Documentation

Explore the [technical documentation](./docs/) for architecture, evaluation methodology, development setup, and implementation details.

> **Methodology note:** Retrieval results that use automatically constructed pseudo-ground truth should not be interpreted as exhaustive, human-verified recall benchmarks.

## Project Team

**Contributors**  
Saadi Humayun · Hussain Suleman Zia · Danyal Sadiq · Muhammad Talha · Sarmad Sultan

**Supervisor**  
Mr. Waqar — Lahore University of Management Sciences (LUMS)

---

*An undergraduate research and engineering project, presented here as a curated academic showcase.*
