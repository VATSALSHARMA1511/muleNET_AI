import pandas as pd
import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import LabelEncoder
import json
import warnings
warnings.filterwarnings('ignore')

print("Loading dataset...")
df = pd.read_csv('DataSet.csv')
print(f"Loaded: {df.shape[0]} accounts, {df.shape[1]} columns")

# ── Step 1: Separate metadata from features ──────────────────────────────────
# F3886 onwards are metadata (account type, date, occupation, gender, segment)
META_START = 'F3886'
meta_idx = df.columns.get_loc(META_START)

meta_df = df.iloc[:, meta_idx:].copy()
feature_df = df.iloc[:, :meta_idx].copy()

# Keep the row index as account_id
account_ids = df['Unnamed: 0'].astype(str).values
feature_df = feature_df.drop(columns=['Unnamed: 0'], errors='ignore')

print(f"Feature columns: {feature_df.shape[1]}")
print(f"Metadata columns: {meta_df.shape[1]}")

# ── Step 2: Drop high-sparsity columns (>90% NA) ─────────────────────────────
na_pct = feature_df.isnull().mean()
drop_cols = na_pct[na_pct > 0.90].index
feature_df = feature_df.drop(columns=drop_cols)
print(f"After dropping sparse cols: {feature_df.shape[1]} features remaining")

# ── Step 3: Encode any remaining string columns ───────────────────────────────
for col in feature_df.select_dtypes(include='object').columns:
    le = LabelEncoder()
    feature_df[col] = le.fit_transform(feature_df[col].astype(str))

# ── Step 4: Impute NAs with median ───────────────────────────────────────────
feature_df = feature_df.fillna(feature_df.median())
print(f"Final feature matrix: {feature_df.shape}")

# ── Step 5: Isolation Forest ──────────────────────────────────────────────────
print("\nRunning Isolation Forest (this takes ~60 seconds)...")
iso = IsolationForest(
    n_estimators=200,
    contamination=0.05,   # assume 5% of accounts are mules
    random_state=42,
    n_jobs=-1
)
iso.fit(feature_df)

# score_samples: more negative = more anomalous
raw_scores = iso.score_samples(feature_df)

# Normalize to 0-1 risk score (1 = highest risk)
min_s, max_s = raw_scores.min(), raw_scores.max()
risk_scores = 1 - (raw_scores - min_s) / (max_s - min_s)

# ── Step 6: Build results ─────────────────────────────────────────────────────
results = pd.DataFrame({
    'account_id': account_ids,
    'risk_score': risk_scores,
    'anomaly_flag': (iso.predict(feature_df) == -1).astype(int)
})

# Attach metadata
results['account_type'] = meta_df.iloc[:, 0].values   # F3886 = Savings etc
results['occupation']   = meta_df.iloc[:, 5].values   # selfemployed/student
results['gender']       = meta_df.iloc[:, 6].values
results['segment']      = meta_df.iloc[:, 7].values
results['age']          = meta_df.iloc[:, 8].values

results = results.sort_values('risk_score', ascending=False)

# ── Step 7: Output ────────────────────────────────────────────────────────────
results.to_csv('risk_scores.csv', index=False)
print(f"\n=== Results ===")
print(f"Total accounts scored: {len(results)}")
print(f"Flagged as mules (top 5%): {results['anomaly_flag'].sum()}")
print(f"\nTop 20 highest risk accounts:")
print(results.head(20).to_string(index=False))

# Save top mule candidates as JSON for your FastAPI
top_mules = results[results['anomaly_flag'] == 1].head(50)
mule_list = top_mules[['account_id', 'risk_score']].to_dict(orient='records')
with open('mule_candidates.json', 'w') as f:
    json.dump(mule_list, f, indent=2)
print(f"\nSaved mule_candidates.json with {len(mule_list)} accounts")

# ── Step 8: Feature importance (which features drove the scores) ──────────────
print("\n=== Top contributing features ===")
# Use variance as a proxy for which features Isolation Forest used most
feature_variance = feature_df.var().sort_values(ascending=False)
print("Highest variance features (most used by model):")
print(feature_variance.head(15))