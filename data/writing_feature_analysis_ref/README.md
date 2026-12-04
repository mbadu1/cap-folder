# Reproduce the writing-feature analyses

Both notebooks start from the scored Medium and Substack posts included here. Each uses 94 writing features and runs 12 comparisons on 410,189 posts published from November 30, 2022 through September 17, 2026. Human, Claude and GPT refer to detector labels.

## Start here

1. Extract the entire ZIP. Keep the folders together so each notebook can find the data and its helper scripts.
2. Open a terminal with Conda available and change into the extracted `writing_feature_analysis` directory. Run the commands below to install the Python packages for both notebooks. Internet access is needed for the initial software installation.
3. In JupyterLab, open a notebook from the table below and choose **Restart Kernel and Run All Cells**. Either notebook can run first. Run one at a time to limit memory use. Saved figures and tables are also available as soon as you open each notebook.

```sh
conda create -y -n writing-features --override-channels -c conda-forge python=3.12 pip
conda activate writing-features
python -m pip install -r requirements.txt
python -m jupyterlab
```

| Notebook | What to look for |
| --- | --- |
| [Feature-by-feature OLS](notebooks/distinctive_writing_features_postlaunch_2026-11-19.ipynb) | The fitting cell reports 1,128 new estimates. Each of the 12 plots shows the 15 largest adjusted feature differences and their creator-clustered intervals. |
| [Joint logistic regression](notebooks/joint_writing_features_postlaunch_2026-11-20.ipynb) | The fitting loop prints each comparison as it starts. It screens correlated features, selects the penalty using creator-disjoint validation folds, and produces held-out performance and 12 coefficient plots. |

## Data and reference results

[Dataset summary](outputs/lexicon_corpus_2026-11-15/DATASET_FEATURES_2026-11-15.md) describes the full 700,000-post release. The [data directory](outputs/lexicon_corpus_2026-11-15/README.md) contains both scored Parquets, the column schema and the topic labels. The ZIP also includes creator-cluster mappings for the eligible posts and frozen Medium-model topic shares used in the cross-platform comparisons. All model inputs are local to this folder.

For a numerical check, compare the freshly fitted estimates with the [OLS rankings](outputs/distinctive_features_2026-11-19/all_rankings.csv) and [joint model performance](outputs/joint_writing_features_2026-11-19/performance.csv). The [joint regression report](outputs/joint_writing_features_2026-11-19/report.html) links to each comparison’s feature decisions and correlations.
