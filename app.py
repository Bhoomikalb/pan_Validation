"""
app.py

Streamlit app for bulk PAN validation.
Run with: streamlit run app.py
"""

import io
from typing import Optional

import pandas as pd
import streamlit as st

from pan_validator import validate_dataframe, deduplicate_dataframe, clean_pan_value

# --- Page config ---
st.set_page_config(
    page_title="PAN Card Validation",
    page_icon="🧾",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("PAN Card Validation System 🧾")
st.write(
    "Upload a CSV/XLSX file containing PAN column(s). "
    "Select the correct column from the sidebar and validate."
)

# --- Sidebar: file upload and options ---
st.sidebar.header("Upload & Options")

uploaded_file = st.sidebar.file_uploader(
    "Upload CSV or Excel (XLSX)", type=["csv", "xlsx"], accept_multiple_files=False
)

sample_button = st.sidebar.button("Show sample CSV")

if sample_button:
    st.sidebar.markdown(
        "Sample CSV (save as `sample_pans.csv`):\n\n"
        "```\nName,PanNumber,Notes\nAlice Sharma,ABCDE1234F,First entry\nBob Kumar,abcdE1234f,lower/ mixed case\nChris Rao,AAAPZ9999Z,valid\nDyna,INVALIDPAN,wrong format\nEmptyRow,,missing pan\nDuplicate,ABCDE1234F,duplicate of Alice\n```\n"
    )

# Option to deduplicate
dedupe = st.sidebar.checkbox("Deduplicate by PAN", value=True)
# Option to preview cleaned PAN
preview_cleaned = st.sidebar.checkbox("Preview cleaned PAN column", value=True)

# Column selector will appear after file upload / after sample shown
df: Optional[pd.DataFrame] = None
if uploaded_file is not None:
    try:
        if uploaded_file.name.lower().endswith(".csv"):
            df = pd.read_csv(uploaded_file, dtype=str, keep_default_na=False, na_values=[""])
        else:
            # xlsx
            df = pd.read_excel(uploaded_file, dtype=str)
    except Exception as e:
        st.sidebar.error(f"Failed to read file: {e}")
        st.stop()
else:
    st.info("Upload a file to start. You can also click 'Show sample CSV' in the sidebar to see sample data format.")

# If we have no uploaded file yet, offer sample dataframe to run validation on
if df is None and sample_button:
    # build sample df in memory
    sample_csv = """Name,PanNumber,Notes
Alice Sharma,ABCDE1234F,First entry
Bob Kumar,abcdE1234f,lower/ mixed case
Chris Rao,AAAPZ9999Z,valid
Dyna,INVALIDPAN,wrong format
EmptyRow,,missing pan
Duplicate,ABCDE1234F,duplicate of Alice
"""
    df = pd.read_csv(io.StringIO(sample_csv), dtype=str, keep_default_na=False, na_values=[""])

# If df loaded, allow column selection
if df is not None:
    st.sidebar.markdown(f"**Uploaded file:** {uploaded_file.name if uploaded_file else 'sample data'}")
    st.sidebar.markdown(f"Columns detected: {', '.join(df.columns)}")

    pan_column = st.sidebar.selectbox("Select column that contains PAN", options=list(df.columns))
    run_button = st.sidebar.button("Run validation")

    # allow auto-run when selecting column (friendly)
    if run_button or st.sidebar.checkbox("Auto-run validation", value=True):
        try:
            working_df = df.copy()

            # Clean pan column in the dataframe in-place optionally
            working_df[pan_column + "_cleaned"] = working_df[pan_column].apply(clean_pan_value)

            # Deduplicate by cleaned PAN if requested
            if dedupe:
                before = working_df.shape[0]
                working_df = deduplicate_dataframe(working_df, pan_column + "_cleaned")
                after = working_df.shape[0]
                st.success(f"Deduplication: removed {before - after} duplicate rows.")

            # Validate using module
            valid_df, invalid_df = validate_dataframe(working_df, pan_column)

            # Dashboard / stats
            total = len(working_df)
            valid_count = len(valid_df)
            invalid_count = len(invalid_df)
            valid_rate = (valid_count / total * 100) if total > 0 else 0.0
            invalid_rate = (invalid_count / total * 100) if total > 0 else 0.0

            st.subheader("Statistics")
            col1, col2, col3, col4 = st.columns(4)
            col1.metric("Total rows", total)
            col2.metric("Valid PANs", valid_count)
            col3.metric("Invalid PANs", invalid_count)
            col4.metric("Valid rate", f"{valid_rate:.2f}%")

            # Small bar chart
            st.bar_chart(pd.DataFrame({"count": [valid_count, invalid_count]}, index=["Valid", "Invalid"]))

            # Tabs: show valid vs invalid
            tab1, tab2 = st.tabs(["Valid PANs", "Invalid PANs"])

            with tab1:
                st.write(f"Showing {valid_count} valid PAN(s).")
                if preview_cleaned:
                    st.dataframe(valid_df.head(100))
                else:
                    st.dataframe(valid_df.drop(columns=[c for c in valid_df.columns if c.startswith("PAN_")]).head(100))

                # Download valid as CSV/Excel
                if valid_count > 0:
                    csv_buf = valid_df.to_csv(index=False).encode("utf-8")
                    st.download_button("Download valid CSV", data=csv_buf, file_name="valid_pans.csv", mime="text/csv")
                    # Excel
                    towrite = io.BytesIO()
                    with pd.ExcelWriter(towrite, engine="openpyxl") as writer:
                        valid_df.to_excel(writer, index=False, sheet_name="valid")
                    towrite.seek(0)
                    st.download_button("Download valid XLSX", data=towrite, file_name="valid_pans.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

            with tab2:
                st.write(f"Showing {invalid_count} invalid PAN(s).")
                if invalid_count > 0:
                    st.dataframe(invalid_df.head(200))
                    csv_buf = invalid_df.to_csv(index=False).encode("utf-8")
                    st.download_button("Download invalid CSV", data=csv_buf, file_name="invalid_pans.csv", mime="text/csv")
                    # Excel
                    towrite = io.BytesIO()
                    with pd.ExcelWriter(towrite, engine="openpyxl") as writer:
                        invalid_df.to_excel(writer, index=False, sheet_name="invalid")
                    towrite.seek(0)
                    st.download_button("Download invalid XLSX", data=towrite, file_name="invalid_pans.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

            # Optionally show a sample of original rows where reason is present
            if invalid_count > 0:
                st.markdown("**Common invalid reasons (top 5)**")
                reasons = invalid_df["PAN_reason"].value_counts().rename_axis("reason").reset_index(name="count")
                st.table(reasons.head(10))

        except Exception as e:
            st.error(f"Validation failed: {e}")
