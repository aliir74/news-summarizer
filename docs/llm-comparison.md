# LLM Model Comparison for Persian News Summarization

This document compares cost-effective LLM models available on OpenRouter for Persian language summarization tasks.

**Last Updated:** December 2026 (prices and context sizes from the OpenRouter `/api/v1/models` list on 2026-12-02)

## Model Comparison Table

| Model | OpenRouter Model ID | Input $/1M | Output $/1M | Persian Quality | Speed | Context |
|-------|---------------------|------------|-------------|-----------------|-------|---------|
| **Gemini 3.5 Flash Lite** ⭐ | `google/gemini-3.5-flash-lite` | $0.30 | $2.50 | Not benchmarked | Not measured | 1M |
| Gemini 3.1 Flash Lite | `google/gemini-3.1-flash-lite` | $0.25 | $1.50 | Not benchmarked | Not measured | 1M |
| Gemini 2.5 Flash Lite | `google/gemini-2.5-flash-lite` | $0.10 | $0.40 | **Excellent** | Fast | 1M |
| Gemma 4 26B A4B † | `google/gemma-4-26b-a4b-it` | $0.076 | $0.255 | Not benchmarked | Not measured | 262K |
| Gemma 4 31B | `google/gemma-4-31b-it` | $0.20 | $0.40 | Not benchmarked | Not measured | 262K |
| Gemma 3 27B | `google/gemma-3-27b-it` | $0.08 | $0.45 | **Very Good** | Fast | 131K |
| Gemma 3 12B | `google/gemma-3-12b-it` | $0.05 | $0.15 | Good | Fast | 131K |
| Qwen 2.5 72B | `qwen/qwen-2.5-72b-instruct` | $0.36 | $0.40 | Good | Medium | 33K |
| Qwen3 32B | `qwen/qwen3-32b` | $0.08 | $0.28 | Good | Fast | 131K |
| GPT-4o Mini | `openai/gpt-4o-mini` | $0.15 | $0.60 | Good | Fast | 128K |
| DeepSeek V3.2 | `deepseek/deepseek-v3.2` | $0.26 | $0.38 | Fair | Medium | 164K |
| DeepSeek V3 | `deepseek/deepseek-chat` | $0.26 | $1.03 | Fair | Medium | 164K |
| Claude Haiku 5.5 | `anthropic/claude-haiku-5.5` | $0.10 | $0.50 | Not benchmarked | Fast | 1M |

⭐ = Current `LLM_MODEL` default · † = Current `ENGLISH_LLM_MODEL` default (two-stage mode only)

"Not benchmarked" means no Persian benchmark below covers the model yet; it is not a quality judgement.

### Retired from OpenRouter

These ids are no longer in the OpenRouter model list and were removed from the table: `google/gemini-2.5-flash` (retired 2026-12-01, the production outage that prompted this refresh), `google/gemma-2-9b-it` (the old `ENGLISH_LLM_MODEL` default), `google/gemma-3-27b-it:free`, `google/gemini-2.0-flash-lite-001`, `google/gemini-2.0-flash-001`, `mistralai/mistral-saba-24b`, `anthropic/claude-3.5-haiku`.

Older Gemini ids get retired without much notice. Check the model list before pinning one, and prefer the newest Flash Lite generation for `LLM_MODEL`.

## Persian Language Performance

### Benchmark Results

**Persian Medical Board Exams (2025, published in *Scientific Reports*):**
- Gemini 2.5 Flash: **79.9%** (internal medicine), **73.9%** (surgical) — best performer
- GPT-5: 74.5% / 73.3%
- GPT-4o: 68.9% / 68.2%

**EPT Benchmark — Persian Trustworthiness (Sep 2025):**
- Claude 3.7 Sonnet: **89.6%** avg compliance (best overall)
- Gemini 2.5 Pro / GPT-4o: **93.0%** robustness
- Qwen 3: 70.4% avg, **48.75% safety** (weakest)

**Open-Source Persian Benchmarks (Oct 2025):**
- Gemma 2 9B (now retired from OpenRouter): **0.61** few-shot, **0.42** zero-shot (best open-source at the time)

**MELAC — Persian Cultural Alignment (Aug 2025):**
- OpenAI models lead on Persian linguistic/cultural tasks
- All 41 tested LLMs performed poorly on Iranian culturally-specific content (<50% for most)

### Top Performers

1. **Gemini 2.5 Flash Lite** - Best proven Persian benchmark scores among affordable models (its sibling Gemini 2.5 Flash scored highest on Persian medical board exams). 1M token context window. Still live, but the same generation as the retired Gemini 2.5 Flash.

2. **Gemini 3.5 Flash Lite** - Current default. Newer generation of the same family, in production since 2026-12-01; no published Persian benchmark yet. About 3x the input price and 6x the output price of 2.5 Flash Lite.

3. **Gemma 3 27B** - Trained with double the multilingual data of Gemma 2 and a 262K-entry tokenizer shared with Gemini. Supports 140+ languages including Persian.

4. **Gemma 4 26B A4B** - Successor to Gemma 3, a mixture-of-experts model (25.2B total, 3.8B active per token). Cheaper than Gemma 3 27B; Gemma 3 4B and 12B are cheaper still but older and smaller. Default for the English stage of two-stage mode.

### Caution

- **Qwen3** - Despite explicit Persian language support and good tokenizer, scored poorly on Persian trustworthiness (EPT: 48.75% safety). Use with caution.
- **DeepSeek V3/V3.2** - Known RTL/Persian rendering bugs. Chain-of-thought defaults to Chinese/English even when prompted in Persian.
- **Llama 4** - Persian not confirmed in supported language list.

## Recommendations by Use Case

### Default (production)
- **Gemini 3.5 Flash Lite** (`google/gemini-3.5-flash-lite`) - $0.30/$2.50 per 1M tokens
- Newest Flash Lite generation, so the furthest from retirement
- 1M token context window for long content

### Cheapest proven Persian quality
- **Gemini 2.5 Flash Lite** (`google/gemini-2.5-flash-lite`) - $0.10/$0.40 per 1M tokens
- Best benchmark evidence for Persian, but older generation: expect retirement

### Budget open model
- **Gemma 4 26B A4B** (`google/gemma-4-26b-a4b-it`) - $0.076/$0.255 per 1M tokens
- Also the English-stage default in two-stage mode
- **Gemma 3 27B** (`google/gemma-3-27b-it`) - $0.08/$0.45 per 1M tokens, if you want a model with Persian benchmark data

### Anthropic alternative
- **Claude Haiku 5.5** (`anthropic/claude-haiku-5.5`) - $0.10/$0.50 per 1M tokens
- Replaces the retired Claude 3.5 Haiku. Claude models led the EPT trustworthiness benchmark, but this one has no Persian benchmark yet

## Cost Estimation

For a news summarizer checking 10 channels every 30 minutes (summary calls only; dedup feature extraction uses `LLM_MODEL` too and adds one small call per message):

| Scenario | Daily Messages | Daily Tokens (est.) | Monthly: Gemini 3.5 Flash Lite | Monthly: Gemini 2.5 Flash Lite | Monthly: Gemma 4 26B A4B |
|----------|----------------|---------------------|--------------------------------|--------------------------------|--------------------------|
| Low volume | ~100 | ~50K input, ~10K output | ~$1.20 | ~$0.27 | ~$0.19 |
| Medium volume | ~500 | ~250K input, ~50K output | ~$6.00 | ~$1.35 | ~$0.95 |
| High volume | ~2000 | ~1M input, ~200K output | ~$24.00 | ~$5.40 | ~$3.81 |

## Changing the Model

To use a different model, update your `.env` file:

```env
LLM_MODEL=google/gemini-3.5-flash-lite  # Default - newest Flash Lite
LLM_MODEL=google/gemini-2.5-flash-lite  # Cheaper, proven Persian quality, older generation
LLM_MODEL=google/gemma-3-27b-it         # Budget open model
LLM_MODEL=anthropic/claude-haiku-5.5    # Anthropic alternative, unbenchmarked for Persian

# Two-stage mode only (TWO_STAGE_SUMMARIZATION=true)
ENGLISH_LLM_MODEL=google/gemma-4-26b-a4b-it  # Default
```

## Research Sources

- [OpenRouter Pricing](https://openrouter.ai/pricing)
- [OpenRouter Models](https://openrouter.ai/models)
- [Benchmarking Open-Source LLMs for Persian (Oct 2025)](https://arxiv.org/html/2510.12807v1)
- [Khayyam Challenge / PersianMMLU](https://arxiv.org/abs/2404.06644)
- [EPT Benchmark: Persian Trustworthiness (Sep 2025)](https://arxiv.org/html/2509.06838)
- [MELAC: Persian Cultural Alignment (Aug 2025)](https://arxiv.org/abs/2508.00673)
- [PerHalluEval: Persian Hallucination Evaluation (Sep 2025)](https://arxiv.org/abs/2509.21104)
- [Persian Medical Board Exam Benchmark (Nature Scientific Reports)](https://www.nature.com/articles/s41598-025-31251-3)
- [MasalBench: Persian Proverbs (Jan 2026)](https://arxiv.org/abs/2601.22050)
- [MIZAN Persian LLM Leaderboard](https://huggingface.co/spaces/MCINext/mizan-llm-leaderboard)
- [Open Persian LLM Leaderboard](https://huggingface.co/spaces/PartAI/open-persian-llm-leaderboard)
