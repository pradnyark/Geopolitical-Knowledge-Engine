# Run Phase 2 in Google Colab

## 1. Open the notebook

Open [Phase 2 Colab notebook](https://colab.research.google.com/github/pradnyark/Geopolitical-Knowledge-Engine/blob/main/notebooks/phase2_colab.ipynb). Sign in to the Google account you want to use for Colab.

Optionally use **File → Save a copy in Drive** to keep a personal copy and preserve notebook output cells.

## 2. Select the T4 GPU

In the notebook, select **Runtime → Change runtime type**.

- Runtime type: **Python 3**
- Hardware accelerator: **T4 GPU**
- Click **Save**, then click **Connect**.

A T4 is sufficient for Qwen3-1.7B extraction. NVIDIA specifies 16 GB GDDR6 memory for the T4, and the Qwen3 benchmark reports roughly 3.4 GB GPU memory for the 1.7B model at its shortest test input. Runtime memory also includes the KV cache and framework overhead, so the notebook reports actual VRAM and refuses a GPU with less than 8 GiB.

Verify that the GPU diagnostic prints a name containing T4 and about 15–16 GiB. If Colab gives you CPU instead, go back to **Runtime → Change runtime type** and try again when GPU access is available.

## 3. Create a restricted GitHub token

The final notebook cell publishes analysis files to this repository.

1. Open GitHub → **Settings** → **Developer settings** → **Personal access tokens** → **Fine-grained tokens**.
2. Choose **Generate new token**.
3. Set the resource owner to your GitHub account.
4. Under repository access, select **Only select repositories**, then choose Geopolitical-Knowledge-Engine.
5. Under repository permissions, set **Contents** to **Read and write**. Metadata read is selected automatically.
6. Generate the token and copy it once.

Do not put the token in a notebook code cell, README, issue, or commit.

## 4. Save the token in Colab Secrets

1. In the Colab left sidebar, click the **key icon** (Secrets).
2. Add a secret named exactly GITHUB_TOKEN.
3. Paste your fine-grained GitHub token as its value.
4. Enable the notebook-access toggle beside that secret.

The notebook reads the secret through Colab's userdata interface. It does not save the token to the notebook or repository.

## 5. Configure automatic GitHub commits under your profile

Six-hourly ingestion and weekly RSS health reports are committed by GitHub Actions. To have those commits pushed using your GitHub account rather than the default `github-actions[bot]` token:

1. Open this repository on GitHub and go to **Settings → Secrets and variables → Actions**.
2. Click **New repository secret**.
3. Set the name to exactly `GKE_COMMIT_TOKEN`.
4. Paste the same fine-grained token created above. It must be restricted to this repository and have **Contents: Read and write**.
5. Save the secret. Do not paste the token into this chat, a workflow file, or a notebook code cell.

The repository Actions secret and Colab's `GITHUB_TOKEN` secret are stored separately. You may use the same token value in both places, but you must add it independently to each service. New automatic ingestion and RSS-health commits will use the repository owner's verified GitHub profile identity. Existing commits authored by `github-actions[bot]` are not rewritten.

## 6. Run the notebook

Use the notebook from the current `main` branch (do not keep running an older saved Drive copy after a notebook update). Select **Runtime → Disconnect and delete runtime**, reconnect to a T4 GPU, and then use **Runtime → Run all**. This ensures a clean Python/PyTorch process after the dependency cell changes.

Before the full batch, the notebook runs a canary against the newest article. It prints whether JSON parsing and evidence validation succeeded, plus accepted/rejected extraction counts. If the canary fails, the batch still runs so the report captures the detailed per-article exceptions.

The notebook will:
1. Clone/update the public repository's main branch.
2. Install project requirements and Transformers.
3. Load Qwen/Qwen3-1.7B using FP16 on GPU.
4. Read article metadata and snippets from the Phase 1 Parquet archive.
5. Analyze up to 40 unprocessed articles on T4 GPU (3 on CPU).
6. Validate extracted entities, events and relationships against exact source quotations.
7. Rebuild the cumulative graph and graph metrics.
8. Publish per-article JSON, graph JSON/JSONL and analysis reports to main.
9. Trigger GitHub Actions tests and graph/evidence validation when the new files are pushed.

The model processes articles sequentially, so it does not need the full run's articles resident in GPU memory at once. The runner writes each completed article analysis separately. If a Colab runtime disconnects, rerun the notebook; previously completed article IDs are skipped.

## 7. Check the published results

- [Analysis reports](https://github.com/pradnyark/Geopolitical-Knowledge-Engine/tree/main/reports/analysis)
- [Graph snapshot](https://github.com/pradnyark/Geopolitical-Knowledge-Engine/blob/main/data/graph/graph.json)
- [GitHub Actions](https://github.com/pradnyark/Geopolitical-Knowledge-Engine/actions)

The first run uses the currently archived Phase 1 Parquet files. It does not recollect news. A later run analyzes newly collected article IDs.

## 8. Common problems

**No GPU detected:** confirm the runtime says T4 GPU, reconnect, then rerun the GPU diagnostic cell. Colab GPU availability is quota- and availability-dependent.

**Git push rejected:** check that the fine-grained token is not expired and is restricted to this repository with Contents read/write permission. Repository branch protection may also block direct pushes to main; if enabled, publish via a feature branch and pull request instead.

**Model generation or validation errors:** inspect the canary output and the `failures` array in `reports/analysis/YYYY-MM-DD.json`. Each failure includes an exception type and diagnostic traceback. The previous 2026-12-09 report predates this diagnostic format and stored blank error messages, so it cannot identify its original exception. The notebook must be rerun in Colab to retry failed article IDs; failed attempts are not marked as analyzed.

**Out of memory:** restart the runtime, confirm it is using a T4, and reduce batch_size in the analysis cell to 10–20. This notebook runs one article at a time; batch_size is a per-run article cap, not a model batch size.

**Colab session disconnects:** completed per-article JSON files remain in the Colab runtime until it is deleted. Publish before the session expires. Rerunning a fresh runtime starts again from the latest Parquet and already-published analysis artifacts.

## Cost and licensing

The Qwen3-1.7B model is Apache-2.0. The notebook, Python libraries and repository code are open source. Colab's free GPU is not guaranteed and its limits vary; no paid service is required by the code, but Google may restrict or deny GPU access at times. This is a manual, interactive analysis flow—not a guaranteed daily Colab scheduler.


## Phase 2 extraction quality update

The current extractor version is `qwen3-high-recall-v2`. It cleans HTML markup from RSS snippets before sending article text to the model, asks for explicit named entities and reported actions, and validates each evidence quote against the cleaned title/snippet. Analyses created by the earlier low-recall prompt are automatically eligible for reprocessing. For substantive snippets (100 or more readable characters), a response with zero supported entities, events and relationships is recorded as a failure rather than a successful empty analysis. The graph is rebuilt only from records containing supported extracted facts, and an all-failed retry cannot erase the previous graph.


## Colab package resolver warning

The Colab base image may preinstall Diffusers 0.43 and Gradio 6.x. Their current releases require `huggingface-hub>=1.x`, while the Transformers 4.x line used by this Qwen3 notebook requires `huggingface-hub<1.0`. This notebook does not use Diffusers or Gradio, so its dependency cell removes those unused packages and explicitly pins a compatible Hub range (`>=0.34,<1.0`) with Transformers 4.x. Restart the Colab runtime after changing the dependency cell, then run all cells from the top.


### Targeted retry after an empty model answer

If Qwen returns valid JSON but all three fact arrays are empty for a substantive snippet, the runner now sends one shorter, task-focused retry prompt to the same model before recording a failure. If both attempts still yield no evidence-supported facts, the report includes previews of both raw responses so the next diagnosis can distinguish model under-extraction from evidence-validation rejection.


## Phase 3 throughput and unattended operation

The GitHub Actions collector is now scheduled every six hours (four cycles per day) with a per-cycle candidate budget of 60–80 records. RSS requests use eight concurrent workers, but results are consumed in configured source order before round-robin allocation so a high-volume feed cannot monopolize the run. Four additional feeds are included; the RSS source-health workflow checks their status after the change is deployed.

The Colab notebook remains the manual local-GPU path. Free Colab is not a guaranteed scheduler. For unattended Phase 2, the repository now includes a scheduled Hugging Face Inference Endpoint runner. Configure the endpoint secrets described in [the scheduled inference guide](scheduled-inference.md). Without those secrets, the workflow intentionally skips inference and collection continues normally.

The Phase 2 runner prioritizes geopolitical topic relevance and supports bounded concurrency for a hosted endpoint. Its Colab default remains one worker to avoid GPU memory contention. Each run is saved under `reports/analysis/runs/`; the root daily report is retained for dashboard compatibility.

The new Event Timeline page reports event dates where explicitly stated, first-seen publication time, distinct publisher count and evidence URLs. Publisher count is a coverage indicator, not proof that reports are independent or correct.
