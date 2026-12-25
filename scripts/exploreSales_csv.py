from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
df = pd.read_csv(PROJECT_ROOT / "data" / "FMCG_2022_2024.csv")

# print("\nFirst 5 rows")
# print(df.head())

# print("\nColumns")
# regional_options = df["region"].value_counts()
# print(regional_options)

print(df["category"].value_counts())

# print("\nData Types")
# print(df.dtypes)

# print("\nMissing Values")
# print(df.isnull().sum())

# print("\nShape")
# print(df.shape)



# print("\nSample Values")
# for col in df.columns:
#     print(f"\n{col}")
#     print(df[col].unique()[:10])
