"""
pan_validator.py

Reusable PAN validation utilities.
"""

import re
import pandas as pd
from typing import Tuple

# PAN regex: 5 uppercase letters, 4 digits, 1 uppercase letter
PAN_REGEX = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")


def clean_pan_value(value: object) -> str:
    """
    Normalize a single PAN field value:
    - convert to string
    - strip whitespace
    - replace multiple spaces
    - uppercase
    - return empty string for NaN/None
    """
    if pd.isna(value):
        return ""
    s = str(value)
    # remove leading/trailing whitespace and inner excess whitespace
    s = " ".join(s.split())
    s = s.strip().upper()
    return s


def is_valid_pan(pan_str: str) -> bool:
    """Return True if pan_str matches the PAN pattern."""
    if not pan_str:
        return False
    return bool(PAN_REGEX.match(pan_str))


def validate_pan_series(series: pd.Series) -> pd.DataFrame:
    """
    Given a pandas Series containing PAN-like values, returns a DataFrame
    with columns:
      - raw: original value (unchanged)
      - cleaned: cleaned normalized value
      - is_valid: boolean
      - reason: if invalid, short reason string
    """
    cleaned = series.apply(clean_pan_value)
    validity = cleaned.apply(is_valid_pan)

    def reason_fn(raw_val, clean_val, valid):
        if pd.isna(raw_val) or str(raw_val).strip() == "":
            return "missing"
        if clean_val != str(raw_val).strip().upper():
            # if normalization changed formatting, note it (optional)
            pass
        if not valid:
            # Decide a helpful reason:
            if len(clean_val) == 0:
                return "missing"
            # classify common errors
            if not re.match(r"^[A-Za-z0-9]+$", clean_val):
                return "invalid characters"
            if len(clean_val) != 10:
                return f"length {len(clean_val)} != 10"
            # fallback
            return "pattern mismatch"
        return ""

    reasons = [
        reason_fn(raw, clean, valid)
        for raw, clean, valid in zip(series.tolist(), cleaned.tolist(), validity.tolist())
    ]

    return pd.DataFrame({"raw": series, "cleaned": cleaned, "is_valid": validity, "reason": reasons})


def deduplicate_dataframe(df: pd.DataFrame, pan_column: str) -> pd.DataFrame:
    """
    Remove exact duplicate rows based on the cleaned PAN column.
    Keeps first occurrence.
    """
    df = df.copy()
    df["_cleaned_pan_for_dedupe"] = df[pan_column].apply(clean_pan_value)
    deduped = df.drop_duplicates(subset=["_cleaned_pan_for_dedupe"], keep="first")
    deduped = deduped.drop(columns=["_cleaned_pan_for_dedupe"])
    return deduped


def validate_dataframe(df: pd.DataFrame, pan_column: str) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Validate PANs in a DataFrame. Returns tuple (valid_df, invalid_df).
    Adds columns 'PAN_cleaned' and 'PAN_is_valid' and 'PAN_reason'.
    Does not modify original df in place; returns copies.
    """
    df = df.copy()
    if pan_column not in df.columns:
        raise KeyError(f"Column '{pan_column}' not found in dataframe.")

    # Clean
    df["PAN_cleaned"] = df[pan_column].apply(clean_pan_value)

    # Validate
    df["PAN_is_valid"] = df["PAN_cleaned"].apply(is_valid_pan)

    # Reason (optional but helpful)
    def compute_reason(row):
        if not row["PAN_cleaned"]:
            return "missing"
        if row["PAN_is_valid"]:
            return ""
        if not re.match(r"^[A-Z0-9]+$", row["PAN_cleaned"]):
            return "invalid characters"
        if len(row["PAN_cleaned"]) != 10:
            return f"length {len(row['PAN_cleaned'])} != 10"
        return "pattern mismatch"

    df["PAN_reason"] = df.apply(compute_reason, axis=1)

    valid_df = df[df["PAN_is_valid"]].reset_index(drop=True)
    invalid_df = df[~df["PAN_is_valid"]].reset_index(drop=True)

    return valid_df, invalid_df
