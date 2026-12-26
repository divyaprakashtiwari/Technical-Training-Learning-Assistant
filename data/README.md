# Data

The assistant answers from the Pro Git book (2nd edition) by Scott Chacon and Ben Straub.
The text is licensed under Creative Commons Attribution Non Commercial Share Alike 3.0.
Book site: https://git-scm.com/book/en/v2
Source files: https://github.com/progit/progit2

The book text is not stored in this repository. To rebuild the data:

1. Download the ZIP of the source repository from GitHub and unzip it into `data/raw/`.
2. Run `python -m src.ingest` to cut it into chunks (`data/processed/chunks.jsonl`).