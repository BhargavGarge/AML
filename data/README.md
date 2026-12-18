# Data

Dataset files live here and are **not committed** (they are git-ignored).

Download *IBM Transactions for Anti Money Laundering (AML)* from Kaggle
(also linked from github.com/IBM/AML-Data) and put these files in this folder:

- `HI-Small_Trans.csv`
- `HI-Small_Patterns.txt`

Neo4j sees this folder as `/import` (read-only), so `LOAD CSV FROM 'file:///HI-Small_Trans.csv'` works too.
