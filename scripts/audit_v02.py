"""Run from repository root: python -m scripts.audit_v02"""
import argparse
import pandas as pd
from common.data_reader import read_dataset

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data", default="data/raw")
    args = p.parse_args()
    df = pd.DataFrame(read_dataset(args.data))
    w = df.pivot(index="observed_at", columns="metric", values="value")
    w.index = pd.to_datetime(w.index)
    h = w.resample("h").mean()
    print(df.groupby("metric").value.describe())
    print("Missing values:", w.isna().sum())
    print("Complete timestamps:", len(w.dropna()))
    print("Time range:", w.index.min(), w.index.max())
    print("Intervals:", w.index.to_series().diff().value_counts())
    print("Complete-case Pearson:", w.dropna().corr())
    print("Missing hours:", h.isna().sum())
    t = h.temperature
    print("Autocorrelation:", t.autocorr(1), t.autocorr(24))
    error = (t-t.shift(24)).loc["2014-05-24":].dropna()
    print("Daily seasonal naive:", len(error), error.abs().mean(), (error.pow(2).mean())**0.5)
if __name__ == "__main__":
    main()
