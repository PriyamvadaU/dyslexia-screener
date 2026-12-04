# Open-Access Benchmark Datasets Used in LexiScreen / EarlyLearn

No synthetic Gaussian data is used to train or evaluate the published ML pipeline. All primary benchmarks and pre-trained models are grounded in peer-reviewed, open-access pediatric and gamified dyslexia datasets:

1. **Dytective Online Gamified Screening Datasets (`Dyt-desktop.csv`, `Dyt-tablet.csv`)**
   - **Citation**: Rello, L., Baeza-Yates, R., Ali, A., Bigham, J. P., & Serra, M. (2020). *Predicting risk of dyslexia with an online gamified test*. PLOS ONE, 15(12), e0241687.
   - **DOI**: `10.1371/journal.pone.0241687` (Open-access replication data archived via Kaggle/GitHub).
   - **Cohort Size**: `n = 3,644` Desktop participants (`392` Dyslexia, `3,252` Control) + `n = 1,395` Tablet participants (`148` Dyslexia, `1,247` Control), totaling **5,039 real participants**.
   - **Constructs**: 32 interactive game rounds covering visual-spatial grapheme discrimination, phonological decoding, auditory-orthographic mapping, sequential working memory, and response efficiency.

2. **DGames Language-Independent Sensorimotor Dataset (`dataset_dgames.csv`)**
   - **Citation**: Rauschenberger, M., Baeza-Yates, R., & Rello, L. (2022). *A Universal Screening Tool for Dyslexia by a Web-Game and Machine Learning*. Frontiers in Computer Science, 3, 628634.
   - **Zenodo DOI**: `10.5281/zenodo.14416575` (`https://github.com/Rauschii/DGamesDataSet`).
   - **Cohort Size**: `n = 137` children (`51` Diagnosed Dyslexia, `86` Control), ages 7–12.
   - **Constructs**: Non-linguistic auditory rhythm synchronization (`mus_*`) and visual-spatial target pursuit (`vis_*`).
