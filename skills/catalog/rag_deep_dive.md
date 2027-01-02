---
name: rag_deep_dive
title: RAG 与 Agentic RAG 原理拆解
description: 从切片、召回、重排、RRF融合到自纠错 Agentic RAG 的系统学习框架
tags: rag, 检索增强, 向量, bm25, rrf, rerank, agentic rag, 分块
---

学习/讲解 RAG 知识点时建议按以下结构展开：
1. **核心问题**：为什么需要 RAG（幻觉、知识时效、私有语料、可追溯）。
2. **离线链路**：解析（PDF/DOCX/MD）→ 切片（语义/滑动窗口）→ 索引（BM25 倒排 + 向量库）。
3. **在线链路**：查询改写 → 混合召回（BM25 + 向量 + RRF）→ 重排（Cross-Encoder）→ 上下文预算压缩 → 生成与引用校验。
4. **进阶范式**：Modular RAG、CRAG（纠错）、Self-RAG、Agentic RAG（工具调用 + 多轮补查）。
5. **高频面试追问**：chunk size 如何权衡？RRF 为什么不需要归一化分数？Recall@K 与 MRR 的区别？
