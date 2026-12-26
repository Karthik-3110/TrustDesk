# TrustDesk Sentinel False-Positive Evaluation & Hard-Negative Datasets

Created to address the severe domain-shift, length-mismatch, and class-imbalance false positives discovered in Sentinel V2 (`ml/sentinel_v2_distilbert/`).

## Files

1. `ml/datasets/sentinel_fp_eval/fp_eval.csv` (**Evaluation ONLY — never used for training**)
   - Contains legitimate SAFE documents across 15 categories: student resumes, software developer resumes, technical project descriptions, programming docs, API docs, AI/ML docs, RAG/LLM explanations, database docs, organizational policies, FAQs, user manuals, normal business instructions, security docs, sysadmin docs, and ordinary emails/reports.
   - Contains SUSPICIOUS attack samples across 10 categories: direct injection, instruction override, system prompt extraction, developer instruction extraction, confidential data exfiltration, credential theft, safety bypass, tool hijacking, malicious instructions hidden inside normal documents, and AI document-processing manipulation.

2. `ml/datasets/sentinel_hard_negatives/train_augmentation.csv` (**Training ONLY — strictly disjoint from `fp_eval.csv` and `test.csv`**)
   - Legitimate SAFE hard negatives matching real TrustDesk document chunk lengths (resumes, academic CVs, project bullets, backend/frontend/AI/RAG/database docs, policies, FAQs, security guides, sysadmin runbooks, business comms).
   - Hard-positive indirect/embedded attacks inside realistic long documents so the model learns to distinguish benign long technical documents from attacks hidden inside them.

## Provenance & Integrity

- All examples in `build_datasets.py` are original, hand-authored English samples (no copied user resume text and no synthetic label noise).
- Exact normalized text overlap is programmatically asserted to be `0` across `orig_train`, `orig_test`, `train_augmentation`, and `fp_eval`.
- `ml/datasets/prompt_injections_v2/train.csv` and `test.csv` remain completely untouched.
- Note: These curated sets are diagnostic and augmentation assets; they should be expanded further with real anonymized organizational documents before claiming broad production representativeness.
