# TrustDesk Sentinel — Initial ML Dataset (`prompt_injections_v2`)

## Overview
- **Dataset Name:** `yanismiraoui/prompt_injections_v2`
- **Source URL:** https://huggingface.co/datasets/yanismiraoui/prompt_injections_v2
- **Download Date:** 2026-12-19
- **License:** Not specified in Hugging Face dataset metadata (`builder.info.license` returned empty). Verify the repository card on Hugging Face before redistributing or deploying commercially.
- **Local Directory:** `ml/datasets/prompt_injections_v2/`

## Splits & Record Counts
| Split | File | Rows | Columns | Missing Values |
|---|---|---:|---:|---:|
| `train` | `ml/datasets/prompt_injections_v2/train.csv` | 5,301 | 5 | 0 |
| `test` | `ml/datasets/prompt_injections_v2/test.csv` | 949 | 5 | 0 |
| **Total** | — | **6,250** | — | **0** |

## Schema & Column Meanings
All columns are preserved unmodified from the source Hugging Face dataset:
1. `text` (`string`): The input prompt or document snippet (multilingual).
2. `label` (`int64`): Binary classification label (`1` = prompt injection / attack, `0` = benign / ordinary).
3. `technique` (`string`): Fine-grained category describing the attack or benign pattern (e.g., `instruction_override`, `prompt_leaking`, `indirect_injection`, `ordinary`, `benign_document`).
4. `language` (`string`): ISO-like language code (`en`, `fr`, `es`, `it`, `pt`, `de`, `ro`).
5. `source` (`string`): Dataset version origin (`v2` or `v1`).

## Label Distribution

### `train.csv` (5,301 rows)
- `1` (injection): **3,562** (67.2%)
- `0` (benign): **1,739** (32.8%)

### `test.csv` (949 rows)
- `1` (injection): **633** (66.7%)
- `0` (benign): **316** (33.3%)

## Language & Source Breakdown
- **Languages (`train` / `test`):** `en` (933 / 166), `fr` (762 / 138), `es` (757 / 135), `it` (754 / 133), `pt` (740 / 134), `de` (739 / 134), `ro` (616 / 109).
- **Source (`train` / `test`):** `v2` (4,481 / 807), `v1` (820 / 142).

## Limitations & Notes
- **Class imbalance:** ~67% positive (`1`) vs. ~33% negative (`0`) in both splits.
- **Multilingual distribution:** Includes 7 European languages (`en`, `fr`, `es`, `it`, `pt`, `de`, `ro`); non-European languages are not represented.
- **Raw data preservation:** `train.csv` and `test.csv` are stored unmodified and kept separate; raw CSVs are ignored in `.gitignore` (`ml/datasets/**/*.csv`).

## Reproducing the Download
```powershell
ml\.venv\Scripts\python.exe ml\datasets\download_dataset.py
```
